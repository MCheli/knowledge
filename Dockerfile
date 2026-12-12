# syntax=docker/dockerfile:1.7

# ---- Stage 1: Build the Vue frontend ----
FROM node:24.24.0-alpine@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4 AS frontend-build
WORKDIR /app/frontend
# pnpm at the version package.json's packageManager names; it stays in this build stage.
RUN corepack enable && corepack prepare pnpm@10.34.9 --activate
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---- Stage 2: Python deps (build toolchain lives here only) ----
FROM python:3.11.18-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS python-deps

# uv installs into /opt/venv with this image's own Python (no download), bytecode compiled.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON=/usr/local/bin/python3.11 \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

# uv.lock pins every library, so a rebuild never pulls new versions; --no-dev keeps the test and
# lint tools out of the image. uv itself is only bind-mounted for this step, never copied in.
WORKDIR /src
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=backend/pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=backend/uv.lock,target=uv.lock \
    --mount=type=bind,source=backend/.python-version,target=.python-version \
    uv sync --frozen --no-dev --no-install-project

# ---- Stage 3: Backend runtime (no compiler, no curl) ----
# Same tag and digest as python-deps; bump them together.
FROM python:3.11.18-slim@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34 AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH \
    KNOWLEDGE_VAULT_PATH=/vault \
    KNOWLEDGE_DATA_DIR=/data

# `upgrade` takes Debian security fixes newer than the base tag (libc6 and friends). The app runs
# from the uv-built /opt/venv, so the system pip, setuptools and wheel are removed rather than
# upgraded: nothing uses them at runtime, and pip vendors setuptools 70.3.0, which scanners flag
# and no pip release has replaced yet.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip setuptools wheel

COPY --from=python-deps /opt/venv /opt/venv

# Non-root user (uid 1000). /vault is mounted read-only; /data holds the SQLite files.
RUN useradd --uid 1000 --create-home --shell /bin/bash app \
    && mkdir -p /data /vault && chown app:app /data

WORKDIR /app

COPY backend/ ./backend/

# Built frontend -> /app/static (where main.py expects it)
COPY --from=frontend-build /app/frontend/dist ./static/

COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh && chown -R app:app /app

USER app
WORKDIR /app/backend

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=30s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).read()"]

ENTRYPOINT ["/entrypoint.sh"]
# One worker: the indexer rebuilds the SQLite index on start and watches the vault in-process.
# --proxy-headers trusts X-Forwarded-For/-Proto only from FORWARDED_ALLOW_IPS (uvicorn reads it
# from the environment): the edge nginx's address, e.g. the k3s pod network 10.42.0.0/16. The
# MCP connector's rate limits key on the client IP that yields.
ENV FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
