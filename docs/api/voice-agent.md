# Ride agent and memory

The ride agent adds text responses to the Daily/STT flow. The [Android app](voice-android.md) displays the same authoritative conversation state. Optional [streaming TTS](voice-tts.md) adds speech and assistant recordings. The agent prepares an Uber handoff, never a booking. Ola Maps
supplies place search/details; Uber is the only handoff provider.

## Configuration

Doppler variables (the names below are the only supported configuration contract):

| Variable | Purpose |
| --- | --- |
| `VOICE_AGENT_ENABLED` | `true` enables the voice coordinator, agent APIs and memory worker; default `false` |
| `AZURE_OPENAI_ENDPOINT` | HTTPS resource origin, `/openai`, or `/openai/v1` endpoint |
| `AZURE_OPENAI_KEY` | Azure resource API key |
| `AZURE_OPENAI_MODEL_DEPLOYMENT` | Chat deployment, currently `gpt-5-mini` |
| `AZURE_OPENAI_EMBEDDING_MODEL_DEPLOYMENT` | Separate `text-embedding-3-small` deployment |

STT must be enabled and smoke mode disabled. Existing `OLA_MAPS_API_KEY` is also
needed by the voice supervisor. Azure and map credentials never enter the Pipecat
child or browser. The API itself needs only the feature flag, not Azure credentials.
GPT-5 mini uses `reasoning_effort=minimal`, strict schemas, disabled parallel tool
calls, and no temperature override. Chat and embeddings use Azure's v1 API with
separate deployment names and the same resource/key.

Run `just up` to build/start services and apply migration 0005. Compose and CI use
PostgreSQL 17 with pgvector 0.8.2. Existing PostgreSQL 17 volumes are retained; no
reset is needed. Deployment administrators must install pgvector before applying
the migration. Migration downgrade removes only agent tables, not the shared
vector extension. Back up a production database before deployment.

A small opt-in paid provider check makes a synthetic chat and embedding request:

```sh
cd backend
doppler run --no-fallback -- uv run --locked python scripts/smoke_agent.py
```

Run the opt-in paid English/Hindi/Telugu intent evaluation from `backend` with
`doppler run --no-fallback -- uv run --locked python scripts/eval_agent.py --live`.
It uses synthetic places and prints each case's intent, safe error code and latency;
it does not write rides or memories. Passing these cases is a regression signal,
not a production accuracy estimate or a substitute for microphone testing.

## Processing and authority

The child emits `agent_started`, `agent_final`, and `agent_aborted` through private
IPC. `FinalTurnSink.consume` only enqueues the final transcript. No model, map,
embedding, or database work blocks the audio/VAD path.

The supervisor persists agent inputs independently of best-effort STT metadata.
A new speech start increments the conversation generation, supersedes unfinished
inputs, cancels local requests, and invalidates older handoffs. An older final
transcript is retained as context without taking over the newest generation.
Database transactions check both the voice-job lease and generation. HTTP
cancellation is an optimization, not the authority boundary. On disconnect or
worker loss, unfinished work is cancelled; a voice session is not automatically
restarted on another worker.

The fixed intents are request/change destination, select candidate, confirm/reject,
cancel request, repeat, help, and unsupported. Model output never directly mutates
state. Full affirmative utterances from a bounded multilingual lexicon or an
explicit UI action can confirm a previously presented destination. An embedded
"yes" in instructions cannot confirm. Other wording receives clarification.

The three tools are `search_places`, `get_place_details`, and
`prepare_ride_handoff`. The last checks eligibility in the model loop; actual URL
creation occurs only in the fenced state transaction. No model-supplied URL or
coordinate is accepted. Details must resolve a server-known candidate before the
confirmation prompt. Tool loops allow at most four model calls and three total tool executions, including deterministic search/details
completion after a validated intent. The complete coordinator run has a 20-second deadline; provider requests
allow one transient retry within it. No model fallback occurs.

Context contains profile language, latest pickup, authoritative state, saved places,
structured alias candidates, up to five semantic candidates, and at most six recent
user inputs and six committed assistant responses. A conservative 7,000-byte JSON
budget reserves room for instructions/schema within the 8,000-token context target.
Oversized essential context fails safely; the current request is never silently
truncated. Memories and place text are untrusted data. Refusals, malformed output,
unknown references, and unsupported tools produce localized safe responses.

