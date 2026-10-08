# Ride Saathi V1 API

FastAPI implements authentication, onboarding, saved-place, places, and voice session
operations. See the [account contract](../docs/api/ride-saathi-onboarding-api-spec.md)
and [voice session guide](../docs/api/voice-sessions.md).
Optional Azure streaming recognition, R2 recordings, and transcript events are described
in the [STT guide](../docs/api/voice-stt.md).
`GET /health` remains a credential-free liveness check. `/docs` and `/openapi.json`
serve the canonical OpenAPI 3.1.1 contract in `app/contracts/openapi.yaml`;
contract tests verify route operation IDs and live response schemas.

## Code organization

```text
app/
  main.py                  # ASGI entry point
  api/                     # API version registration, health, OpenAPI loading
    v1/                    # Feature router composition and shared /v1 prefix
  contracts/               # Packaged wire contract
  core/                    # App factory, settings, lifecycle, middleware,
                           # error handlers, identity dependency, rate limits
  db/
    base.py                # Shared ORM metadata and clock
    session.py             # Engine/session factory
    dependencies.py        # Request-scoped database session
    updates.py             # No-op aware timestamped assignments
    models/                # User and saved-place tables
  modules/
    users/                 # Bootstrap, profile, preferences; claim sanitization
    onboarding/            # Explicit onboarding transition rules
    saved_places/          # Home and custom-place CRUD
    places/                # Ola autocomplete orchestration and validation
  integrations/
    firebase.py            # Firebase Admin token verification
    places/                # Ola adapter, HTTP handling, credit parsing,
                           # provider registry
```

Feature modules own their routers, schemas, services and repositories. Onboarding
uses the user and saved-place repositories through its transactional service rather
than adding another persistence layer for the same tables. Routers translate HTTP
requests; services own business rules and transactions; repositories own queries;
`db/models` declares tables and constraints. The places module defines the provider
interface, while integrations implement it. Application assembly wires concrete
adapters into the services. Provider HTTP/parsing code does not belong in routers
or repositories. Migrations import all `db/models` to register Alembic metadata.

## Run

Python 3.12+, uv, Doppler CLI, and PostgreSQL 17+ are required. From the
repository root, select your existing Doppler project and config:

```sh
doppler login
doppler setup
just install
just migrate
just dev
```

Store `DATABASE_URL`, `OLA_MAPS_API_KEY`, and the configuration below in Doppler.
For a locally running API, `DATABASE_URL` must point to the host-accessible database
(for the Compose database: `postgresql+psycopg://ride_saathi:local-development-only@localhost:5432/ride_saathi`).
The `dev`, `start`, and `migrate` recipes fetch secrets with
`doppler run --no-fallback` before starting their process. FastAPI and Alembic read
those injected environment variables; neither loads `.env` files or calls Doppler
per request. Failed Doppler fetches stop startup without using a disk fallback.

Firebase Admin accepts the entire service-account JSON object as the Doppler
secret `FIREBASE_SERVICE_ACCOUNT_JSON`, without writing it to disk. If omitted,
Firebase uses Application Default Credentials/workload identity. It verifies ID
tokens with revocation and disabled-account checks. All `/v1` requests need a
Firebase ID token; first call `POST /v1/user` with `{"preferred_language":"en"}`.

## Docker Compose

After `doppler login` and `doppler setup`, run from the repository root:

```sh
just up
docker compose --env-file /dev/null logs -f backend
just down
```

`just up` runs `doppler run --no-fallback -- docker compose --env-file /dev/null up --build -d --wait`.
This uses Doppler's [container environment injection workflow](https://docs.doppler.com/docs/docker-compose).
The explicit empty env file disables Compose's automatic `.env` loading. Only
variables listed in Compose are passed into the API container; add new settings
there as needed. The Doppler token is not passed to the API or baked into its image.

Compose builds the API, waits for PostgreSQL, applies migrations, and starts one
worker with source reload. It overrides `DATABASE_URL` to use its local `db` service;
the bundled database and fixed credentials are for development. The API is at
`http://localhost:8000` and PostgreSQL at `localhost:5432`. Set `API_PORT` and
`POSTGRES_PORT` in Doppler to change host ports. Storage survives `just down`.

For file-based Firebase credentials instead, set `FIREBASE_CREDENTIALS_FILE` to an
absolute local JSON path in Doppler, omit `FIREBASE_SERVICE_ACCOUNT_JSON`, and run:

```sh
doppler run --no-fallback -- docker compose --env-file /dev/null -f compose.yaml -f compose.firebase.yaml up --build -d --wait
```

The optional overlay mounts that file read-only as a Compose secret.

For production/CI startup, supply a config-scoped, read-only `DOPPLER_TOKEN` through
your deployment platform and use `doppler run --no-fallback -- <startup command>`.
For standalone containers, inject Doppler secrets through your deployment platform;
the Docker image itself does not contain the CLI. Tests remain independent of
Doppler and use fixture credentials. After changing secrets, restart native processes
or rerun `just up` to recreate containers with the new environment.

## Configuration and deployment

