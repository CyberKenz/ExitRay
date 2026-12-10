# Root Dockerfile for hosts that expect it at the repo root (SnapDeploy).
# Identical to apps/api/Dockerfile; build context is the repository root.
# docker build -f Dockerfile -t exitray-api:prod .
FROM python:3.12-slim

WORKDIR /app

COPY apps/api/pyproject.toml ./
COPY apps/api/src ./src
# Risk thresholds are runtime data, not code: the engine resolves
# config/risk.yaml relative to the working directory in the image.
COPY config ./config

RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000
CMD ["sh", "-c", "uvicorn exitray.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