Named destinations that return no text-search results are retried through Ola
autocomplete with a pickup bias, without strict local bounds. Autocomplete descriptions
and structured names are normalized into candidates; exact names rank ahead of
incidental name matches. Details resolution and explicit confirmation still apply.
Sessions without embedded memories skip the optional embedding request.

## Persistence and interfaces

Agent inputs, state, responses and handoffs are separate from audio `voice_turns`.
Assistant text is in `voice_agent_responses`; when TTS is enabled, linked assistant
`voice_turns` track synthesis and recordings without STT metadata. A successful response, state change, handoff and learning job are committed
before delivery. Daily delivery is best effort; the durable conversation API is
source of truth on reconnect. The response `delivered` flag means dispatched to
the child queue, not acknowledged by the phone. Logs omit transcripts and secrets.

All endpoints require Firebase authentication and session ownership:

- `GET /v1/voice/sessions/{id}/conversation?after_revision=0&limit=50`: state,
  generation/revision, processing flag, candidate/selected places, response history,
  pagination cursor and current unexpired handoff. Poll existing revisions too;
  state can change without a new response.
- `POST /v1/voice/sessions/{id}/actions` with `Idempotency-Key: <uuid>` and
  `{action, expected_revision, place_ref?}`. Actions: `SELECT_CANDIDATE`,
  `CONFIRM_DESTINATION`, `REJECT_DESTINATION`, `CANCEL_REQUEST`. Returns 202 with
  input ID, generation and revision. Stale revisions/conflicting keys return 409.
- `PUT /v1/voice/sessions/{id}/location` with `{location: {latitude, longitude,
  accuracy_m, captured_at}}`. Require age <=120 seconds, future skew <=30 seconds,
  accuracy <=200m. Older/duplicate timestamps are harmless. Admission GPS remains
  unchanged; the conversation holds the latest fix.

Phases: `AWAITING_DESTINATION`, `AWAITING_SELECTION`, `AWAITING_CONFIRMATION`,
`WAITING_FOR_LOCATION`, `HANDOFF_READY`. Stale GPS after destination confirmation
causes a location request. A new valid fix resumes handoff preparation without
another yes. Changing destination clears confirmation. Cancelling the request
keeps the voice session open. Handoffs expire after two minutes; raw external URLs
cannot be revoked after a user copies/opens them. The supported UI checks current
state and expiry before navigating to Uber.

Daily events use the existing version-1 envelope. `agent.processing`,
`agent.superseded`, `agent.error`, and `location.required` carry generation.
`agent.response` uses UTF-8 chunking: `text` holds serialized response JSON,
`turn_id` is the **response ID**, and `revision` is the conversation revision.
Reassemble all chunks and validate the envelope before parsing. Ignore stale
generations. The browser displays only committed state and uses the history API to
recover dropped events.

## Memory

The separate `memory-worker` processes leased PostgreSQL jobs. A committed
confirmation provides the resolved place and recent conversation evidence. It
records a destination-confirmation history item and up to three inferred aliases
or preferred-place descriptions. It does not learn bookings, completed trips,
medical diagnoses, or unrelated personal traits. Label/evidence excerpts must
occur in user speech. Inference is not certainty: initial confidence is 0.5,
repeated supporting confirmations raise it to at most 0.9, and conflicting places
reduce it. Manual saved places are never overwritten. Conflicting associations
remain separate candidates; destination confirmation is always required.

Learning commits facts and embeddings atomically and idempotently by confirmation
ID. Retry failures up to five attempts with exponential backoff; exhausted jobs
remain FAILED for operator review. Usage evidence counts confirmations, not trips.
There is no automatic retention expiry or memory-editing UI in this milestone.

Embeddings are 1,536-dimensional vectors with an explicit model/version namespace.
Exact cosine retrieval is filtered by user before ranking. `last week` uses the
previous calendar week in Asia/Kolkata, with Hindi/Telugu equivalents. Embedding
failure falls back to structured lookup and ordinary search. Semantic similarity
is a retrieval hint, not permission to silently choose a destination.

## Validation

Run `just test`, `just lint`, and `node --test backend/tests/*.test.mjs`.
Integration tests need a disposable pgvector-enabled PostgreSQL database.
Tests cover confirmation authority, generation/lease fences, ownership,
idempotency, fresh GPS resume, model schemas, memory isolation/deduplication, and
IPC-to-persisted-response delivery. The browser tester exercises actual microphone
input, text responses, candidate/confirmation actions and location refresh.
Evaluate English/Hindi/Telugu destination scenarios and provider latency before
production rollout. Structured correctness does not establish multilingual quality.
