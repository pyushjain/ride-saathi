# Android voice conversations

The Home microphone starts a Firebase-authenticated voice session using an
Android location fix (including actual accuracy and capture time). Startup may
reuse a fix from the last 30 seconds if it passes the existing 200m accuracy and
coordinate checks; an unsuitable cached fix triggers a fresh lookup. Explicit
pickup refreshes still request a new fix. Daily Android SDK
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
   manual retry button if it fails. Once the confirmed handoff is ready, Uber
   opens automatically without a second confirmation. **Open Uber** remains a
   manual retry if the automatic attempt fails; booking stays in Uber.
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
  Spoken or tapped destination confirmation opens the resulting handoff once,
  automatically, after any required pickup refresh.
  Speech invalidates old controls immediately. Opening Uber fetches current state
  again and validates the handoff identity, generation, expiry and URL allowlist.
- Assistant text remains visible if speech fails. Onboarding and manual-screen
  prompts use Android device TTS; they no longer call the retired speech endpoint.
  Manual place/search/handoff flows remain usable without a voice session. Starting
  the assistant from those screens begins a new voice conversation on Home.

## Three-view booking flow

Connection, listening, and destination processing stay inline on the booking view.
Only committed location choices and destination confirmation open another view.
During speech or actions, previous choices/confirmation remain visible but disabled.
Pickup refresh and handoff are states of destination confirmation, not separate views.

Completed accounts restore in the background without a blocking authentication dialog.
With existing location permission, opening Home prepares a GPS fix without opening
microphone capture or a Daily room. A tap shares an in-flight lookup or reuses a
validated fix no older than 30 seconds; final pickup refresh still requests fresh GPS.
Conversation snapshots are fetched before status/transcript recovery. Polling uses a
separate executor so it cannot hold up candidate selection or confirmation requests.

## Latency checks

Use `adb logcat -s RideVoice` during a real-device conversation. Startup events
report cumulative `elapsed_ms` from the mic-start flow for `location_ready`,
`credentials_ready`, `daily_joined`, and `active_observed`. `location_reused`
identifies an eligible preloaded fix. The last value is an
HTTP observation and includes polling delay; it is not the exact bot-ready time.
Logs contain no location, transcripts or meeting credentials.

Compare cold starts with immediate restarts, and test indoors, outdoors and on
mobile data. Google's [current-location request API](https://developers.google.com/android/reference/com/google/android/gms/location/CurrentLocationRequest.Builder)
supports bounded reuse through `setMaxUpdateAgeMillis`; zero requires a new fix.
Check backend `voice.bot.started`/`voice.bot.ready` events separately, then
`endpoint_to_final_ms`, `voice.agent.completed` and `tts_first_audio_ms` for reply
latency. A debug build alone cannot establish end-to-end improvement.

Conversation pages are displayed before transcript recovery finishes. Live
events during a poll coalesce into one immediate follow-up on success, with
normal error backoff retained. Verify candidate choices appear during audible
replies and that speaking again keeps stale confirmation controls hidden.

## Automated checks

```sh
cd android
./gradlew :app:testDebugUnitTest :app:assembleQa :app:lintDebug :app:lintQa
```

Protocol tests cover chunk ordering, duplicate finals, stale generations, foreign
sessions, credential destinations and expired/foreign handoff URLs. API tests
cover the idempotency header and accepted-pending session identity. The backend
suite separately verifies state authority, persistence, streaming and cancellation.
