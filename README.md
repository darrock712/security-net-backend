# Security Net

[![ci](https://github.com/darrock712/security-net-backend/actions/workflows/ci.yml/badge.svg)](https://github.com/darrock712/security-net-backend/actions/workflows/ci.yml)

**An AI lease reviewer that lives in your browser.** Open a lease PDF in Chrome, click Security Net, and get every key term in plain language, flagged against Seattle tenant law, then re-ranked around what matters to you.

![Demo GIF placeholder: record opening a lease PDF, clicking Analyze, expanding a flagged term](docs/demo.gif)

> Started as an interactive prototype for a University of Washington HCI course.

---

## The problem

Renters sign leases they don't fully understand. Clauses about deposits, early termination, pet fees and entry notice are written in legal language, and most people don't know which ones break local law. Lawyers are expensive; reading the city code is slow. Security Net gives a renter a second pair of eyes at the moment they are reading the lease.

## What it does

**Task 1: summarize and flag.** Pulls out key terms (deposit, rent increases, fees, entry notice, early exit, etc.) and rates each one *Standard / Review / Flagged* against a Seattle/WA regulations knowledge base, with the citation and a note on typical Seattle market rates. Users can expand a term, ask follow-up questions about that clause, and correct the AI inline if it misread something.

**Task 2: priority re-focus.** The user picks priorities (pets, early exit, ...) or describes their situation in free text; the analysis is re-ranked to show only the relevant terms, ordered by severity, with a "why this matters to you" note.

## Architecture

```
 Chrome (Manifest V3 extension)                         Server (FastAPI)
 ┌───────────────────────────────────────┐              ┌──────────────────────────┐
 │ popup/        settings + "Analyze"    │              │ GET  /health             │
 │ content/      detects PDF, injects    │              │ POST /api/analyze        │
 │               sidebar iframe          │   prompt     │   - validates input      │
 │ sidebar/      UI, prompt building,    │ ───────────► │   - holds GEMINI_API_KEY │──► Google Gemini
 │               JSON parsing, Task 1+2  │ ◄─────────── │   - CORS: extension only │    (gemini-2.0-flash)
 │ background/   service worker, calls   │    text      └──────────────────────────┘
 │               backend (or Gemini)     │
 │ knowledge-base/seattle.json           │
 │               (regulations context)   │
 └───────────────────────────────────────┘
```

- The sidebar builds a structured prompt (lease text + Seattle regulations) and asks the model for strict JSON, which it renders as term cards.
- The **backend** is a thin proxy so the Gemini key never ships in the extension or sits in browser storage. It checks prompt size, returns clean errors, and only accepts CORS requests from `chrome-extension://` origins (plus any listed in `ALLOWED_ORIGINS`).
- For quick local demos the extension can still call Gemini directly with a user-entered key.

## Tech

JavaScript (Chrome Extension Manifest V3: service worker, content script, sidebar iframe) · Python 3.12 · FastAPI · httpx · Pydantic · pytest · Google Gemini API · Docker · Render

## Run it locally

**1. Backend**

```powershell
# Windows
.\run_backend.ps1
```
```bash
# macOS / Linux / Git Bash
./run_backend.sh
```

The script creates `backend/.venv`, installs pinned dependencies, copies `.env.example` to `backend/.env` on first run, and starts the API at `http://localhost:8000`. Put your Gemini key (from Google AI Studio) in `backend/.env`. Check it's up:

```bash
curl http://localhost:8000/health
# {"status":"ok","model":"gemini-2.0-flash","gemini_configured":true}
```

Run the tests: `cd backend && .venv/Scripts/python -m pytest` (Windows) or `.venv/bin/python -m pytest`.

**2. Extension**

1. Go to `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, pick this folder.
2. Click the Security Net icon, enter `http://localhost:8000` as the **Backend URL**, click **Save Settings**.
3. Open any lease PDF in Chrome and click **Analyze This Lease**. (If Chrome's PDF viewer blocks text access, the sidebar falls back to a built-in demo lease.)

After editing extension code, click refresh on `chrome://extensions` and reopen the PDF tab.

## Deploy (free tier)

The repo includes `render.yaml` (Render Blueprint) and `backend/Dockerfile` (works on Fly.io, Railway, Cloud Run, etc.).

**Render**
1. Push the repo to GitHub.
2. Render dashboard → **New → Blueprint** → select the repo. It reads `render.yaml` (root `backend/`, free plan, health check `/health`).
3. In the service's **Environment** tab, set `GEMINI_API_KEY`.
4. Put the service URL (e.g. `https://security-net-api.onrender.com`) in the extension's Backend URL field.

**Docker (any host)**
```bash
cd backend
docker build -t security-net-api .
docker run -p 8000:8000 -e GEMINI_API_KEY=... security-net-api
```

Free Render instances sleep when idle, so the first request after a pause can take ~30s.

## Project structure

```
security-net/
├── manifest.json
├── background/service-worker.js   calls the backend (or Gemini directly)
├── content/content-script.js      detects PDFs, injects the sidebar
├── popup/                         settings + Analyze button
├── sidebar/                       main UI and analysis logic (Task 1 + 2)
├── knowledge-base/seattle.json    Seattle / WA tenant regulations
├── backend/
│   ├── app/main.py                FastAPI app: /health, /api/analyze
│   ├── tests/                     pytest suite (Gemini is mocked)
│   ├── requirements.txt           pinned runtime deps
│   └── Dockerfile
├── render.yaml
├── run_backend.ps1 / run_backend.sh
└── .env.example
```

## What I built

The Chrome extension prototype (Task 1 and Task 2 flows, Seattle knowledge base) was built by the team below. Darrick Nguyen then turned the prototype into a deployable project:
- Moved the AI call behind a FastAPI backend so the API key stays server-side, with input limits, clear error handling and an extension-only CORS policy.
- Added a health endpoint, pinned dependencies, a pytest suite, Docker and Render configs, and one-command local run scripts.
- Added GitHub Actions CI: pytest, then a Docker image build and a `/health` smoke test against the running container.
- Hardened the extension's API calls: key sent in a header instead of the URL, safe handling of empty or blocked model responses, backend-or-key settings in the popup.

## Limitations and next steps

- PDF text extraction is limited by Chrome's built-in viewer; server-side PDF parsing (pypdf or PDF.js) is the next step.
- Regulations cover Seattle only; WA state and other cities are planned.
- Output is guidance, not legal advice.
- No auth or rate limiting on the backend yet; add both before sharing the URL widely.

## Team

Darrick Nguyen, Iliya Babin, Jean Choe, Ali Aldhahi. The original team repository is [darrock712/Security-Net](https://github.com/darrock712/Security-Net).
