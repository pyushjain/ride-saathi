# Ride Saathi — Authentication, Onboarding & Places API

Contract version: **1.1.0** · OpenAPI: **3.1.1** · Base path: **`/v1`**

This document defines service behavior and Android integration. The companion `ride-saathi-openapi.yaml` defines the exact wire contract: operation IDs, authentication, parameters, bodies, response schemas, headers, and errors. Implement both together; do not infer additional fields or transitions. This is a proposed implementation contract, not a claim that the backend already implements it.

## 1. Decisions and API surface

- The backend generates saved-place UUIDs. Create with `POST`; edit with `PATCH`.
- Only `PUT /v1/user/onboarding` changes an existing user's onboarding state. Other writes work identically during onboarding and later from Settings.
- `onboarding_step` means the **current resumable onboarding screen**, or `completed`. It no longer means the next incomplete task.
- Use `PUT` for onboarding because the client supplies the complete writable representation, `{ "onboarding_step": ... }`. Repeating it has the same intended effect. The completion timestamp is server-managed.
- Places providers sit behind a backend adapter. Responses identify the source provider, while the frontend uses one normalized contract.

| Method | Path | Operation ID | Success |
|---|---|---|---|
| POST | `/v1/user` | `bootstrapUser` | 200 existing / 201 created |
| PATCH | `/v1/user/profile` | `updateUserProfile` | 200 User |
| PATCH | `/v1/user/preferences` | `updateUserPreferences` | 200 User |
| PUT | `/v1/user/onboarding` | `setUserOnboarding` | 200 Onboarding |
| GET | `/v1/user/home` | `getUserHome` | 200 SavedPlace |
| PUT | `/v1/user/home` | `putUserHome` | 200 updated / 201 created |
| GET | `/v1/user/saved-places` | `listSavedPlaces` | 200 SavedPlaceList |
| POST | `/v1/user/saved-places` | `createSavedPlace` | 201 SavedPlace |
| PATCH | `/v1/user/saved-places/{id}` | `updateSavedPlace` | 200 SavedPlace |
| DELETE | `/v1/user/saved-places/{id}` | `deleteSavedPlace` | 204, no body |
| GET | `/v1/places/autocomplete` | `autocompletePlaces` | 200 AutocompleteResponse |

Remove the old saved-place `PUT` operation and `POST /v1/user/onboarding/complete` from the target V1 contract and Android callers. Do not leave an alternate route that silently advances onboarding.

## 2. Architecture and shared rules

```mermaid
flowchart TD
    A[Android] -->|Google sign-in| F[Firebase Auth]
    A -->|Firebase ID token| B[FastAPI]
    B -->|Verify identity| V[Firebase Admin SDK]
    B --> D[(PostgreSQL)]
    B --> P[Places service]
    P --> O[Ola adapter]
```

Every operation requires `Authorization: Bearer <firebase_id_token>`. Verify the token's signature, issuer, audience, expiry and accepted account/revocation state using Firebase Admin; resolve the internal user from the verified UID. Never accept `user_id`, `firebase_uid`, ownership, timestamps, or resource IDs in writable bodies. No separate Ride Saathi access token is issued.

Except for bootstrap, a valid Firebase identity without a Ride Saathi user returns `404 USER_NOT_FOUND`. Android then bootstraps. Return `401 UNAUTHENTICATED` for invalid credentials, including revoked tokens or disabled accounts; verification infrastructure failure is `503`, not an invalid-credential verdict.

- JSON requests use `Content-Type: application/json`. A nonempty JSON body is required for each write except DELETE. No body is accepted by GET or DELETE.
- Reject unknown body fields and unknown query parameters with `422`. Omitted PATCH fields are unchanged; explicit `null` is invalid. Empty PATCH objects are invalid.
- Trim `display_name`, `label`, `formatted_address`, and search `q` before length validation. Count Unicode characters. Treat provider IDs as opaque: never lowercase, trim, translate, or reinterpret them; reject blank/whitespace-only IDs.
- JSON numbers must be finite numbers, not strings or booleans. UUID path parameters must parse as UUIDs. Query numbers and booleans use ordinary URL representations; all coordinate pairs must be complete.
- Response timestamps use UTC RFC 3339 with `Z`. Return all fields marked required, including nullable fields. All responses include `X-Request-ID` and `Cache-Control: no-store`.
- Error request IDs match the response header. Do not return tokens, stack traces, SQL/Firebase exceptions, or raw provider errors. Do not log Authorization headers, raw search text, addresses, or coordinates.
- Apply cheap global/IP limits before expensive work, then verified-user limits before provider calls. Document deployment limits in configuration; `429` includes integer `Retry-After` seconds. Rate limiting may precede other error responses.

