# syntax=docker/dockerfile:1
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
ARG INSTALL_VOICE=false
# Azure Speech native runtime and the Opus encoder belong only in worker images.
RUN if [ "$INSTALL_VOICE" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends ffmpeg libasound2 libssl3 ca-certificates \
      && rm -rf /var/lib/apt/lists/*; fi
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$INSTALL_VOICE" = "true" ]; then uv sync --locked --no-dev --extra voice; else uv sync --locked --no-dev; fi

COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
