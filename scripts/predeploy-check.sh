#!/usr/bin/env bash
# Pre-deploy gate: build the image, run it with production env, and require
# /health to answer 200 within 20 seconds. Exit 1 (with container logs) when
# the image cannot boot — this is exactly the SnapDeploy failure mode.
set -euo pipefail

cd "$(dirname "$0")/.."

PORT="${PREDEPLOY_PORT:-38080}"
IMAGE="${PREDEPLOY_IMAGE:-exitray-api:predeploy}"
CONTAINER="exitray-predeploy"

cleanup() {
  docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "==> Building $IMAGE"
docker build -t "$IMAGE" .

cleanup
echo "==> Starting container on 127.0.0.1:$PORT"
# Deliberately minimal env: no DATABASE_URL and no HELIUS_API_KEY. The API
# must still boot and serve /health (degraded, not crash-looping).
docker run -d --name "$CONTAINER" \
  -e APP_ENV=production \
  -e DATABASE_URL="${DATABASE_URL:-}" \
  -e DEVICE_SECRET="${DEVICE_SECRET:-predeploy-device-secret}" \
  -e CORS_ORIGINS="https://exitray.vercel.app" \
  -p "127.0.0.1:${PORT}:3000" \
  "$IMAGE" >/dev/null

echo "==> Polling http://127.0.0.1:$PORT/health (max 20s)"
for i in $(seq 1 40); do
  if curl -fsS --max-time 2 "http://127.0.0.1:${PORT}/health" >/tmp/exitray-health.json 2>/dev/null; then
    echo "OK: /health 200 after $((i * 500))ms"
    head -c 500 /tmp/exitray-health.json
    echo
    exit 0
  fi
  sleep 0.5
done

echo "FAIL: /health did not return 200 within 20s" >&2
echo "--- container logs ---" >&2
docker logs "$CONTAINER" >&2 || true
exit 1
