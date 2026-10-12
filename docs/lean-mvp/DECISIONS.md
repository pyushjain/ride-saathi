# Decisions

- Main is the implementation foundation. V1 speech, voice sessions, profile-sync installations, agents and application assembly are excluded.
- One Ola API contract: main's places array and lat/lng parameters. Account HTTP client does not perform place search.
- Saved coordinates/address are sufficient; provider identifiers are not required. Keep local aliases used by V0 voice resolution.
- Use PostgreSQL in deployment and SQLite only for isolated tests. Two tables: users and saved_places. Legacy retry identifiers live on saved places; no audio/history tables.
- Firebase SDK owns credential persistence and token refresh. Android never stores ID tokens. Backend verifies UID and rejects client ownership fields.
- Preserve a legacy snapshot before cloud reconciliation; cloud values win existing conflicts; imports are idempotent. Cache each account separately and clear active view on logout/account switching.
