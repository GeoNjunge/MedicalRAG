#!/usr/bin/env bash
# Start the API.
# Worker (separate shell):
#   (cd "$ROOT/apps/api" && "$ROOT/venv/bin/python3" -m app.worker.worker)
# ML unit tests:
#   "$ROOT/venv/bin/python3" -m pytest "$ROOT/ml_core/tests/"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${ROOT}/ml_core/src:${ROOT}/apps/api"
cd "${ROOT}/apps/api"
exec "${ROOT}/venv/bin/python3" -m uvicorn app.main:app --reload
