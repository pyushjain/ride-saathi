# Streaming speech and user turns

The optional STT pipeline consumes Daily audio in the Pipecat child process. It adds
Silero VAD, Azure streaming recognition, private R2 recordings, live Daily transcript
events, and authenticated turn history. The optional [LLM agent](voice-agent.md) consumes
final transcripts; optional [TTS](voice-tts.md) adds assistant speech and recordings.
Android UI integration, recording playback APIs and deletion APIs remain unimplemented.

## Enable

Keep `VOICE_STT_ENABLED=false` for transport-only operation. To enable recognition,
set these values in Doppler and rebuild/restart `voice-worker`:

| Variable | Value |
| --- | --- |
| `VOICE_STT_ENABLED` | `true` |
| `VOICE_VAD_STOP_SECONDS` | `0.7` by default; configurable from 0.2 to 2 seconds |
| `AZURE_SPEECH_KEY` | Azure Speech resource key |
| `AZURE_SPEECH_REGION` | Matching Azure region |
| `R2_ENDPOINT` | `https://<account-id>.r2.cloudflarestorage.com` |
| `R2_BUCKET` | Private audio bucket; disable public access |
| `R2_ACCESS_KEY_ID` | R2 S3 access key |
| `R2_SECRET_ACCESS_KEY` | R2 S3 secret key |

The API needs no Azure/R2 credentials. The supervisor injects only Azure/R2 settings
into the child over private IPC; database credentials and the Daily API key stay in
the supervisor. FFmpeg/libopus and Azure native dependencies are included only in
the worker image. Local workers also need FFmpeg on PATH and Azure-compatible
native libraries. Install Python extras with `just install-voice`.

`VOICE_SMOKE_MODE=true` always bypasses STT/recording to keep diagnostic tones out
of conversation history. No existing session-creation request or response changes.
Apply migration `0004` before deploying the updated worker/API.

## Capture and recognition

The bot accepts audio only while the token-authenticated user is present. It
consumes 16 kHz mono PCM16 through Silero (confidence 0.7, start 200 ms, minimum
volume 0.6). A 300 ms rolling pre-roll preserves initial syllables; both STT and the
recording receive that pre-roll and the endpointing silence.

A manager with no current capture is IDLE. Speech allocates a UUID and monotonically
increasing session sequence. Persisted turn states are:

`CAPTURING → WAITING_FOR_FINAL_TRANSCRIPT → FINALIZED | FAILED | CANCELLED`

Silence at the configured VAD threshold closes capture. A 60-second cap also closes
capture and emits `turn.limit`; continued speech is ignored until silence rearms
capture. Pre-roll is outside the capture limit. `ended_at` marks capture closure,
not the later transcript arrival. Duration comes from PCM sample count.

The profile language snapshot maps `en → en-IN`, `hi → hi-IN`, `te → te-IN`.
Each turn has an independent Azure continuous push stream. Azure phrase-final
results accumulate in audio order; they do not independently end a user turn.
Closing input drains the stream with a five-second deadline. Partial text combines
committed phrases with the current hypothesis. Result IDs and a recognition
generation prevent duplicate or late callbacks from changing completed turns.

New speech after endpointing starts a new turn while the previous recognizer drains.
At most two recognizers may drain alongside one capture. Additional speech receives
`TURN_BUSY` and must pause before trying again. Successful nonempty turns reach the
`FinalTurnSink.consume(FinalizedUserTurn)` extension point once, in sequence order,
without waiting for database or recording writes. When `VOICE_AGENT_ENABLED=true`,
the sink sends final transcripts to the supervisor agent coordinator; otherwise it
performs no LLM inference. The handoff includes immutable session/user/language/location context.

Empty transcripts finalize with `EMPTY_TRANSCRIPT`; they are not handed downstream.
Transient recognition errors and finalization timeouts fail the turn and ask the
client to repeat. Partials are never substituted for final text. Fatal provider
configuration/authentication failures end the session. User disconnection cancels
unfinished turns; reconnect starts a fresh turn. A one-second loss of incoming
audio while capturing also cancels that turn.

## Persistence and limitations

Turn creation, terminal outcome, and recording completion are asynchronous full
snapshots with increasing revisions. The supervisor validates and upserts them
under the current job lease. Older/repeated snapshots cannot overwrite newer
transcript/audio outcomes. Partial hypotheses never enter PostgreSQL.

Recording begins uploading at capture closure, including for empty, failed, and
cancelled turns. Encoding produces Ogg Opus, mono at 24 kbps, with `audio/ogg` content
type. No raw audio files are written locally. The key is:

`voice/{user_id}/{session_id}/user/{turn_id}.opus`

