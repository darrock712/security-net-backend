# Security Net

[![ci](https://github.com/darrock712/security-net-backend/actions/workflows/ci.yml/badge.svg)](https://github.com/darrock712/security-net-backend/actions/workflows/ci.yml)

**A lease reviewer that lives in your browser.** Open a lease PDF in Chrome, click Security Net, and get every key term in plain language, flagged against Seattle tenant law. It works with no AI key, using built-in rules. Add a Gemini key for fuller explanations, follow-up questions and a view ranked around what matters to you.

> Started as an interactive prototype for a University of Washington HCI course.

---

## The problem

Renters sign leases they don't fully understand. Clauses about deposits, early termination, pet fees and entry notice are written in legal language, and most people don't know which ones break local law. Lawyers are expensive; reading the city code is slow. Security Net gives a renter a second pair of eyes at the moment they are reading the lease.

## What it does

**Task 1: summarize and flag.** Pulls out key terms (deposit, rent increases, fees, entry notice, early exit, etc.) and rates each one *Standard / Review / Flagged* against a Seattle/WA regulations knowledge base, with the citation and a note on typical Seattle market rates. Users can expand a term, ask follow-up questions about that clause, and correct the AI inline if it misread something.

**Task 2: priority re-focus.** The user picks priorities (pets, early exit, ...) or describes their situation in free text; the analysis is re-ranked to show only the relevant terms, ordered by severity, with a "why this matters to you" note.

## Architecture

```
 Chrome (Manifest V3 extension)                     Server (FastAPI)
 ┌────────────────────────────────────┐             ┌───────────────────────────────────────┐
 │ content/     reads the PDF in the  │  PDF bytes  │ POST /api/extract  PDF → text (pypdf) │
 │              tab, adds the sidebar │ ──────────► │ POST /api/check    text → flagged     │
 │ background/  service worker: every │             │                    terms, no AI       │
 │              call to the server    │   prompt    │ POST /api/analyze  prompt → Gemini    │──► Gemini
 │ sidebar/     UI, prompts, results  │ ◄────────── │ GET  /health       is an AI key set?  │
 │ popup/       settings + "Analyze"  │    JSON     │                                       │
 │ knowledge-base/seattle.json        │             │ rate limit · size limits · CORS       │
 └────────────────────────────────────┘             └───────────────────────────────────────┘
```

- **Real PDFs.** The content script fetches the PDF from the tab it is in, and the server extracts the text in memory without saving it. Scans, password-protected files and files over 10 MB or 80 pages each get a clear message.
- **Rules without AI.** [`rules.py`](backend/app/rules.py) finds the common clauses and compares their numbers with the legal limits: deposit, late fee, entry notice, rent-increase notice, pet deposit, and terms a Washington lease can't contain. Every flag quotes the clause it came from.
- **One source for the law.** The AI prompt reads [`seattle.json`](knowledge-base/seattle.json), where every law has a source link. A test fails if the rules and that file ever disagree.
- **Safe with untrusted text.** Lease text and model output are escaped before they reach the page, and the key stays on the server. The API has a per-client rate limit and accepts browser calls only from extension origins.

## Tech

JavaScript (Chrome Extension Manifest V3: service worker, content script, sidebar iframe) · Python 3.12 · FastAPI · httpx · Pydantic · pypdf · pytest · Playwright · Google Gemini API · Docker · Render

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

The script creates `backend/.venv`, installs pinned dependencies, copies `.env.example` to `backend/.env` on first run, and starts the API at `http://localhost:8000`. A Gemini key is optional: without one, the built-in rules are used. To add it, put a key from Google AI Studio in `backend/.env`. Check it's up:

```bash
curl http://localhost:8000/health
# {"status":"ok","model":"gemini-2.0-flash","gemini_configured":false}
```

Run the backend tests: `cd backend && .venv/Scripts/python -m pytest` (Windows) or `.venv/bin/python -m pytest`.

**2. Extension**

1. Go to `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, pick this folder.
2. Click the Security Net icon, enter `http://localhost:8000` as the **Backend URL**, click **Save Settings**.
3. Open any lease PDF in Chrome and click **Analyze This Lease**. The PDF must be on a web address; for a file on your computer, run `python -m http.server` in its folder and open it from `http://localhost`. If a PDF can't be read, the sidebar says why and offers a sample lease, clearly labeled as one.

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
│   ├── app/main.py                FastAPI app and endpoints
│   ├── app/rules.py               lease checker that needs no AI
│   ├── app/extract.py             PDF to text
│   ├── app/ratelimit.py           sliding-window rate limiter
│   ├── tests/                     pytest suite (Gemini is mocked)
│   ├── requirements.txt           pinned runtime deps
│   └── Dockerfile
├── e2e/                           loads the extension in Chromium and analyzes a real PDF
├── render.yaml
├── run_backend.ps1 / run_backend.sh
└── .env.example
```

## What I built

The Chrome extension prototype (Task 1 and Task 2 flows, Seattle knowledge base) was built by the team below. Darrick Nguyen then turned the prototype into a deployable project:
- Moved the AI call behind a FastAPI backend so the API key stays server-side, with input limits, clear error handling and an extension-only CORS policy.
- Added a health endpoint, pinned dependencies, a pytest suite, Docker and Render configs, and one-command local run scripts.
- Found that the prototype never read the user's PDF: it always analyzed the built-in demo lease. Added PDF extraction and a browser test that proves the results come from the open file.
- Checked the legal rules against the statutes and corrected them. Several were out of date (deposit return is 30 days, not 21; Seattle's rent-increase notice is 180 days, not 60; late fees are capped at $10 a month).
- Built the no-AI rules checker, the rate limiter, and escaping for lease and model text.
- Added GitHub Actions CI: 47 backend tests, 2 browser tests that run the extension in Chromium, then a Docker build and smoke test.
- Hardened the extension's API calls: key sent in a header instead of the URL, safe handling of empty or blocked model responses, backend-or-key settings in the popup.

## Limitations and next steps

- The rules checker matches common wording, so it can miss unusual clauses. "Not found" means "not recognized".
- Scanned PDFs need OCR, which isn't supported yet.
- The rules cover Seattle and Washington only, and were last checked on December 26, 2026.
- The rate limiter is in memory, so each server process counts separately. There are no user accounts.
- Output is general information, not legal advice.

## Team

Darrick Nguyen, Iliya Babin, Jean Choe, Ali Aldhahi. The original team repository is [darrock712/Security-Net](https://github.com/darrock712/Security-Net).
