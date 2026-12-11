#!/usr/bin/env bash
# E2E scan check against a real running backend (no mocks).
# Backend must be up, e.g.:
#   USE_PUBLIC_RPC=true HELIUS_API_KEY= uvicorn exitray.api.main:app \
#     --app-dir apps/api/src --port 8001
# Usage: API_BASE=http://127.0.0.1:8001 bash scripts/e2e_scan_check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
exec python scripts/e2e_scan_check.py
