# Voice sessions: backend foundation

This milestone adds authenticated Daily sessions and a self-hosted Pipecat worker.
Optional speech recognition and recordings are described in [the STT guide](voice-stt.md).
The [ride agent](voice-agent.md) and [TTS pipeline](voice-tts.md) extend this flow.
The [Android integration](voice-android.md) connects it to the native app. The canonical wire contract is
`backend/app/contracts/openapi.yaml`, also served at `/openapi.json` and `/docs`.

## Request flow

1. Android obtains a Firebase ID token and a fresh location fix.
2. `POST /v1/voice/sessions` verifies Firebase, resolves the existing user, checks
   completed onboarding, and snapshots the user's saved language.
3. A short PostgreSQL transaction inserts the session and its durable worker job.
4. The worker claims that job and provisions a private Daily room.
5. The API mints a room-scoped user token and returns it while the bot starts.
6. The worker mints a separate bot token and launches an isolated Pipecat process.
   The child receives immutable session/user/language/location context over a
   private pipe. It never receives the Daily API key or database credentials.
7. Pipecat joins Daily; confirmed join/leave events update the persisted lifecycle.

Daily carries WebRTC audio directly between the client and the bot. FastAPI does
not proxy audio. PostgreSQL holds durable jobs, so an API restart cannot discard
an accepted session. No Redis, public worker endpoint, or webhook is required.

## API

```http
POST /v1/voice/sessions
Authorization: Bearer <firebase_id_token>
Idempotency-Key: <uuid>
Content-Type: application/json
```

```json
{
  "location": {
    "latitude": 17.4375,
    "longitude": 78.4483,
    "accuracy_m": 25,
    "captured_at": "2026-10-05T15:00:00Z"
  }
}
```

Use the actual device fix time. Coordinates must be finite WGS84 values, accuracy
must be between 0 and 200 metres, and the timezone-aware capture timestamp must
be between 120 seconds before and 30 seconds after the server's current time.
Unknown fields are rejected. Coordinates are client-reported context, not an
attested location. No reverse geocoding occurs during admission.

New sessions return `201`; an accepted replay returns `200`:

```json
{
  "id": "<session_uuid>",
  "status": "STARTING",
  "transport": {
    "type": "daily",
    "room_url": "https://<domain>.daily.co/<room>",
    "token": "<user_meeting_token>",
    "expires_at": "<UTC_timestamp>"
  }
}
```

The actual status can already be `READY` or `ACTIVE`. The API waits up to 15
seconds for room provisioning, not for bot readiness. A `503 VOICE_SESSION_PENDING`
includes `error.details.session_id` and `Retry-After: 2`. This is an accepted,
durable session: retry the **same payload and key**, or use its ID to inspect/end
it. A credential-provider failure after admission also includes this ID.

Keys are scoped to the backend user and retained with the session. Equivalent
normalized input reuses one row/job/room. A replay may return a newly minted user
token but never extends expiry. Freshness and language are evaluated only at
initial admission. Changed input with the same key returns
`409 IDEMPOTENCY_CONFLICT`. A closing/terminal/expired session returns
`409 VOICE_SESSION_CLOSED`; start again with a new fix and key. A different key
while a live session exists returns `409 VOICE_SESSION_ALREADY_ACTIVE`.

`GET /v1/voice/sessions/{id}` returns status, language, timestamps, and a safe
`end_reason`, excluding tokens and location. Poll at roughly one-second intervals
while starting; back off on rate limits. `POST /v1/voice/sessions/{id}/end` with `{}`
closes the session immediately and returns `200`, including repeated requests. Both enforce
ownership and conceal another user's resource with `404`.

The existing error envelope and `Cache-Control: no-store` apply. Voice adds
`ONBOARDING_INCOMPLETE`, `IDEMPOTENCY_CONFLICT`, `VOICE_SESSION_PENDING`,
`VOICE_SESSION_ALREADY_ACTIVE`, `VOICE_SESSION_CLOSED`, and
`VOICE_SESSION_NOT_FOUND`. `error.details` additionally supports an object with
`session_id`; validation details retain their existing array shape.

## Lifecycle and recovery

Normal user-exit lifecycle: `CREATED → STARTING → READY → ACTIVE → ENDED`.
Other shutdown paths may pass through `STOPPING` while cleanup is pending.
Failures end as `FAILED`; the hard duration limit ends as `EXPIRED` unless a
previously requested shutdown already established another terminal reason.

- One live session per user; a partial unique index is the final guard.
- Ten-minute absolute room/token/session expiry from admission. Daily ejects
  participants at expiry even if our API/worker is unavailable.