`audio_status` is independent of recognition state: PENDING, UPLOADED, or FAILED.
Only successful uploads populate the storage key/provider/bucket. The recording
provider interface supports upload/delete; the R2 implementation uses S3-compatible
operations. Recognition likewise uses a provider-neutral stream interface.

Limits per child: four outstanding audio tasks, 8 MiB of queued PCM, and 64 pending
turn metadata entries. Transient upload and DB failures retry with exponential
backoff for up to 30 seconds. Audio saturation drops that recording and records a
failure; metadata saturation rejects new turns until capacity is available. These
failures do not replay successful downstream turns.

Queues and audio buffers are **memory-only**. A process crash can lose transcripts
or recordings, and an upload whose DB update was lost can leave an unreferenced
object. Lease takeover and normal cleanup reconcile persisted unfinished turns and
recordings to failure/cancellation. No durable spool or automatic orphan-object
recovery is provided. Audio and transcripts have **no automatic retention expiry**;
an explicit deletion feature is future work.

Graceful shutdown stops new capture and downstream handoff, cancels unfinished
recognition, and gives persistence up to ten seconds to drain while IPC remains
open. The supervisor allows thirteen seconds for child exit and Compose grants
twenty seconds. Forced termination can still lose pending work.

## Daily event contract (version 1)

Events are targeted to the authenticated user's Daily participant ID, using Daily
application messages rather than an extra WebSocket. Every event includes:

```json
{
  "version": 1,
  "type": "transcript.partial",
  "session_id": "uuid",
  "turn_id": "uuid",
  "sequence": 1,
  "revision": 2,
  "text": "Take me home",
  "chunk_index": 0,
  "chunk_count": 1
}
```

| Event | Meaning / additional fields |
| --- | --- |
| `turn.started` | Capture started; `state=CAPTURING` |
| `transcript.partial` | Full replacement hypothesis, not a text delta |
| `transcript.final` | Final text; `state`, nullable `code`, `retryable` |
| `turn.limit` | Capture cap reached; `code=MAX_DURATION`, wait for silence |
| `turn.failed` | Safe `code`, `retryable`; discard provisional text |
| `turn.persistence` | `audio_status` and `transcript_status` when available |

Partials are throttled to one per 100 ms and coalesced; terminal messages bypass
that throttle. Text revisions may span multiple UTF-8-safe chunks, each below 4096
serialized bytes. Reassemble by `(session_id, turn_id, revision, type)` and apply
only a complete revision. Ignore older revisions and never let a partial replace
a terminal transcript. Event revisions are transport-local and independent of DB
snapshot revisions. Events rejected before turn allocation have `turn_id=null`,
`sequence=0`, and `revision=0`.

Daily messages are not durable/replayed. A final event does not promise that its
DB write or audio upload has completed. `transcript_status=SAVED` acknowledges a
persisted snapshot; check the turn's state to distinguish creation from final text.
Neither transcript nor audio content is written to logs.

## History API

`GET /v1/voice/sessions/{session_id}/turns?after_sequence=0&limit=50`

Requires a Firebase bearer token and ownership of the session; another user's
session returns 404. `after_sequence` is exclusive; `limit` is 1–100. Response:

```json
{"turns": [], "next_after_sequence": null}
```

Turns include identity, sequence, snapshot revision, speaker/state, capture times,
transcript/language, sanitized outcome, recording status/duration, STT provider and
optional confidence, and row timestamps. Storage keys/buckets and playback URLs
are omitted. Azure confidence is duration-weighted across finalized phrases only
when all phrases provide it; otherwise it is null.

History is eventually consistent and can contain sequence gaps during concurrent
writes. On reconnect, reload from sequence zero and merge by ID/revision. Refresh
earlier pending turns rather than treating the largest observed sequence as a
permanent synchronization cursor.

## Validation and operation

Unit tests use fake speech/storage providers; database tests run migration 0004 in
isolated schemas. FFmpeg tests decode generated Opus to verify the recording.

For an explicitly approved synthetic/test speech WAV (16 kHz mono PCM16, <=60s):

```sh
cd backend
doppler run --no-fallback -- uv run --extra voice python scripts/smoke_stt.py speech.wav --language en
```

This opt-in paid test verifies Azure final recognition and R2 upload, then deletes
the synthetic object. It prints the complete final transcript for inspection, but
never prints audio or credentials. Production worker logs still omit transcripts. Daily transport is
covered separately by `scripts/smoke_voice.py`; the [browser test interface](voice-browser-test.md) provides an end-to-end microphone
test from a computer or phone before Android integration.

Structured `voice.turn.*` events expose endpoint-to-final latency, STT failures,
upload timing/failures/retries, DB retries/failures, queue depth, dropped recordings,
and client delivery drops. Logs contain identifiers, counts and durations only.
