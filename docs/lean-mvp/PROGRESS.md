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

Milestone 5 complete: V1 Home/search/place editor/settings/confirmation/tutorial and shell connected to platform voice, text search, result pagination, profile/name/language, logout and backup restoration. Debug build + JVM suite passed. 50 host screenshots now validate against visually reviewed lean baselines (initial V1 comparison had intentional Home/text-control differences and renderer OOM; 4GB test heap fixed rendering). Current milestone 6: compile adapted account/voice instrumentation and audit runtime dependencies. Latest checkpoint a59c8e7.

Milestone 6 complete: JVM voice/parser/search regressions (63 tests), JS map check, protected source parity and dependency audits pass. QA app + adapted instrumentation compile; tests cover account resume, logout, persistent CRUD, cached aliases, local migration ownership, text entry, transcript selection/cancellation and encoded Uber handoff. Device execution is blocked by missing Android 37.1 AVD system image (no attached device); real microphone/Google/Uber QA remains required. Latest checkpoint c104e3a. Current milestone 7: final build variants, 54 screenshots, backend/PG checks, operational docs and clean Git verification.