- Sixty seconds from admission for bot readiness, then sixty seconds for the
  first user join. A queued session also observes the startup deadline.
- A user leave event ends the session immediately, with no reconnect grace period.
  Explicit app exits also end it immediately through the end endpoint. A killed app
  or lost network is handled when Daily reports the disconnect. `started_at` records
  first mutual presence; `ended_at` records termination.
- Child startup is marked durably before spawn. A lost worker after that point
  fails the session rather than starting a duplicate bot. Before spawn, transient
  provisioning/token failures retry up to three claims.
- Jobs use 20-second leases renewed every five seconds. Updates verify the lease
  owner and expiry. Children exit on pipe closure.
- Shutdown stops the child, expires the room to close admission, checks Daily
  presence, bans/ejects remaining participants, and then deletes the room. Empty
  rooms skip ejection. A participant leaving between the presence check and eject
  can still produce a harmless 404. Failed cleanup stays durable and retries with capped backoff. User-ended and disconnected
  sessions release the user slot immediately, so a fresh session can start while
  the old room cleanup retries. Other shutdowns reserve the slot until cleanup
  or Daily's hard expiry.
- A deterministic room name allows lookup after an ambiguous create timeout.
  A recovered room must match the expected name, privacy, URL, and expiry.

No meeting tokens are persisted. Location remains in the session snapshot; this
milestone adds no historical location purge. Optional transcript/audio persistence is
documented in [the STT guide](voice-stt.md). Logs
contain session UUIDs, lifecycle events, durations and safe error types, never
coordinates, tokens, user identities, raw upstream responses or audio. Child SDK
output is suppressed; failure IPC reports only code locations or fixed categories.

## Running

Keep `DAILY_API_KEY` in the selected Doppler config. `just up` now builds and starts
the worker alongside the API and PostgreSQL. Migrations complete before the worker
starts. The API image excludes the optional Pipecat dependencies; the worker build
installs the locked `voice` extra. Pipecat is pinned to 1.12.0.

For native development, use separate terminals after `just migrate`:

```sh
just dev
just voice-worker
```

`just install-voice` installs the worker dependencies. Changing worker code requires
restarting the worker; API reload does not restart bot processes. A worker restart
terminates active conversations and reconciles their jobs after lease expiry.

| Setting | Default | Purpose |
|---|---|---|
| `DAILY_API_KEY` | unset | Server-side Daily API credential |
| `VOICE_PROVISION_WAIT_SECONDS` | `15` | API wait for provisioned transport |
| `VOICE_WORKER_CAPACITY` | `4` | Concurrent jobs/bots per worker process |
| `VOICE_SMOKE_MODE` | `false` | Play a test tone on user join; report incoming non-silent audio |

Without a Daily key, existing APIs work and voice creation returns `503`;
the worker refuses to start. Capacity is per worker. Start with one worker and
the existing single API replica; the existing process-local API rate limits still
require a shared gateway limiter before scaling. `GET /health` remains API liveness,
not a guarantee that a voice worker or Daily is healthy.

Monitor `voice.worker.poll_failed`, `voice.worker.sweep_failed`,
`voice.worker.failed`, `voice.cleanup.retry`, and bot readiness/failure events.
An increasing count of unclaimed jobs or overdue leases indicates worker trouble.

## Verification

Run `uv run --locked --extra voice pytest -q` with a disposable
`TEST_DATABASE_URL`. CI installs the extra and tests the actual PostgreSQL migration,
concurrency, worker recovery, API contract, and a Pipecat pipeline with fake transport.
No real provider calls run in CI.

The explicit live smoke command creates a two-minute Daily room, obtains separate
non-owner tokens, and runs two isolated Pipecat participants. Both must join and
receive a short tone. It uses synthetic location/identity data and cleans up the
room in `finally`; provider usage may be billed:

```sh
cd backend
doppler run --no-fallback -- uv run --locked --extra voice python scripts/smoke_voice.py
```

Implementation verification on 2026-10-05: automated tests and both container builds
passed. Real Daily room/token creation and cleanup also succeeded. The initial
join attempt was blocked by `account-missing-payment-method`; the account owner
has since added billing and confirmed the bot can join. Detailed troubleshooting
logging has been removed, restoring normal sanitized lifecycle/error logging.

The Android integration supplies a fresh fix including accuracy/capture time,
retains the original request/key across retries, joins with only the user token,
handles terminal statuses, and calls the end endpoint when
the user explicitly stops. The backend enforces cleanup if the client disappears.

## Optional streaming STT

See [streaming speech and user turns](voice-stt.md) for Azure recognition, Silero VAD,
R2 recordings, transcript events, turn history, and activation settings. STT is disabled
by default and is bypassed in transport smoke mode.
