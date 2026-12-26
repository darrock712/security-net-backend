// Background Service Worker

// Runs on install
chrome.runtime.onInstalled.addListener(() => {
  console.log('Security Net installed');
});

const settings = () => chrome.storage.local.get(['apiKey', 'backendUrl']);

// What the sidebar can ask for. Each handler returns the data to send back.
const handlers = {
  async callGemini({ prompt }) {
    const { apiKey, backendUrl } = await settings();
    if (!backendUrl) return callGeminiAPI(prompt, apiKey);
    return (await callBackend(backendUrl, '/api/analyze', { prompt })).text;
  },

  // Is there an AI to ask, or should the sidebar use the built-in rules?
  async capabilities() {
    const { apiKey, backendUrl } = await settings();
    if (!backendUrl) return { ai: Boolean(apiKey) };
    return { ai: Boolean((await callBackend(backendUrl, '/health')).gemini_configured) };
  },

  async checkRules({ text }) {
    return callBackend(await requireBackend(), '/api/check', { text });
  },

  // The content script reads the PDF from its own page; the backend turns it into text.
  async extractPDF(_request, sender) {
    const backendUrl = await requireBackend();
    const pdf = await chrome.tabs.sendMessage(sender.tab.id, { action: 'readPDF' }, { frameId: 0 });
    if (!pdf?.base64) throw new Error(pdf?.error || 'Could not read this PDF');
    const bytes = Uint8Array.from(atob(pdf.base64), c => c.charCodeAt(0));
    return callBackend(backendUrl, '/api/extract', bytes);
  }
};

chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  const handler = handlers[request.action];
  if (!handler) return;
  handler(request, sender)
    .then(data => sendResponse({ success: true, data }))
    .catch(err => sendResponse({ success: false, error: err.message }));
  return true; // keeps channel open
});

async function requireBackend() {
  const { backendUrl } = await settings();
  if (!backendUrl) throw new Error('Set the backend URL in the Security Net popup to read PDFs.');
  return backendUrl;
}

// GET when there is no body; bytes are sent as a PDF and anything else as JSON.
async function callBackend(backendUrl, path, body) {
  const isPDF = body instanceof Uint8Array;
  let response;
  try {
    response = await fetch(backendUrl.replace(/\/+$/, '') + path, body === undefined ? {} : {
      method: 'POST',
      headers: { 'Content-Type': isPDF ? 'application/pdf' : 'application/json' },
      body: isPDF ? body : JSON.stringify(body)
    });
  } catch {
    throw new Error(`Can't reach the backend at ${backendUrl}. Is it running?`);
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : `Backend error (${response.status})`);
  }
  return data;
}

// Fallback for local demos: call Gemini directly with the user's own key.
async function callGeminiAPI(prompt, apiKey) {
  if (!apiKey) throw new Error('No API key or backend URL set');
  const response = await fetch(
    'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': apiKey },
      body: JSON.stringify({
        contents: [{ parts: [{ text: prompt }] }]
      })
    }
  );

  // Throw readable error if something goes wrong
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.error?.message || 'Gemini API error');
  }

  const data = await response.json();
  const text = data.candidates?.[0]?.content?.parts?.[0]?.text;
  if (!text) throw new Error('Gemini returned no text');
  return text;
}
