# Lean MVP execution plan

## Objective and branch safety
Deliver V1 design and Firebase-owned accounts on main's platform voice / Ola / Uber architecture. Source: origin/main (0559ffa), selective reference: origin/v1-release (eb36892). Destination: feat/lean-mvp in ride-saathi-lean only. Reference is read-only; no push, deployment, production migrations or secret changes.

## Architecture / migration inventory
Main: Activity-lifetime AppSession and Compose controllers, SharedPreferences Profile/SavedPlace, SpeechRecognizerController + TextToSpeechController, DestinationResolver/VoiceCommands, FastAPI app/main.py with routes/places.py + services/ola_maps.py. No database.
Reference: core/ui theme/components and drawable-nodpi illustrations; illustrated onboarding and screen previews; AccountController/OnboardingApi; backend modules/users,onboarding,saved_places and db models. Account/search/provider assumptions and online voice calls need adaptation. Do not copy V1 application assembly, speech, sync, agent or voice modules.
Target: preserve main search/speech/location/deeplink controllers; selective V1 UI; Credential Manager + Firebase Auth; serialized account operations and per-account local cache with non-destructive legacy import; FastAPI identity dependency + SQLAlchemy transactions + two account tables + Alembic.

## API contracts
Keep GET /v1/places/autocomplete?q=&language=&lat=&lng= and {places:[{address,latitude,longitude}]} unchanged, unauthenticated.
Account endpoints follow V1 /v1/user, /profile, /preferences, /onboarding, /home, /saved-places. Location input is formatted_address + latitude + longitude (no invented provider IDs). Add aliases and client-generated UUID for retry-safe creation. Legacy import is transactional and preserves cloud Home/name/language; conflicts remain in a local backup. All ownership comes from verified Firebase UID.
Onboarding states: profile -> home -> saved_places -> completed, with persisted name and Home prerequisites and idempotent transitions. Completed stays completed.

## Milestones
0. Verify worktrees, inventory both implementations, inspect preview references, write handoff docs.
1. Port visual theme, primitives, illustrations. Compile/checkpoint.
2. Credential Manager/Firebase session and request token handling. Tests/checkpoint.
3. Minimal authenticated account backend, migrations, ownership/transition/import tests. Checkpoint.
4. Server-driven onboarding, lifecycle recovery and legacy reconciliation. Checkpoint.
5. Complete V1 screen integration with V0 actions. Checkpoint.
6. Voice/search/Uber regressions and infrastructure audit. Checkpoint.
7. Android/backend builds/tests, local migrations, screenshot/instrumentation where available; final configuration and QA docs/checkpoint.

## Dependencies and validation
Only Firebase Auth, Credential Manager/googleid, required UI/test dependencies; SQLAlchemy, Alembic, psycopg, Firebase Admin backend. Existing SDK/config/signing preserved in ignored files. No paid voice or AI dependencies.
Discover Gradle/uv commands; run assembleDebug, testDebugUnitTest, pytest and JS map tests. Use disposable SQLite/PostgreSQL for account/migration tests, mocked Firebase/Ola. Device and Google sign-in require available emulator and valid project configuration; document actual blocked checks.

## Acceptance
Android debug builds; applicable screens follow V1; account persists/resumes with required Home/name; cloud CRUD and safe legacy import; English/Hindi/Telugu; text and platform voice resolve destinations; Ola contract and Uber handoff preserved; no online voice pipeline; automated tests pass and external QA blockers documented; only active branch changed.

## Result
Milestones 0–7 implemented and locally validated. See PROGRESS.md for checkpoint history, VALIDATION.md for actual commands/outcomes, API.md for the account contract and OPERATIONS.md for configuration/device QA prerequisites. External Google sign-in and physical Android voice/Uber checks remain unverified as explicitly documented.
