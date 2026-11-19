# Security Net — Chrome Extension

AI-powered lease analysis tool. Built as an interactive prototype for a UW HCI course.

## Setup in 5 Minutes

### 1. Clone the repo
```bash
git clone https://gitlab.com/YOUR_USERNAME/security-net.git
cd security-net
```

### 2. Load in Chrome
1. Open Chrome → go to `chrome://extensions/`
2. Toggle **Developer mode** ON (top right)
3. Click **Load unpacked**
4. Select the `security-net` folder
5. Extension icon appears in toolbar ✓

### 3. Add your API key
1. Click the Security Net shield icon in the toolbar
2. Paste your Anthropic API key (`sk-ant-...`) in the field
3. Click **Save API Key**

Get a key at: https://console.anthropic.com/

### 4. Test it
1. Open the demo lease: drag `tests/sample-lease.pdf` into Chrome
   - OR open any lease PDF in Chrome
2. Click the Security Net icon
3. Click **Analyze This Lease**
4. The sidebar opens and analysis begins automatically

---

## What's Implemented

### Task 1 — Lease Summarization & Risk Flagging
- Extracts key terms from any lease PDF
- Flags each term as Standard / Review / Flagged using Seattle regulations
- User can click any term to expand a full explanation
- Follow-up questions answered in context of the specific clause
- User can correct AI misreads inline

### Task 2 — Priority Re-Focus  
- After Task 1 loads, user selects priority tags (pet policy, early exit, etc.)
- Can also type a free-text description of their situation
- AI re-ranks analysis around stated priorities with a "relevant to you" explanation
- Only relevant terms shown, ordered by severity

---

## Project Structure

```
security-net/
├── manifest.json
├── background/
│   └── service-worker.js      ← Handles Claude API calls
├── content/
│   └── content-script.js      ← Detects PDFs, injects sidebar
├── popup/
│   ├── popup.html             ← Extension toolbar popup
│   └── popup.js
├── sidebar/
│   ├── sidebar.html           ← Main UI (Task 1 + Task 2)
│   └── sidebar.js             ← All analysis logic
├── knowledge-base/
│   └── seattle.json           ← Seattle/WA tenant regulations
└── tests/
    └── sample-lease.pdf       ← Test document
```

---

## After Making Code Changes

Chrome doesn't auto-reload extensions. After any edit:
1. Go to `chrome://extensions/`
2. Click the **↺ refresh** icon on Security Net
3. Close and reopen any PDF tab

---

## Known Limitations (Prototype)

- PDF text extraction uses a demo lease when Chrome's PDF viewer blocks direct text access. For full PDF parsing, the FastAPI backend (planned) will handle this via PDF.js.
- API key stored in Chrome local storage — not for production use.
- Regulations database covers Seattle only. WA state + other cities planned.

---

## Team
Darrick Nguyen, Iliya Babin, Jean Choe, Ali Aldhahi