### Error envelope

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [{"field": "body.label", "reason": "must not be blank"}],
    "request_id": "req_01"
  }
}
```

`details` is optional. Field paths use `body.`, `query.`, or `path.` prefixes; onboarding prerequisites may use `display_name` or `home`. Clients branch on `error.code`, never on message text.

| Status | Error code | Meaning |
|---|---|---|
| 400 | `INVALID_JSON` | Malformed JSON syntax |
| 401 | `UNAUTHENTICATED` | Missing/invalid credentials; include `WWW-Authenticate: Bearer` |
| 404 | `USER_NOT_FOUND` | Bootstrap required |
| 404 | `HOME_NOT_FOUND` | Current user has no Home |
| 404 | `SAVED_PLACE_NOT_FOUND` | Unknown, foreign-owned, or HOME ID on custom-place route |
| 404 | `PLACE_NOT_FOUND` | Selected provider cannot resolve the place |
| 409 | `ONBOARDING_PREREQUISITE_MISSING` | Required persisted name/Home is missing |
| 409 | `ONBOARDING_ALREADY_COMPLETED` | Attempt to reopen completed onboarding |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | JSON write sent with an unsupported content type |
| 422 | `VALIDATION_ERROR` | Missing/invalid fields, invalid enum, partial location group, unsupported provider |
| 429 | `RATE_LIMITED` | Ride Saathi client/user limit exceeded |
| 500 | `INTERNAL_ERROR` | Unexpected application error |
| 502 | `PLACES_UPSTREAM_ERROR` | Provider failure or malformed provider response |
| 503 | `SERVICE_UNAVAILABLE` | Required infrastructure unavailable |
| 503 | `PLACES_UNAVAILABLE` | Provider credentials/configuration/quota unavailable |
| 504 | `PLACES_TIMEOUT` | Provider request deadline exceeded |

The OpenAPI operation responses enumerate which of these apply. An empty autocomplete result is a successful `200`, never `404`. Provider quota exhaustion is not a user `429`. Framework-level unknown routes and unsupported methods retain `404`/`405`; adapt their bodies to `ROUTE_NOT_FOUND`/`METHOD_NOT_ALLOWED` in this envelope and include `Allow` on 405. Gateway-generated failures may not follow the application envelope.

## 3. Authentication and user data

### `POST /v1/user`

Request: `{ "preferred_language": "te" }`, required, enum `en | hi | te`.

For a new Firebase UID, create a backend UUID, initialize trusted Firebase email, email verification, photo and display name, store the requested language, and set `onboarding_step=profile`, `onboarding_completed_at=null`. If an optional Firebase claim is absent, use null (false for absent email verification); invalid or oversized optional name/photo claims become null. Never use email to merge identities.

For an existing UID, refresh email, email verification and photo from trusted claims; preserve the user-edited display name, stored language and onboarding state. Update `last_seen_at`; return the stored language as authoritative. Android synchronizes its local language with the response. `last_seen_at` records successful bootstrap time, not every API call.

Return the same `User` schema with `201` on creation or `200` on an existing user. Enforce `UNIQUE(firebase_uid)`; handle a concurrent insert conflict by loading/updating the existing row and returning `200`, not an error or duplicate account. Bootstrap can be retried after an ambiguous network failure.

### `PATCH /v1/user/profile`

Request: `{ "display_name": "Piyush" }`. Name is required, trimmed, 1–80 characters, Unicode allowed. Return `200 User`. Saving or confirming a name never changes onboarding state.

### `PATCH /v1/user/preferences`

Request: `{ "preferred_language": "hi" }`. Return `200 User`. This is the only endpoint changing an existing user's stored language. Android changes its local locale after success. Onboarding is unchanged.

### User contract

All fields below are required in the response; only the explicitly nullable ones may be null. `firebase_uid` stays internal.

| Field | Type / rule |
|---|---|
| `id` | Backend-generated UUID |
| `email` | string ≤320 or null |
| `email_verified` | boolean |
| `display_name` | string 1–80 or null |
| `photo_url` | URI string ≤2048 or null |
| `preferred_language` | `en`, `hi`, `te` |
| `onboarding_step` | `profile`, `home`, `saved_places`, `completed` |
| `onboarding_completed_at` | UTC timestamp or null |
| `created_at`, `updated_at`, `last_seen_at` | UTC timestamps |

## 4. Explicit onboarding state

### `PUT /v1/user/onboarding`

```json
{"onboarding_step": "home"}
```

```json
{
  "onboarding_step": "home",
  "onboarding_completed_at": null
}
```

Only the four lowercase values are accepted. Uppercase labels such as PROFILE are UI/documentation names, not wire values. Validate the target against persisted data inside a transaction, not against fields supplied by Android.

| Target | Preconditions while onboarding is incomplete |
|---|---|
| `profile` | None |
| `home` | Nonblank persisted `display_name` |
| `saved_places` | Nonblank name and persisted Home |
| `completed` | Nonblank name and persisted Home; custom saved places are optional |

Any incomplete state may move to any other target whose prerequisites are met. Thus `home → profile` and `saved_places → home` are allowed without deleting data. There is no requirement to enforce adjacent screens on the server. The client normally follows Profile → Home → Saved Places → Completed.

Completion sets the timestamp exactly once. Repeating `completed` returns the original timestamp. **Completed is terminal**: later settings edits do not reopen onboarding; an explicit request from `completed` to another state returns `409 ONBOARDING_ALREADY_COMPLETED`. This preserves the original product rule while allowing Back during initial setup.

For incomplete users, requests that set the existing state still validate its prerequisites, then return it without changing timestamps. `updated_at` changes only if the state changes. For missing prerequisites, return `409 ONBOARDING_PREREQUISITE_MISSING` with details naming every missing requirement; make no state change. A populated Firebase name counts as a persisted name; V1 does not store a separate name-confirmation flag.

### Android navigation sequence

```mermaid
sequenceDiagram
    participant A as Android
    participant B as FastAPI
    participant D as PostgreSQL
    A->>B: PATCH /user/profile (name)
    B->>D: Save name only
    B-->>A: 200 User (step unchanged)
    A->>B: PUT /user/onboarding (home)
    B->>D: Validate name; persist home step
    B-->>A: 200 Onboarding
    A->>A: Display Home
    opt User presses Back
        A->>B: PUT /user/onboarding (profile)
        B->>D: Persist profile step; keep saved data
        B-->>A: 200 Onboarding
        A->>A: Display Profile
    end
