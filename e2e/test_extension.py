"""Loads the real extension in Chromium and analyzes a real PDF through a real backend.

    pip install -r e2e/requirements.txt
    playwright install chromium      # or set E2E_CHANNEL=msedge to use an installed browser
    python -m pytest e2e
"""
import os
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import main  # noqa: E402
from tests.pdf import make_pdf  # noqa: E402

LEASE = [
    "1. RENT: Tenant shall pay $2,100 per month, due on the 1st.",
    "2. LATE FEES: A late fee of $75 applies after the 5th.",
    "3. SECURITY DEPOSIT: Tenant pays a security deposit of $2,100.",
    "4. ENTRY: Landlord may enter the unit with 12 hours notice. <img src=x>",
    "5. RENT INCREASES: Landlord may raise rent with 60 days notice.",
]


class PDFs(BaseHTTPRequestHandler):
    files = {"/lease.pdf": make_pdf(LEASE), "/scan.pdf": make_pdf(["x"])}

    def do_GET(self):
        data = self.files.get(self.path)
        self.send_response(200 if data else 404)
        self.send_header("Content-Type", "application/pdf")
        self.end_headers()
        self.wfile.write(data or b"")

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def servers():
    os.environ["GEMINI_API_KEY"] = ""  # no key: the built-in rules answer, and nothing is sent to an AI
    api = uvicorn.Server(uvicorn.Config(main.app, port=8000, log_level="warning"))
    threading.Thread(target=api.run, daemon=True).start()
    pdfs = ThreadingHTTPServer(("localhost", 0), PDFs)  # the PDF viewer keeps a connection open
    threading.Thread(target=pdfs.serve_forever, daemon=True).start()
    deadline = time.time() + 10
    while not api.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://localhost:{pdfs.server_port}"
    pdfs.shutdown()
    api.should_exit = True


@contextmanager
def browser(profile: Path):
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(profile), channel=os.getenv("E2E_CHANNEL", "chromium"), headless=True, viewport={"width": 1200, "height": 900},
            ignore_default_args=["--disable-extensions"],
            args=[f"--disable-extensions-except={ROOT}", f"--load-extension={ROOT}"])
        try:
            worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker", timeout=10_000)
            yield context, worker
        finally:
            context.close()


def open_sidebar(context, worker, url: str):
    """What the popup's Analyze button does, on a tab showing `url`."""
    worker.evaluate("() => chrome.storage.local.set({ backendUrl: 'http://localhost:8000' })")
    page = context.new_page()
    page.goto(url)
    page.wait_for_timeout(1000)  # let the PDF viewer settle
    page.bring_to_front()
    worker.evaluate("""async () => {
        const [tab] = await chrome.tabs.query({ active: true });
        await chrome.tabs.sendMessage(tab.id, { action: 'openSidebar' }, { frameId: 0 });
    }""")
    return page.frame_locator("#sn-sidebar-frame")


def test_analyzes_the_pdf_in_the_tab(servers, tmp_path):
    with browser(tmp_path) as (context, worker):
        sidebar = open_sidebar(context, worker, f"{servers}/lease.pdf")
        sidebar.locator(".term-card").first.wait_for(timeout=10_000)
        values = dict(zip(sidebar.locator(".term-name").all_inner_texts(), sidebar.locator(".term-value").all_inner_texts()))
        # These come from LEASE, not from the sample lease built into the sidebar.
        assert values["Monthly Rent"] == "$2,100"
        assert values["Late Fee"] == "$75"
        assert values["Landlord Entry"] == "12 hours' notice"
        assert "built-in rules" in sidebar.locator("#notice").inner_text()
        assert sidebar.locator("#termsList img").count() == 0  # text from the lease is never markup


def test_says_so_when_a_pdf_cannot_be_read(servers, tmp_path):
    with browser(tmp_path) as (context, worker):
        sidebar = open_sidebar(context, worker, f"{servers}/scan.pdf")
        sidebar.get_by_text("may be a scan").wait_for(timeout=10_000)
        assert sidebar.locator(".term-card").count() == 0  # never shows the sample as if it were theirs
        sidebar.get_by_role("button", name="Try a sample lease").click()
        sidebar.get_by_text("made-up sample lease").wait_for(timeout=10_000)
