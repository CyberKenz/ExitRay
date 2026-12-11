# ExitRay backend image for SnapDeploy (arm64) and local Docker (amd64).
# Multi-stage: dependencies + project are installed into /app/.venv in the
# builder, then the whole /app is copied into the slim runtime stage.
#
# Why this layout:
# - `uv sync` MUST see src/ so the `exitray` project wheel contains real code;
#   copying src afterwards leaves the venv without the package at runtime.
# - The runtime CMD must use the venv (not system python): all deps live there.
# - No libpq5: asyncpg ships self-contained wheels and never links libpq.

# ---------- Build stage ----------
FROM python:3.12-slim-bookworm AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv

# Dependency files + source in one layer so the project wheel is complete.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
COPY apps/api/src/ ./src/
COPY config/ ./config/
RUN uv sync --frozen --no-dev

# ---------- Runtime stage ----------
FROM python:3.12-slim-bookworm

# Build SHA for /v1/version release verification (not a secret):
#   docker build --build-arg GIT_SHA=$(git rev-parse HEAD) .
ARG GIT_SHA=unknown

# PORT is overridable; SnapDeploy health checks expect 3000.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    PORT=3000 \
    GIT_SHA=$GIT_SHA \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src

RUN useradd -m -u 1000 appuser

WORKDIR /app

# Same absolute path as the builder: uv venv shebangs point at /app/.venv.
COPY --from=builder --chown=appuser:appuser /app /app

# SnapDeploy looks for a standard entry file; the shim re-exports the ASGI app.
COPY --chown=appuser:appuser main.py ./main.py

USER appuser

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '3000') + '/health', timeout=5)" || exit 1

CMD ["sh", "-c", "exec uvicorn exitray.api.main:app --host 0.0.0.0 --port ${PORT:-3000} --workers 1 --timeout-keep-alive 30 --proxy-headers --forwarded-allow-ips=*"]
