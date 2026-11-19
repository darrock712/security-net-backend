#!/usr/bin/env sh
# Local dev: creates backend/.venv, installs deps, runs the API on http://localhost:8000
set -e
cd "$(dirname "$0")/backend"
[ -d .venv ] || python3 -m venv .venv
PY=.venv/bin/python; [ -x "$PY" ] || PY=.venv/Scripts/python
$PY -m pip install -q -r requirements-dev.txt
[ -f .env ] || { cp ../.env.example .env; echo "Created backend/.env - add your GEMINI_API_KEY"; }
$PY -m uvicorn app.main:app --reload --port 8000
