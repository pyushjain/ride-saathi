# Lean account API

Every account endpoint requires `Authorization: Bearer <Firebase ID token>`. Ownership is resolved only from the verified UID; unknown request fields (including user IDs/provider IDs) are rejected. Success objects use UUIDs, UTC timestamps, profile `display_name`, `preferred_language`, and `onboarding_step`. Errors use `{error:{code,message}}`; invalid bodies return 400, invalid credentials 401, absent resources 404, prerequisites/conflicts 409, rate limits 429, configuration/unavailability 503.

| Method / path | Request / behavior |
|---|---|
| POST `/v1/user` | `{preferred_language: en/hi/te}`; create once or restore existing profile/preferences |
| GET `/v1/user` | Read current profile and onboarding state |
| PATCH `/v1/user/profile` | `{display_name}`; nonblank, at most 80 characters |
| PATCH `/v1/user/preferences` | `{preferred_language}` |
| PUT `/v1/user/onboarding` | `{onboarding_step: profile/home/saved_places/completed}`; name required beyond profile, Home required for saved_places/completed; completed is terminal |
| GET / PUT `/v1/user/home` | Read or replace singleton Home. PUT uses `{formatted_address,latitude,longitude}` |
| GET `/v1/user/saved-places` | `{places:[...]}`; active custom places; Home read separately |
| POST `/v1/user/saved-places` | `{client_id,label,aliases?,formatted_address,latitude,longitude}`; stable client UUID prevents duplicate retry creates |
| PATCH `/v1/user/saved-places/{UUID}` | Label/aliases and/or complete address+coordinate group. Non-null, nonempty patch |
| DELETE `/v1/user/saved-places/{UUID}` | 204; idempotent tombstone, custom places only |
| POST `/v1/user/import` | `{snapshot_id,display_name?,places:[{client_id,label,aliases?,is_home,formatted_address,latitude,longitude}]}`; max 100 per atomic batch; `{imported,preserved,already_imported}` |

Place labels/aliases: nonblank, at most 60 characters; up to 20 aliases. Addresses: nonblank, at most 1024 characters. Latitude/longitude are finite and in valid ranges. No fabricated provider IDs. Import preserves existing cloud Home/name/language and records snapshot completion in the user transaction. The Android backup remains intact; duplicate imported named locations are skipped.

Ola proxy is unchanged: unauthenticated GET `/v1/places/autocomplete` with `q` (3–200 trimmed characters), `language`, paired optional `lat`/`lng`. Success is `{places:[{address,latitude,longitude}]}`. Credentials stay server-side. Search uses a 50km boundary where main supplies location; current location is never replaced by an unrelated saved Home.
