# List available backend commands.
default:
    @just --list

help:
    @just --list

install:
    cd backend && uv sync --locked

dev:
    doppler run --no-fallback -- sh -c 'cd backend && uv run --locked uvicorn app.main:app --no-access-log --reload --host 127.0.0.1 --port 8000'

start:
    doppler run --no-fallback -- sh -c 'cd backend && uv run --locked --no-dev uvicorn app.main:app --no-access-log --host 0.0.0.0 --port 8000'

test:
    cd backend && uv run --locked pytest -q

lint:
    cd backend && uv run --locked ruff check app tests

create-token:
    doppler run -- python backend/scripts/get_firebase_test_token.py

up:
    doppler run --no-fallback -- docker compose --env-file /dev/null up --build -d --wait

down:
    docker compose --env-file /dev/null down

migrate:
    doppler run --no-fallback -- sh -c 'cd backend && uv run --locked alembic upgrade head'
