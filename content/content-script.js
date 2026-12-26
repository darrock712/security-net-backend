// content/content-script.js

function isPDFPage() {
  return (
    document.contentType === 'application/pdf' ||
    window.location.href.toLowerCase().endsWith('.pdf') ||
    !!document.querySelector('embed[type="application/pdf"]')
  );
}

function injectSidebar() {
  if (document.getElementById('sn-sidebar-frame')) return;

  const frame = document.createElement('iframe');
  frame.id = 'sn-sidebar-frame';
  frame.src = chrome.runtime.getURL('sidebar/sidebar.html');
  frame.style.cssText = `
    position: fixed;
    top: 0; right: 0;
    width: 420px; height: 100vh;
    border: none;
    border-left: 1px solid #ddd;
    z-index: 2147483647;
    background: white;
    box-shadow: -4px 0 20px rgba(0,0,0,0.12);
  `;
  document.body.style.marginRight = '420px';
  document.body.appendChild(frame);

  // Listen for close message from sidebar
  window.addEventListener('message', (e) => {
    if (e.data?.action === 'snClose') {
      frame.remove();
      document.body.style.marginRight = '';
    }
  });
}

// The page is the PDF, so fetching its own address gives the file, with the user's cookies if it needs them.
async function readPDF() {
  const response = await fetch(window.location.href, { signal: AbortSignal.timeout(20000) });
  if (!response.ok) throw new Error(`Could not download the PDF (${response.status})`);
  const blob = await response.blob();
  if (blob.size > 10 * 1024 * 1024) throw new Error('PDF is larger than 10 MB');
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(',') + 1));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob); // extension messages carry text, not bytes
  });
}

// Listen for popup trigger
chrome.runtime.onMessage.addListener((req, sender, sendResponse) => {
  if (req.action === 'openSidebar') {
    injectSidebar();
    sendResponse({ ok: true });
  }
  if (req.action === 'isPDF') {
    sendResponse({ isPDF: isPDFPage() });
  }
  if (req.action === 'readPDF') {
    readPDF()
      .then(base64 => sendResponse({ base64 }))
      .catch(() => sendResponse({ error: "Can't read this PDF here. If it's a file on your computer, open it from a web address instead." }));
  }
  return true;
});
