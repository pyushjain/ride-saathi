# Backend foundation

The previous backend has been removed for a fresh implementation. The remaining
foundation is Python 3.12, FastAPI, uv, Ruff, pytest, and a Docker development setup.

## Run

From the repository root:

```sh
just install
just dev
```

Or directly:

```sh
cd backend
uv sync --locked
uv run --locked uvicorn app.main:app --reload
```

`GET /health` returns `{"status":"ok"}`. Interactive API docs are at `/docs`.
No credentials, environment file, database, migrations, or external services are required.

## Check

```sh
just lint
just test
```

## Docker

```sh
just up
just down
```

The development server binds to `127.0.0.1:8000`. Compose has no persistent data volumes.

## Rebuild boundary

Only the health endpoint is implemented. Maps, speech, destination interpretation,
profile sync, persistence, telemetry, and production deployment configuration have
been removed along with their old tests and dependencies. Choose new contracts and
storage when implementing the replacement backend.

The Android client still contains its existing API calls. Those features cannot
use this foundation until replacement endpoints and client changes are implemented.
Android device data and remote services are outside this repository reset.
