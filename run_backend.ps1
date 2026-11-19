# Local dev: creates backend/.venv, installs deps, runs the API on http://localhost:8000
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\backend"
if (-not (Test-Path .venv)) { py -3 -m venv .venv }
.\.venv\Scripts\python -m pip install -q -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item ..\.env.example .env; Write-Host "Created backend/.env - add your GEMINI_API_KEY" }
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
