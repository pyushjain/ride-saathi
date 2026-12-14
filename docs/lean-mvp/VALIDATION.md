# Lean MVP validation

All commands run in ride-saathi-lean. No production data, paid provider calls, deployment or live migrations.

## Android
From `android/` with ignored SDK/signing/Firebase configuration available:

```sh
./gradlew :app:assembleDebug :app:assembleQa :app:assembleRelease \
  :app:assembleQaAndroidTest :app:testDebugUnitTest :app:lintDebug \
  :app:validateDebugScreenshotTest --offline
```

Actual outcomes: debug, QA and unsigned release builds passed; QA instrumentation APK compiles; 63 JVM tests passed; lint passed (existing target/launcher/debug-network warnings are not release errors). All 54 host screenshot references passed (0 failures/errors/skips). Final combined Gradle run passed in 1m24s.

Screenshot references use real feature composables at 320–430dp, landscape, keyboard-reduced and 1.4x font sizes, with English/Hindi/Telugu variants. V1 baselines were inspected and adapted for platform voice/text search, explicit address retry and optional permissions. Initial reference comparison found intentional differences and two Layoutlib OOMs; reviewed baselines and a 4GB test heap fixed rendering. Inspect the report at `app/build/reports/screenshotTest/preview/debug/index.html`. Update baselines only after visual review: `./gradlew :app:updateDebugScreenshotTest`.

Device suite (compiled, **not executed**):

```sh
./gradlew :app:connectedQaAndroidTest
./gradlew :app:connectedQaAndroidTest -Pandroid.testInstrumentationRunnerArguments.fontScale=1.4
```

No device is attached. Both attempts to start Small_Phone read-only failed because its Android 37.1 system image is absent. The initial sandbox also prevented adb/Gradle cache locks; approved local execution resolved these permissions, not the missing image. QA identity/account fixtures are in androidTest only and avoid live Firebase/Ola. Tests inject transcripts through the same V0 final-transcript handler; this is not certification of microphone hardware or speech-service language support.

Existing ignored Firebase config copied byte-for-byte from original checkout. Google Services requires the common file at `app/google-services.json`; `src/main/google-services.json` is not its release fallback. Debug/common files lack a web OAuth client; QA has one. The new Credential Manager warning was resolved by handling NoCredentialException explicitly. No actual Google sign-in or signing fingerprint/provider check was performed. See OPERATIONS.md.

## Backend
From `backend/`:

```sh
uv sync --locked
uv run pytest -q
uv run python tests/validate_postgres.py
```

Actual outcomes: 57 pytest tests passed, including Firebase verification/revocation mocks, ownership, CRUD, retries/tombstones, import conflicts, prerequisites/completion, validation, configuration failure, rate limits and all original Ola tests. SQLite migration upgrade/check/downgrade/upgrade passed. Disposable PostgreSQL migration/schema parity and 16 account tests passed. The helper creates a new cluster/private Unix socket under /tmp and stops/removes it in finally; no existing database is addressed. TestClient needed approved execution outside the sandbox's thread/socket restriction. Remaining Starlette/httpx deprecation warning does not fail tests.

## Voice, search, maps, packaging and branch audit

```sh
node --test android/app/src/test/js/map-preview.test.cjs
git diff --exit-code origin/main -- \
  android/app/src/main/java/com/ridesaathi/app/core/speech \
  android/app/src/main/java/com/ridesaathi/app/core/location \
  android/app/src/main/java/com/ridesaathi/app/core/deeplink \
  android/app/src/main/java/com/ridesaathi/app/feature/home/VoiceController.kt \
  android/app/src/main/java/com/ridesaathi/app/domain/search \
  android/app/src/main/java/com/ridesaathi/app/data/places/RideSaathiPlaceSearchProvider.kt
(cd android && ./gradlew :app:dependencies --configuration debugRuntimeClasspath)
git diff --check
git worktree list
```

Actual outcomes: JS test passed; protected sources have no diff; runtime source/dependency audit found no Daily/WebRTC/VAD/Azure/Pipecat/LLM/voice-session API/models/workers. Only users/saved_places tables plus Alembic metadata exist. Android own storage never contains ID tokens; token refresh and persistence belong to Firebase. No secret configuration is tracked. Main/V1/unrelated branch heads unchanged; original main user changes left untouched.

## Before release
Real Google sign-in/cancel/restore/revocation, account switching, onboarding kill/retry, local-to-cloud conflicts, microphone denial/text fallback, English/Hindi/Telugu physical speech/TTS, pickup acquisition, Ola results, Uber installed/uninstalled handoff, TalkBack and 2x font tests still require a configured development backend/project and test device. Configuration and manual checklist: OPERATIONS.md. These tests have not been claimed as passed.

Final APK outputs: `android/app/build/outputs/apk/debug/app-debug.apk` (28.7 MiB), `qa/app-qa.apk` (27.9 MiB), `release/app-release-unsigned.apk` (23.1 MiB). Release artifact is unsigned and its default blank API URL must be set before distribution.