```

Use the same save-then-set-step sequence for Home → Saved Places. Continue/Skip on Saved Places both send `completed`. Pressing Back only changes the step; it does not save an unsubmitted form.

Serialize state writes and disable repeated navigation taps while one is pending. Display the target screen after success; on failure keep the current screen and offer retry. Do not enqueue offline step writes for later replay. If a data write succeeds but the step write fails, retain the saved data and retry only the step write. After a restart or ambiguous state-write failure, bootstrap to recover server state before new navigation. Multiple devices use last committed valid state, with completion terminal; V1 adds no revision/ETag protocol.

Permissions remain device-local. Check microphone/location when the feature needs them; denial or a permission settings detour does not create a fifth state or change the stored step. A completed account stays completed even when a new device needs permissions.

## 5. Home and custom saved places

### Shared location fields: `PlaceInput`

| Field | Required | Validation |
|---|---|---|
| `provider` | yes | Lowercase registered provider key; currently only `ola` |
| `provider_place_id` | yes | Nonblank opaque string, 1–512 chars |
| `formatted_address` | yes | Trimmed string, 1–1024 chars |
| `latitude` | yes | Number, −90 through 90 |
| `longitude` | yes | Number, −180 through 180 |

Provider keys follow `^[a-z][a-z0-9_-]{0,31}$`. Keep them as an extensible string in frontend models, not an exhaustive enum; the server accepts only registered providers. A registered but temporarily disabled provider may still appear on an existing saved place. Do not rewrite its ID to the active provider's namespace.

Coordinates use WGS84 decimal degrees. Android receives a normalized address and coordinates in autocomplete results before saving. V1 validates this client-supplied snapshot structurally; it does not independently attest that the address/coordinates belong to the provider ID or re-query a provider on every save. Treat it as user-entered location data. Persisting a label change must not depend on provider availability.

`SavedPlace` contains all five location fields plus backend UUID `id`, string `label` (1–60), `created_at`, and `updated_at`. It omits `user_id` and internal `type`. Resource identity (`id`) and external identity (`provider`, `provider_place_id`) are different things. Labels and external place identities need not be unique within a user's custom places.

### `GET /v1/user/home` / `PUT /v1/user/home`

GET returns `200 SavedPlace` or `404 HOME_NOT_FOUND`. PUT requires exactly `PlaceInput`, creates the Home with `201` or replaces its entire location with `200`. The backend sets `type=HOME`, `label=Home`, and the current user ID. Preserve the UUID and `created_at` on replacement. A repeated identical PUT returns the existing representation without changing `updated_at`.

Enforce at most one Home per user in the database. Home is not deletable in V1. Neither saving nor changing Home updates onboarding.

### `GET /v1/user/saved-places`

Return `{ "places": [ ... ] }`, or `{ "places": [] }`, containing only the current user's CUSTOM rows. Sort by `created_at ASC, id ASC`. V1 returns the entire collection without pagination or an invented maximum count. Home is retrieved separately.

### `POST /v1/user/saved-places`

```json
{
  "label": "Doctor",
  "provider": "ola",
  "provider_place_id": "example-ola-place-id",
  "formatted_address": "Ameerpet, Hyderabad, Telangana, India",
  "latitude": 17.4375,
  "longitude": 78.4483
}
```

Require `label` plus every `PlaceInput` field. The backend generates the UUID and assigns `type=CUSTOM` and the authenticated user ID. Return `201 SavedPlace`. Android stores the response `id` for subsequent PATCH/DELETE calls. Reject a body `id` or `user_id` with `422`.

**Retry semantics:** this POST is not idempotent. Two successful POSTs create two rows, including identical bodies. V1 does not add an idempotency-key protocol. Disable repeated submit taps; after a timeout/connection loss with unknown commit outcome, refresh the list and let the user resolve whether to retry. Do not automatically replay creation. Matching labels/coordinates alone does not prove that a row is the outcome of this request. A definite pre-write 401 or validation error can be corrected and retried.

### `PATCH /v1/user/saved-places/{id}`

Name-only edit:

```json
{"label": "Family doctor"}
```

Location edit: send all five `PlaceInput` fields, optionally with `label`. All fields stay flat, matching the create contract. If any location field appears, **all five must appear together**; return `422` for a partial group. This prevents a new provider ID from being paired with old coordinates. `{}` and null values are invalid.

Resolve the authenticated user, then scope the read and write to the owner and CUSTOM type:

```sql
SELECT * FROM saved_places
WHERE id = :id AND user_id = :authenticated_user_id AND type = 'CUSTOM'
FOR UPDATE;
```

Perform the update in the same transaction, keeping the same ownership/type filter. A missing row, foreign-owned row, or Home ID returns the same `404 SAVED_PLACE_NOT_FOUND`. Do not perform an unscoped lookup and expose whether the row exists. Do not upsert on PATCH. Do not permit owner, type, or ID changes.

Return `200 SavedPlace` with only supplied fields changed, retaining `id` and `created_at`. An identical assignment leaves `updated_at` unchanged. Serialize modifications using the row lock; concurrent updates to the same fields use last committed write. Do not replay stale PATCH requests after a later edit.

### `DELETE /v1/user/saved-places/{id}`

Use the same ownership/type predicate, preferably `DELETE ... RETURNING id`. Return `204` with no body when deleted, otherwise `404 SAVED_PLACE_NOT_FOUND`. Repeating a successful delete returns `404`; its intended effect remains idempotent. This route cannot delete Home and never changes onboarding.

## 6. Ola place lookup

### `GET /v1/places/autocomplete`

Example (URL-encode the query in real requests):

```http
GET /v1/places/autocomplete?q=Ameerpet&language=en&latitude=17.4375&longitude=78.4483&radius_m=50000&limit=5
```

| Query parameter | Required | Contract |
|---|---|---|
| `q` | yes | Trimmed search text, 2–200 characters |
| `language` | no | `en`, `hi`, `te`; default current user's stored language |
| `latitude`, `longitude` | yes | Both required; valid coordinate bounds |
| `radius_m` | no | Integer 1–50000, default 50000 |
| `limit` | no | Integer 1–5, default 5; maximum returned, not a guaranteed count |

Android must send the user's current device coordinates with every search; the API
rejects requests missing either coordinate. If Android cannot obtain a current fix,
it must stop the search and ask the user to enable location access/services and
retry. The API passes Ola `location`, `radius` (default 50 km), and
`strictbounds=true`.

```json
{
  "provider": "ola",
  "suggestions": [
    {
      "provider": "ola",
      "provider_place_id": "example-ola-place-id",
      "primary_text": "Ameerpet Metro Station",
      "secondary_text": "Ameerpet, Hyderabad, Telangana, India",
      "formatted_address": "Ameerpet Metro Station, Ameerpet, Hyderabad, Telangana, India",
      "latitude": 17.4375,
      "longitude": 78.4483
    }
  ],
  "attributions": []
}
```

Autocomplete returns only Ola predictions that include a valid opaque place ID,
formatted address, and coordinates. Predictions missing required location data are
omitted because this API does not expose a separate place-details lookup. The
normalized coordinates and address are saved directly after user selection.
Ola is the only supported provider; no provider switch or search-session token is
used. The backend preserves ranking, removes duplicate provider IDs, and returns
at most `limit` results. Empty matches return `200` with an empty suggestions list.

Android debounces by about 300 ms, clears results under two trimmed characters,
cancels stale searches, and reuses lookup for Home, saved places, destination, and
pickup. Search does not modify account data until the user selects and saves a place.

## 7. Persistence and implementation requirements

Use separate router, schema, service, repository, and provider-adapter responsibilities. Services own transactions and business rules; authentication dependencies supply the trusted user; repository calls require that user's internal ID.

`users` stores the User fields plus unique non-null `firebase_uid`. `saved_places` stores the SavedPlace fields plus `user_id` foreign key and internal `type` (`HOME` or `CUSTOM`). Generate all resource UUIDs on the backend. Use TIMESTAMPTZ for timestamps. No API-specific duplicate onboarding booleans or device permission fields are needed.

Required database constraints/indexes:

```sql
CREATE UNIQUE INDEX users_firebase_uid_uq ON users(firebase_uid);
CREATE UNIQUE INDEX saved_places_one_home_per_user
    ON saved_places(user_id) WHERE type = 'HOME';
