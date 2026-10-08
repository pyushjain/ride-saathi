# Android voice conversations

The Home microphone starts a Firebase-authenticated voice session using a fresh
Android GPS fix (including actual accuracy and capture time). Daily Android SDK
0.40.0 publishes microphone audio with the camera disabled and plays the Pipecat
assistant stream. The backend owns VAD, STT, agent state, TTS and R2 recordings.
Android contains no Daily or Azure API key and does not upload audio over HTTP.

## Test on your phone

Start the backend, voice worker and memory worker with `just up`. Enable
`VOICE_STT_ENABLED`, `VOICE_AGENT_ENABLED` and `VOICE_TTS_ENABLED`; disable
`VOICE_SMOKE_MODE`. Configure Daily, Azure Speech, Azure OpenAI, Ola Maps and R2
in Doppler as described in the respective voice guides. The local backend's
Firebase project must match the Android Firebase configuration.

For a USB-connected device with developer options and USB debugging enabled:

```sh
cd android
API_BASE_URL=http://127.0.0.1:8000 ./gradlew :app:assembleQa
adb devices
adb reverse tcp:8000 tcp:8000
adb install -r app/build/outputs/apk/qa/app-qa.apk
adb shell am start -n com.ridesaathi.app.qa/com.ridesaathi.app.MainActivity
```

QA uses its own application ID and app data. Its Firebase registration must
include the QA signing certificate. Sign in and complete onboarding against the
local backend, even if the production account already has onboarding data.
The phone needs internet for Firebase and Daily, and the host needs outbound
provider access. USB forwarding must be re-established after reconnecting.

For Wi-Fi, build with `API_BASE_URL=http://<computer-LAN-IP>:8000`; put both
devices on the same network and permit port 8000 through the host firewall.
Compose binds the API to `127.0.0.1` by default: Wi-Fi also requires changing the
backend port binding to the host LAN address (or running native uvicorn with
`--host 0.0.0.0`). USB forwarding works with the default binding.
An emulator uses `http://10.0.2.2:8000`. Release builds require HTTPS.
Environment overrides do not modify the saved `local.properties` production URL.

1. Open Home, tap the microphone, grant microphone and precise location access.
   Wait for “Listening” before speaking. Use an outdoor GPS fix if admission fails.
2. Say a destination. Confirm the partial transcript, final text and audible reply.
3. Disambiguate by speaking or tapping a candidate. Verify the address before
   confirming. A selected candidate alone must not prepare an Uber handoff.
4. Speak over a reply: playback should stop and the new request should win.
5. Confirm a destination. Stale GPS triggers an automatic fresh lookup with a
   manual retry button if it fails. Tap **Open Uber**; booking stays in Uber.
6. End the conversation, background the app, or change language. Confirm the
   microphone stops and the backend session ends. Reopen and explicitly start a
   new conversation. Check both USER and ASSISTANT turns and R2 Opus objects.
7. Test denied permissions, network loss, empty speech and English/Hindi/Telugu.
   Device speaker/headset routing, echo cancellation and physical barge-in require
   a real-device test; JVM tests cannot establish audible playback quality.

## Ownership and recovery

- `VoiceSessionController` owns the Activity-lifetime session. Epoch checks fence
  late HTTP, location and transport callbacks. Leaving Home for manual search or
  settings ends the conversation. Backgrounding and recreation end it as well.
- `DailyVoiceTransport` owns native audio. It prefers connected headsets, then
  speakerphone. Only messages from the server-minted `bot-<session UUID hex>`
  participant are accepted. Meeting credentials remain in memory.
- Session creation retries ambiguous outcomes with the same payload/key. A late
  accepted creation after cancellation is ended. End requests retry three times;
  backend presence and hard expiry enforce cleanup if the network stays down.
- `VoiceEvents` bounds chunk assembly and rejects stale transcript/playback
  revisions. Authenticated polling recovers committed text and conversation state;
  generated audio is never replayed from storage after reconnecting.
- Candidate/confirm/cancel actions use revision checks and idempotency keys.
  Speech invalidates old controls immediately. Opening Uber fetches current state
  again and validates the handoff identity, generation, expiry and URL allowlist.
- Assistant text remains visible if speech fails. Onboarding and manual-screen
  prompts use Android device TTS; they no longer call the retired speech endpoint.
  Manual place/search/handoff flows remain usable without a voice session. Starting
  the assistant from those screens begins a new voice conversation on Home.

## Automated checks

```sh
cd android
./gradlew :app:testDebugUnitTest :app:assembleQa :app:lintDebug :app:lintQa
```

Protocol tests cover chunk ordering, duplicate finals, stale generations, foreign
sessions, credential destinations and expired/foreign handoff URLs. API tests
cover the idempotency header and accepted-pending session identity. The backend
suite separately verifies state authority, persistence, streaming and cancellation.
