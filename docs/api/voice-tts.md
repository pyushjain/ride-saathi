# Streaming assistant speech

With `VOICE_TTS_ENABLED=true`, committed agent replies are synthesized with Azure
Speech and sent through the existing Daily WebRTC room. Text remains available
immediately. No new public synthesis endpoint is introduced.

## Configuration

STT and the agent must be enabled and smoke mode disabled. Doppler supplies:

| Setting | Default / purpose |
| --- | --- |
| `VOICE_TTS_ENABLED` | `false`; opt-in rollout |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Existing Speech resource |
| `AZURE_SPEECH_ENDPOINT` | Optional HTTPS endpoint; otherwise use region |
| `TTS_VOICE_EN` | `en-IN-NeerjaNeural` |
| `TTS_VOICE_HI` | `hi-IN-SwaraNeural` |
| `TTS_VOICE_TE` | `te-IN-ShrutiNeural` |
| `TTS_TIMEOUT_SECONDS` | `8`; first audio or provider stall, excluding output backpressure |
| `TTS_RATE_LIMIT_PER_MINUTE` | `30` synthesis admissions per user |
| `TTS_GLOBAL_RATE_LIMIT_PER_MINUTE` | `120` admissions across all workers |

Apply migration `0006` before restarting the API/workers. Rate counters use atomic
PostgreSQL transactions and fixed UTC-minute windows; cancelled admissions still
count. A rate-limit/DB-admission failure preserves text and skips speech. There is
no automatic synthesis retry, provider fallback, greeting or reconnect replay.

Expression is selected from validated response codes, never arbitrary LLM SSML.
Neerja and Swara use restrained cheerful delivery (style degree 0.35) for normal
conversation and empathetic delivery (0.55) for unavailable/no-place/repeat replies.
Regular speech is 2% slower; clarification/error speech is 5% slower. Pitch is
unchanged. Shruti and other voices without known style support receive rate-only
prosody, never unsupported style tags.

Replies use brief, conversational language in English, Hindi, and Telugu. They
continue to ask for destination confirmation and make clear that booking finishes
in Uber. A reviewed, speech-only alias table renders common Hyderabad names,
Ride Saathi, and Uber in native Hindi/Telugu script, without modifying displayed
place names or provider data. Choices have short 180 ms pauses. Unknown names
remain untouched; aliases are escaped as XML and cannot inject markup.

Android onboarding/manual prompts use the device engine at normal speed and pitch
(previously 1.22x speed). These prompts are separate from the Azure conversation
voice and will still vary with the phone's installed TTS engine.

Voice style support was checked against the configured Azure resource and
[Microsoft's voice catalog](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=tts).
Pronunciation aliases use the documented
[SSML sub element](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-pronunciation).

## Output and interruption

Synthesis streams 24 kHz mono PCM16. The provider bridge, transport queue and
recording buffers are bounded; output is limited to 60 seconds per reply. A local
Silero speech-start interrupts synthesis and flushes pending Pipecat audio without
waiting for database or supervisor round trips. STT stays active during playback.
Generation and user-speech fences discard delayed responses. Superseding UI actions,
disconnection and shutdown also cancel playback. Already transmitted WebRTC audio
cannot be recalled.

The browser tester attaches the bot's remote audio track and offers **Enable
assistant audio** if autoplay is blocked. Keep echo cancellation enabled when
using the speaker. Use headphones to distinguish acoustic echo from genuine
barge-in when diagnosing device-specific behavior.

## Persistence and events

Assistant `voice_turns` link uniquely to a committed agent response. They share
session-wide history sequencing with user turns; STT's internal delivery order
remains separate. Assistant rows contain intended text, response/generation,
provider/voice/style/rate, outcome, duration and storage status. STT fields are null.

States: `SYNTHESIZING → SPEAKING → FINALIZED | CANCELLED | FAILED`.
Interrupted/failed turns retain intended text. This is not a transcript of what the
phone heard. Future agent context includes speech outcome so delivery is not assumed.

Recordings contain audio successfully submitted to the output transport, including
partial output on interruption. Duration measures submitted audio, not phone playback.
PCM is encoded asynchronously as Ogg Opus (`audio/ogg`) and uploaded through the
existing storage interface to:

`voice/{user_id}/{session_id}/assistant/{turn_id}.opus`

`audio_status=SKIPPED` means no output audio exists. Otherwise persistence reports
`PENDING`, `UPLOADED` or `FAILED` independently of synthesis. Storage retries do not
replay speech. Worker loss reconciles unfinished rows; memory-only buffers cannot
be recovered. Migration downgrade refuses to discard existing assistant history.

Daily events `assistant.started`, `assistant.completed`, `assistant.interrupted`
and `assistant.failed` use the version-1 envelope with turn ID, response ID,
sequence, revision and generation. Turn history remains authoritative for recovery.
Logs contain fixed errors, IDs and latency metrics, not speech text or credentials.

## Validation

Provider-only check (synthetic phrases, no persistent recording writes):

```sh
cd backend
doppler run --no-fallback -- uv run --locked --extra voice python scripts/smoke_tts.py --live --output-dir ../voice-samples/ride-saathi-v2
```

Restart the browser tester, start a session and ask for a destination. Verify text
and audible response, then assistant turn persistence and `UPLOADED`. Interrupt a
long reply with a new destination and check that old speech stops, the row becomes
`CANCELLED`, and the new response plays. Also test all three languages, microphone
mute/unmute, leaving during speech and autoplay recovery.

### Listening samples

The optional output directory contains synthetic 24 kHz mono WAV dialogues and
matching scripts for all three languages. Listen for brand/place pronunciation,
question intonation, warmth, and whether pauses feel natural. Successful synthesis
and low first-audio latency alone do not establish perceived voice quality.
Backend/worker deployment is required for these source changes to reach an existing
running service; no deployment is performed by the sample script.
