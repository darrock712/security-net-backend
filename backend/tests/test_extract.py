from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from app import extract, main
from tests.pdf import make_pdf

client = TestClient(main.app)
LEASE = ["1. RENT: Tenant shall pay $1,750 per month.", "2. LATE FEES: A late fee of $150 applies.",
         "3. ENTRY: Landlord may enter the unit with 24-hour notice.", "4. NOTICES: All notices must be in writing."]


@pytest.fixture(autouse=True)
def fresh_limiter():
    main.limiter.hits.clear()


def post(data: bytes):
    return client.post("/api/extract", content=data, headers={"Content-Type": "application/pdf"})


def test_pdf_to_flagged_terms_end_to_end():
    r = post(make_pdf(LEASE))
    assert r.status_code == 200
    assert r.json()["pages"] == 1
    terms = {t["id"]: t for t in client.post("/api/check", json={"text": r.json()["text"]}).json()["terms"]}
    assert terms["late_fee"]["risk"] == "high"
    assert terms["landlord_entry"]["value"] == "24 hours' notice"


def test_rejects_what_it_cannot_read():
    assert post(b"hello").status_code == 415
    assert post(b"%PDF-1.4 broken").status_code == 422
    scan = post(make_pdf(["x"]))
    assert scan.status_code == 422 and "scan" in scan.json()["detail"]


def test_rejects_password_protected_pdfs():
    writer = PdfWriter(clone_from=PdfReader(BytesIO(make_pdf(LEASE))))
    writer.encrypt("secret", algorithm="RC4-128")
    out = BytesIO()
    writer.write(out)
    r = post(out.getvalue())
    assert r.status_code == 422 and "password" in r.json()["detail"]


def test_size_and_page_limits(monkeypatch):
    monkeypatch.setattr(main, "MAX_BYTES", 100)
    assert post(make_pdf(LEASE)).status_code == 413
    monkeypatch.undo()
    monkeypatch.setattr(extract, "MAX_PAGES", 0)
    assert post(make_pdf(LEASE)).status_code == 413


def test_check_needs_text():
    assert client.post("/api/check", json={"text": ""}).status_code == 422