| Variable | Default | Meaning |
|---|---|---|
| `FIREBASE_SERVICE_ACCOUNT_JSON` | unset | Firebase service-account JSON; otherwise uses ADC |
| `DATABASE_URL` | unset | PostgreSQL SQLAlchemy/psycopg URL |
| `OLA_MAPS_API_KEY` | unset | Server-side Ola key; enables autocomplete |
| `PLACES_TIMEOUT_SECONDS` | `5` | Total upstream request deadline |
| `GLOBAL_RPM` | `3000` | Global requests/minute before authentication |
| `IP_RPM` | `300` | Peer-IP requests/minute before authentication |
| `USER_RPM` | `120` | Verified-UID requests/minute before database/provider work |

The limiter uses fixed 60-second process-local windows. Deploy **one worker and
one replica**, or enforce shared global/IP/user quotas at your gateway before
scaling. Configure trusted proxy addresses explicitly; never trust client-supplied
forwarding headers. Place lookups are stateless. No provider fallback or mutation replay occurs.

### Request logs

The server writes JSON request events to stdout, visible with
`docker compose --env-file /dev/null logs -f backend`. Every inbound request emits
`http.inbound.started` and `http.inbound.completed` (or `http.inbound.failed` for an
interrupted response). Completion includes method, matched route template,
operation ID, HTTP status, and `duration_ms`. Policy rejections and health checks
are included. A generated `request_id` matches the response's `X-Request-ID`.

Outbound Ola HTTPX calls and Firebase Admin's Requests HTTP calls emit
`http.outbound.started`, followed by `http.outbound.completed` or
`http.outbound.failed`. They include host, method, duration, status when available,
and an `outbound_id`. The inbound request ID propagates through async tasks and
Firebase's worker thread. Calls outside a request have a null request ID.
Timeout/connection failures record the exception type, never its message.

The shared HTTPX transport logs buffered response transfers. A one-time Requests
HTTPAdapter instrumentation covers SDK-owned sessions, certificate fetching, and
credential refresh without changing Firebase internals. Adapter-level retries
are aggregated into one call; redirects are separate calls and cache hits are
not network calls. Streaming Requests calls measure through response headers.
New HTTPX clients must use `LoggingTransport` to participate.

Logs omit headers, bodies, query strings, raw inbound paths, outbound URL paths,
IP addresses, tokens, provider keys, coordinates, and user identities. Keep
Uvicorn's `--no-access-log`; the structured middleware replaces its access logs.
HTTPX/HTTP transport library logs are suppressed because they can expose full
URLs. The logger is configured once per process and emits request events at INFO
and failures/server errors at ERROR. Secret changes do not require logging config.

Ola is the only supported places provider. Android must supply the user's current device coordinates for every autocomplete
request. The API requires both coordinates, defaults `radius_m` to `50000`, and sends
Ola `location`, `radius`, and `strictbounds=true`, as specified in [Ola's
schema](https://maps.olakrutrim.com/openapi/ola-maps-apis-oas.yaml). If it cannot
get a fresh location, Android must stop the search and ask the user to enable
location access and retry.
No India-only configuration is required.
Provider credentials, quota, branding, retention and map-display permissions must
be configured for the deployment. Live paid provider calls are not part of tests.

## Persistence

The schema contains users, saved places, voice sessions and durable voice jobs.
Migration 0001 originally created provider-session storage; migration 0002 drops
that unused table; migration 0003 adds the voice session/job tables, and 0004 adds turns.
There is no legacy backend database in this reset; existing Android-only UUIDs are
not imported or rewritten. New records receive backend UUIDs. Deploy Android and
API together; obsolete installation-sync and onboarding-complete APIs do not exist.

Services own transactions. User locks serialize onboarding and Home writes;
CUSTOM updates lock only the authenticated owner's matching row. Database unique
indexes protect bootstrap and Home creation. Completion is terminal and timestamped
once. No-op writes preserve resource timestamps. All responses serialize UTC `Z`.

## Verify

```sh
export TEST_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@localhost/ride_test'
uv run --locked --extra voice ruff check app tests migrations scripts
uv run --locked --extra voice pytest -q
```

Use a disposable UTF-8 PostgreSQL database. Tests create isolated schemas, run the
actual migration and drop their schemas afterward. Without `TEST_DATABASE_URL`,
database integration tests are explicitly skipped. CI supplies PostgreSQL and runs
them, including concurrent bootstrap/Home creation, two-user ownership, state
transitions, validation, normalized provider fixtures, failure mapping and OpenAPI
validation. Authentication/provider fixtures make no external calls.

## Rebuild boundary

Daily transport, Pipecat session lifecycle, and optional streaming STT/recordings are implemented.
Map tiles remain unimplemented. Optional [streaming TTS](../docs/api/voice-tts.md) adds assistant speech and recordings. The optional [LLM agent](../docs/api/voice-agent.md) now handles destination interpretation and Uber handoff. The [Android app](../docs/api/voice-android.md) now uses native Daily WebRTC for the full voice conversation and authenticated APIs for state/actions.
Android's legacy `data/sync` files remain for existing local snapshot compatibility,
but `AppSession` no longer starts that uploader. Account data writes require the
API; local storage is a cache, with device permissions and tutorial state kept local.

## Browser voice test

Run `just voice-test` from the repository root for a desktop microphone test.
Phone access uses `just voice-test --https --lan-ip <computer-IP>` and a trusted local CA.
See [browser test setup](../docs/api/voice-browser-test.md) for pairing, credentials, and phone instructions.

The [ride-agent guide](../docs/api/voice-agent.md) covers Azure OpenAI, conversation state, Uber handoff, and pgvector memory.
