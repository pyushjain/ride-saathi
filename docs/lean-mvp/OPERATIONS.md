# Lean MVP configuration and release QA

## Android configuration

Use the existing ignored `android/local.properties` for SDK path and QA signing properties. Keep signing material out of Git. Provide per-build Firebase `google-services.json` under `app/src/debug`, `app/src/qa`, and `app/src/release` (or a correct common `app/google-services.json`). Base application ID: `com.ridesaathi.app`; QA: `com.ridesaathi.app.qa`. Register each package with its actual signing SHA-1/SHA-256 in the same Firebase project, enable the Google provider, and download the updated client config with a **web OAuth client** (`default_web_client_id`). No Firebase Admin key belongs in the app.

The local debug/common files supplied with the original checkout lack the web OAuth client; QA has one for both package IDs. This is a release setup blocker, not a fabricated replacement config. Google login has not been exercised with a real account. The UI reports missing sign-in configuration. Firebase Auth itself retains sessions and refreshes tokens; app SharedPreferences contain no ID tokens.

Set nonsecret `API_BASE_URL` at build time (environment or local.properties). Debug/QA default to emulator host `http://10.0.2.2:8000`; release needs an HTTPS URL. Ola keys remain on the backend. Speech uses Android SpeechRecognizer and TextToSpeech, whose language availability depends on installed device services. No audio is uploaded to Ride Saathi.

## Backend configuration

From `backend/`, install the locked environment with `uv sync --locked`. Supply `DATABASE_URL=postgresql+psycopg://...`, `FIREBASE_PROJECT_ID`, and server-side application default credentials. An optional `GOOGLE_APPLICATION_CREDENTIALS` points to a server-only file. If using containers, mount that file read-only; passing a host path as an environment value does not mount it. Preserve existing Doppler/production configuration; no such services were changed here.

Against a **new development database only**, run `uv run alembic upgrade head`, then `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`. The Docker image includes migrations; a separately authorized deployment must run migrations explicitly. Do not apply this independent lean migration chain to a V1 database containing voice/agent tables. Plan a reviewed data migration separately if an existing V1 database must be used.

Set `OLA_MAPS_API_KEY` server-side. Existing autocomplete remains unauthenticated: `GET /v1/places/autocomplete?q=...&language=en&lat=...&lng=...` returns `{places:[{address,latitude,longitude}]}`. Account endpoints require Firebase bearer ID tokens. Default in-process limits: 60 searches/minute per client IP and 120 account operations/minute per verified UID. Do not blindly trust proxy headers; configure edge limits appropriately for a multi-worker deployment. No Redis, voice workers, queues, inference, streaming transport or recording storage is required.

Health/search still work independently when account configuration is absent. Account operations fail closed with a configuration/service error. Firebase emulator mode is development-only and never a production authentication bypass.

## Data migration and recovery

Original V0 `profile` and `places` keys are never overwritten by the lean account cache. A durable snapshot is taken before login, claimed for the first authenticated account, and retained after import/logout. Cached cloud data is scoped to Firebase UID. Other accounts cannot view the legacy backup.

Each legacy batch has a deterministic snapshot UUID; every custom create has a stable client UUID. PostgreSQL transactions and user locks serialize account writes. Existing cloud Home/name/language are retained. Voice aliases are imported. Invalid legacy entries remain in the original snapshot and do not block valid entries. Completed V0 users with valid cloud name/Home can continue after signing in without repeating setup. The backup is visible under Saved places → Settings → Previous local places; selecting a backup place opens an editable copy. A conflicting old Home becomes a custom “Previous Home” without reusing current-Home voice aliases, unless the user explicitly edits cloud Home. The original aliases remain in the backup.

After a timeout, account state is re-read before further writes. Retrying the same create UUID cannot create another place; deletion tombstones prevent late create retries resurrecting deleted entries. Onboarding mutations are idempotent; the server enforces name/Home prerequisites and prevents reopening completed onboarding. Cloud caches are published only after the complete account read succeeds. Logout clears the active view and Credential Manager state while preserving per-account caches and the V0 backup.

## Release QA still required

- Install a disposable Android emulator system image or connect a test phone; the available Small_Phone AVD currently references a missing Android 37.1 system image.
- Run QA instrumentation (`./gradlew :app:connectedQaAndroidTest`); its identity/account fixtures live only in androidTest and avoid real Firebase/Ola calls.
- Test actual Google sign-in/cancel, token invalidation and cold start using a configured development project, then logout and switch accounts.
- Test real microphone/TTS in English, Hindi and Telugu, text fallback after microphone denial, permissions denial/recovery and pickup acquisition.
- Confirm actual Ola searches and Uber app/store handoff on a test phone. Automated tests use mocked providers/transcripts and cannot certify microphone hardware or an installed Uber app.
- Check TalkBack focus/labels, 320dp screens, landscape, keyboard and 1.4–2x text. Host previews cover compact, keyboard-reduced, large-text and localized screens.

No push, deployment, paid service activation or production database migration has been performed.

Implementation references: [Firebase Google sign-in with Credential Manager](https://firebase.google.com/docs/auth/android/google-signin), [Admin ID-token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens), and [revocation/session handling](https://firebase.google.com/docs/auth/admin/manage-sessions).
