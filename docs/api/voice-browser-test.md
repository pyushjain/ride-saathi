# Browser voice test

A small development UI lives in `backend/scripts/voice_test/`, served by
`backend/scripts/voice_test_server.py`. It works on desktop and phone browsers and
uses the actual Firebase → voice API → Daily → bot → STT/R2 path.

## Start on your computer

Keep the backend/worker running with the [STT configuration](voice-stt.md), including
`VOICE_STT_ENABLED=true` and `VOICE_SMOKE_MODE=false`. The test server additionally
needs `FIREBASE_SERVICE_ACCOUNT_JSON` (or Firebase Admin ADC) and
`FIREBASE_WEB_API_KEY` from the same Firebase project as the backend.

From the repository root, in separate terminals:

```sh
just up
just voice-test
```

If Daily connects but no turns appear, check `docker compose logs voice-worker`.
The startup event `voice.worker.configured` must show `stt_enabled: true` and
`smoke_mode: false`. With STT disabled, the bot joins but does not transcribe,
create turns, or upload recordings. After changing the flag in Doppler, recreate
the worker so it receives the new environment:

```sh
doppler run --no-fallback -- docker compose --env-file /dev/null up -d --no-deps --force-recreate voice-worker
```

During a session, `voice.bot.audio_received` confirms the first non-silent audio
frame reached the bot; it does not by itself confirm speech recognition.

The API defaults to `http://127.0.0.1:8000`. Override it if necessary:

```sh
just voice-test --api-url http://127.0.0.1:8001 --port 8765
```

Open **http://localhost:8765** on this computer and enter the pairing code printed
in the test-server terminal. The code changes on server restart.

## Use your phone on the same Wi-Fi

A phone cannot use microphone/geolocation APIs on plain `http://<computer-IP>`.
Use trusted HTTPS; clicking past a certificate warning is not a reliable substitute
for trusting the development CA. See [browser microphone requirements](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia).

Stop the HTTP test server with Ctrl+C, then run:

```sh
just voice-test --https --lan-ip 192.168.1.6
```

Replace the example with your computer's LAN IP. `--lan-ip` is optional when the
automatically detected interface is correct. OpenSSL must be installed.

The script generates a local CA and a 30-day server certificate in the ignored
`.secrets/voice-test/` directory. It **does not modify device trust settings**.

1. Copy **only `.secrets/voice-test/dev-ca.crt`** to the phone, for example over USB.
2. Install it as a CA certificate in the phone's certificate settings. Android
   labels vary; Pixel uses Security & privacy → More security settings → Encryption
   & credentials. See [Google's certificate instructions](https://support.google.com/pixelphone/answer/2844832?hl=en).
3. On iPhone, install the profile, then enable SSL trust under Settings → General
   → About → Certificate Trust Settings. See [Apple's instructions](https://support.apple.com/en-au/102390).
4. Open **https://192.168.1.6:8765**, enter the terminal pairing code, and grant the
   microphone permission when you start the test.

Installing this CA trusts certificates signed by its local private key. Keep the
`.key` files on your computer and remove the test CA from the phone after testing.
If the computer's IP changes, restart with the new `--lan-ip`; the CA is reused.
Your local firewall must allow the chosen port from the phone. Guest Wi-Fi/client
isolation may prevent devices from reaching each other.

An existing trusted certificate is also supported:

```sh
just voice-test --cert /path/server.crt --key /path/server.key
```

## Run a test

1. Pair the browser, choose English/Hindi/Telugu, and select device location or an
   explicitly synthetic manual test location. Real location must be no older than
   two minutes with accuracy ≤200 m; the backend enforces these rules.
2. Select **Start voice session**. This creates/prepares only the fixed Firebase
   identity `ride-saathi-voice-browser-test`, including a test Home using the chosen
   coordinates. It goes through the normal API/onboarding rules, with no auth bypass.
3. Wait for Daily to show **Connected** and the bot to show **Joined**. Speak a short
   sentence and pause for about one second.
4. Check microphone activity, the live transcript, finalized turns, DB save status,
   and recording `UPLOADED`/`FAILED` status. The timeline shows turn/lifecycle events.
5. Select **End session** and wait for final persistence updates. Use one device at
   a time because the shared test identity permits only one live session.

**Rejoin / retry** reuses the original idempotency key and location payload, obtaining
fresh meeting credentials. Reloading the tab retains the current session request
in sessionStorage; pair again to resume. End before switching devices. A fresh
session uses a new key. No Firebase or meeting tokens are saved in browser storage.

Live transcript chunks are reassembled before display. Saved history is fetched
from sequence zero so delayed DB updates and sequence gaps are not missed. Live and
DB revisions are handled independently. The UI shows recording metadata, not audio
playback; there is no signed download endpoint in this milestone. The optional agent produces text replies; enable [TTS](voice-tts.md) for spoken replies.

## Boundaries and troubleshooting

- This is a development helper, not a production frontend. The random pairing code
  gates a server-side Firebase test login. The proxy forwards only voice-session
  operations to the fixed configured backend; browser cookies/credentials are not
  forwarded. No CORS changes are needed on the main API.
- The pairing cookie is HttpOnly/SameSite=Strict, and Secure in HTTPS mode. POST
  requests require JSON and matching Origin when supplied. Pairing attempts are
  throttled; cookies expire after 12 hours or when the server restarts.
- Provider/Admin keys remain server-side. The browser receives only the short-lived
  Daily user token required to join. The timeline omits tokens. Transcript text is
  deliberately visible on this test screen.
- Daily JS is pinned to version 0.93.0 with subresource integrity, loaded from unpkg.
  Internet access is required for that SDK, Firebase, Daily and the STT/storage providers.
- If the microphone moves and the bot joins but no turns appear, inspect the worker
  settings/logs: STT may be disabled, smoke mode may be enabled, or Azure may have failed.
- `UPLOADED` verifies the worker's upload result. `SAVED` verifies a persisted DB
  snapshot; a final transcript does not itself guarantee an audio upload.
- Closing/backgrounding a mobile browser can interrupt audio. Keep the page visible;
  reconnect grace is limited by the backend. Use End rather than relying on tab close.
- Test sessions, transcripts, and recordings are real backend data and are retained
  under the existing no-expiry policy. This UI does not delete recordings/users.

Checks:

```sh
cd backend
uv run --locked --extra voice pytest -q tests/test_voice_test_server.py
node --test tests/voice_test_state.test.mjs
```

## Ride agent

Enable `VOICE_AGENT_ENABLED=true` with the [agent configuration](voice-agent.md). The browser shows localized replies, place choices, destination confirmation, GPS refresh, and an explicit Open Uber button. No ride is booked by this test tool. Restart the test server after updating it.

With `VOICE_TTS_ENABLED=true`, the Ride assistant section plays remote audio and shows speech state. Use **Enable assistant audio** if the browser blocks autoplay. Assistant recordings and interrupted turns appear in the same saved history.