CREATE INDEX saved_places_user_type_order
    ON saved_places(user_id, type, created_at, id);
```

Add NOT NULL and CHECK constraints for enum values, coordinate bounds, nonblank bounded text, and `HOME ⇒ label='Home'`. Enforce:

```text
(onboarding_step = 'completed') ⇔ (onboarding_completed_at IS NOT NULL)
```

Use a user-row lock for onboarding changes and Home upserts, and a saved-place row lock for custom-place edits. Acquire the user lock before any place lock when both are needed. Onboarding prerequisite checks and state/timestamp writes belong to one transaction. Resolve concurrent Home creation through the unique index/upsert and retain a single resource ID. All timestamps come from the backend; no-op resource writes preserve `updated_at`.

The only code that initializes onboarding is new-user bootstrap; the only code that changes existing onboarding is the onboarding service. Profile/Home/place services must not call it indirectly. Preserve existing UUIDs during migration; server-generated IDs apply to new records. Deploy updated callers and backend contract together if old clients are already active.

### Acceptance criteria for coding agents

Implement meaningful integration tests for these behaviors; fixtures must include two different authenticated users:

- Repeated/concurrent bootstrap yields one user; existing name/language/onboarding survive bootstrap.
- Missing/invalid/revoked credentials return 401; a valid unbootstrapped UID receives USER_NOT_FOUND outside bootstrap.
- Saved-place POST returns a server UUID; request IDs/owner/type fields are rejected. Two POSTs create two rows by design.
- PATCH supports label-only and full-location edits; rejects empty/null/partial-location bodies; missing rows never create records.
- Another user's PATCH and DELETE return the same 404 as an unknown ID and leave the owner's row unchanged. Home IDs cannot be modified through custom-place routes; lists never leak foreign rows.
- Profile, preferences, Home and custom-place mutations never advance or regress onboarding.
- `profile → home → profile` works with a name; moving to Saved Places or Completed without Home returns 409 and preserves state.
- Continue/Skip can complete with zero custom places; completion timestamp is stable on retry; completed onboarding cannot reopen.
- Concurrent Home creation yields one row and stable ID; identical PUT and PATCH assignments preserve timestamps.
- Autocomplete validates paired coordinates, radius dependencies, query length and unknown parameters; empty matches return 200; stale UI responses cannot replace newer suggestions.
- The Ola adapter normalizes responses to the API schemas; autocomplete drops predictions without valid coordinates/address so clients can save selected results directly.
- Provider timeout/quota/error mapping, attribution fields, and all documented response examples conform to the OpenAPI schemas.

Validate the YAML with an OpenAPI 3.1 validator. Configure FastAPI's error handlers to emit the documented envelope rather than its default validation response. Use the same contract to generate/check Android DTOs and compare the implemented `/openapi.json`; descriptions contain service rules that JSON Schema cannot enforce by itself.

## 8. Reference basis

- [OpenAPI 3.1.1 specification](https://spec.openapis.org/oas/v3.1.1.html): machine-readable API document structure, reusable components, security and schema definitions. This version is an explicit compatibility target, not a claim about the latest version.
