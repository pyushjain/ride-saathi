# Lean MVP progress

## Current state
Implementation and local verification milestones 0–7 complete. Remaining work is external configuration and device release QA listed below. No push, deployment, paid service activation or production data/migrations performed.

Active worktree: ride-saathi-lean, feat/lean-mvp. Main remains 0559ffa; read-only V1 reference remains eb36892. Original main checkout has user-owned .gitignore/config/tooling changes which were not modified.

## Completed
- V1 theme, primitives, illustrations, five intro slides, language/auth/name/permission/Home/everyday-place screens.
- Google Credential Manager + Firebase Auth, SDK session/token refresh, one HTTP 401 refresh retry, auth/configuration recovery, account logout.
- FastAPI Firebase-owned profile/preferences, onboarding and Home/custom-place CRUD; two SQLAlchemy tables and independent Alembic migration chain.
- Server-driven onboarding resume and prerequisites, per-UID cache, permanent original V0 snapshot, first-account import claim, stable transactional import batches and create UUIDs, deletion tombstones, voice alias preservation.
- V1 Home/search/editor/settings/confirmation/tutorial/navigation wired to V0 voice/text/location/Ola/Uber. Added explicit text search, result pagination and address-search retry, account/profile controls and backup browsing.
- QA-only identity/account fixtures and updated device regression tests. Main speech/location/deeplink/parser/resolver/Ola client sources unchanged.

## Checkpoints
| Milestone | Commit |
|---|---|
| Discovery + UI foundation | aa9b9cc |
| Firebase client | 63ed72f |
| Account backend | 0ad9b27 |
| Onboarding + reconciliation | a59c8e7 |
| Integrated V1 UI | c104e3a |
| Voice/account regression fixtures | 493e05d |

Latest prior validated checkpoint: 493e05d. The final integrated checkpoint contains this completed handoff; obtain its exact hash with `git log -1 --oneline`.

## Validation so far
63 Android JVM tests; debug/QA/unsigned release builds; QA instrumentation APK compilation; Android lint; 54 host screenshots; JS map test all passed. Backend: 57 pytest tests passed. Disposable PostgreSQL: migrations upgrade/check/downgrade/upgrade and 16 account tests passed; cluster stopped and removed.

## External blockers / next release actions
- No attached Android device; Small_Phone AVD references missing Android 37.1 system image. Instrumentation execution, real microphone/TTS and actual Uber handoff are untested. Install a disposable test image or use a test phone, then run the QA suite and manual QA in OPERATIONS.md.
- Debug/common Firebase configs lack web OAuth client ID. QA config includes one, but real sign-in/provider enablement/signing fingerprints have not been tested. Supply correct per-variant client files and development Admin/project configuration; no Firebase settings or credentials were invented/changed.
- Supply backend PostgreSQL/Firebase/Ola environment and release HTTPS API URL. Migration commands documented only; no live service was used.

## Files changed
Android: core UI/resources, account API/identity/controller, AppSession/DI, local cache and models, onboarding and feature screens, navigation/localization, debug/screenshot/device/JVM tests, Gradle and README.
Backend: identity/errors/rate limits, account modules, DB/migrations, entry-point/router registration, tests/lock/dependencies, Docker/Compose environment templates and README.
Operational source of truth: EXECUTION_PLAN.md, DECISIONS.md, VALIDATION.md, API.md, OPERATIONS.md.
