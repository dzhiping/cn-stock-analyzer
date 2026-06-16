#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [ ! -d "backend/.venv" ]; then
  python3 -m venv backend/.venv
fi

source backend/.venv/bin/activate
pip install -q -r backend/requirements.txt

if [ ! -d "frontend/node_modules" ]; then
  (cd frontend && npm install)
fi

(cd frontend && npm run build)

echo "Starting server at http://127.0.0.1:8000"
exec uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
