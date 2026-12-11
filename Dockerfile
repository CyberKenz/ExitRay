# ExitRay Backend Dockerfile for SnapDeploy
# Multi-stage build for smaller image

# Build stage
FROM python:3.12-slim-bookworm AS builder

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Copy dependency files
COPY apps/api/pyproject.toml apps/api/uv.lock* ./

# Install dependencies with uv (faster than pip)
RUN pip install uv
RUN uv sync --frozen --no-dev

# Copy source code
COPY apps/api/src/ ./src/
COPY config/ ./config/

# Runtime stage
FROM python:3.12-slim-bookworm

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Copy from builder
COPY --from=builder /app /app

# Set environment
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV APP_ENV=production

# Switch to non-root user
USER appuser

# Install uvicorn (needed for runtime)
RUN pip install uvicorn

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:3000/health')" || exit 1

# Start command (port 3000 for SnapDeploy)
CMD ["python", "-m", "uvicorn", "exitray.api.main:app", "--host", "0.0.0.0", "--port", "3000"]