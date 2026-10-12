# Progress

Completed: milestones 0 and 1: discovery; V1 theme, primitives and illustrations ported.
Current: milestone 3 minimal backend.
Next: selectively copy UI theme/components/assets; prepare ignored local build configuration; compile; then authentication and lean backend.
Files modified: docs/lean-mvp handoff documents.
Latest checkpoint: aa9b9cc; Firebase client checkpoint being created.
Tests: assembleDebug and testDebugUnitTest passed (offline Gradle, 1m31s). adb startup blocked by sandbox socket permission; retry via approved local execution when instrumentation is ready.
External configuration: inspect existing Google client registrations without revealing credentials. No service deployment authorized.
Remaining: milestones 1–7.

Milestone 2: FirebaseIdentity and account-only HTTP client compile; 401 refresh/retry and insecure endpoint tests pass. Google sign-in UI/lifecycle wiring follows in milestone 4. Existing debug/main Firebase configs lack a web OAuth client; QA has one. No credentials invented.

Milestone 3 complete: Firebase verification; user/onboarding/place modules; lean migration; transactional import and retry identifiers. 56 backend tests pass; disposable PostgreSQL schema parity + upgrade/downgrade/re-upgrade and 16 account tests pass. Current milestone 4 integration compiles and 60 JVM tests pass; add migration-specific Android coverage before checkpoint. Latest completed checkpoint 63ed72f.

Milestone 4 complete: illustrated account onboarding, server resume, per-UID cache, permanent V0 snapshot, first-account import claim, chunked stable import IDs and restored aliases. Android debug build and 63 JVM tests passed. Current: milestone 5 full screen integration. Latest checkpoint: 0ad9b27. No device attached; /opt/android-sdk lacks emulator binary; investigate other SDK location before classifying device tests blocked.
