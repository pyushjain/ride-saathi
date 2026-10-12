# Decisions

- Main is the implementation foundation. V1 speech, voice sessions, profile-sync installations, agents and application assembly are excluded.
- One Ola API contract: main's places array and lat/lng parameters. Account HTTP client does not perform place search.
- Saved coordinates/address are sufficient; provider identifiers are not required. Keep local aliases used by V0 voice resolution.
- Use PostgreSQL in deployment and SQLite only for isolated tests. Two tables: users and saved_places. Legacy retry identifiers live on saved places; no audio/history tables.
- Firebase SDK owns credential persistence and token refresh. Android never stores ID tokens. Backend verifies UID and rejects client ownership fields.
- Preserve a legacy snapshot before cloud reconciliation; cloud values win existing conflicts; imports are idempotent. Cache each account separately and clear active view on logout/account switching.

- Retry-safe CRUD: a stable client UUID belongs to each create draft; custom deletes are soft tombstones, preventing late creates from resurrecting a removed place. Complete server reads reconcile ambiguous mutations; imported snapshot UUIDs remain on users even after deletes/renames.
- Account cache is scoped to Firebase UID. V0 raw keys and a durable snapshot are retained; first-account claim prevents importing another person's local backup into a later account. Completed V0 profiles can advance after valid import. No installation-sync, agent-memory or history tables.
- Required server name/Home rules mirror V1, including reversible incomplete states and terminal completed state. Permissions are reviewed locally; microphone denial permits all text and touch flows. Location is still required at place search/pickup by the preserved V0 lookup policy.
- AccountApi/AccountIdentity are small test seams with Firebase/HTTP implementations by default. Fake implementations exist only in androidTest and are installed by the QA test runner; runtime builds have no fake login or cloud data.
- V1 screenshots were inspected before porting. Lean baselines retain its palette/artwork/layout and account onboarding but adapt Home to Android speech, add text search, restore main attribution and show explicit address-search retry. Renderer needs a 4GB test heap for the illustrated suite.
- The V0 core speech, location, Uber, place-search provider and parsing/resolution sources remain byte-identical to origin/main. New touch pagination actions call existing controller methods.
