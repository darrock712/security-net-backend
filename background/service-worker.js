// Background Service Worker

// Runs on install
chrome.runtime.onInstalled.addListener(() => {
  console.log('Security Net installed');
});

// Listens for sidebar messages
chrome.runtime.onMessage.addListener((request, sender, sendResponse) => {
  if (request.action === 'callGemini') {
    chrome.storage.local.get(['apiKey', 'backendUrl'], ({ apiKey, backendUrl }) => {
      const call = backendUrl
        ? callBackend(request.prompt, backendUrl)
        : callGeminiAPI(request.prompt, apiKey);
      call
        .then(result => sendResponse({ success: true, data: result }))
        .catch(err => sendResponse({ success: false, error: err.message }));
    });
    return true; // keeps channel open
  }
});

// Preferred: send the prompt to the Security Net backend, which holds the key.
async function callBackend(prompt, backendUrl) {
  const response = await fetch(`${backendUrl.replace(/\/+$/, '')}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ prompt })
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Backend error (${response.status})`);
  return data.text;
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
