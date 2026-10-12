# Validation

Run from active worktree. Never use production data/services.

- Android: `cd android && ./gradlew :app:assembleDebug :app:testDebugUnitTest`.
- Map preview: `node --test android/app/src/test/js/map-preview.test.cjs`.
- Backend: `cd backend && uv run pytest -q`.
- Database: disposable database only; `uv run alembic upgrade head`, inspect tables and downgrade/upgrade.
- Device: `./gradlew :app:connectedQaAndroidTest` when a disposable emulator, QA client config and signing are available.

Actual outcomes: discovery only. Initial `adb devices` cannot start daemon inside sandbox (socket permission); not a test pass.

Manual release QA: Google sign-in/cancel, cold start and token expiration, logout/account isolation, onboarding kill/retry at each step, deny microphone and search by text, Home/custom CRUD, legacy import retries and cloud conflicts, English/Hindi/Telugu at 320dp and 1.4–2x font size, TalkBack, say destination/select suggestion/confirm, Uber handoff with and without Uber installed. No live deployment performed.

Milestone 1: `./gradlew :app:assembleDebug :app:testDebugUnitTest --offline` passed. Existing ignored Google client files and local.properties reused from original checkout without displaying contents. Gradle needs sandbox escalation for installed cache lock access.

Milestone 2: assembleDebug + testDebugUnitTest passed (29s, dependencies downloaded). New HTTP tests verify one token refresh, unchanged mutation body, no redirects, second 401 failure and HTTPS requirement. Debug/main configurations have no web OAuth client; QA has a web client for both base and .qa IDs. Real Google sign-in requires corrected debug/release local config and registered signing SHA hashes.

Milestone 3: `.venv/bin/python -m pytest -q`: 56 passed. `.venv/bin/python tests/validate_postgres.py`: migration upgrade/check/downgrade/upgrade passed, 16 account tests passed. A new local cluster/private Unix socket under /tmp was stopped and removed afterward; no external database used. TestClient needed sandbox escalation; SQLite/PG timezone outputs normalized to UTC.

Milestone 4: assembleDebug + testDebugUnitTest passed; 63 JVM tests including stable legacy identifiers, source preservation, invalid legacy filtering and alias/cache round-trip. Account authentication UI is integrated, but real Google sign-in has not run. No Android device is attached.

Milestone 5: assembleDebug/testDebugUnitTest passed. 50 screenshots rendered and then `validateDebugScreenshotTest` passed. Inspected migrated Home at large font scale and authentication against V1 references. Lean baselines include text search and optional-permission Continue. Initial comparison: 18 failures, including two renderer OOMs; fixed renderer heap and reviewed/adapted baselines. QA test APK built before fixture changes; updated suite currently recompiling.

Milestone 6: `assembleQa`, `assembleQaAndroidTest`, `testDebugUnitTest`, `lintDebug` passed. QA fixtures compile only into androidTest, never runtime. `node --test ...map-preview.test.cjs`: 1 passed. Runtime source and debug dependency graph audit found no Daily/WebRTC/VAD/Azure/voice API/model/worker dependencies. Protected main sources (`core/speech`, `core/location`, `core/deeplink`, VoiceController, domain/search, Ola Android provider) have no diff. No physical voice recognition or Uber launch was executed.

Final backend checks: 57 pytest tests passed; disposable PostgreSQL migrations/parity + 16 account tests passed. Release's initial missing Google Services config was corrected by copying the existing ignored config byte-for-byte to app/google-services.json, the plugin's common fallback path. Web OAuth setup remains external.
