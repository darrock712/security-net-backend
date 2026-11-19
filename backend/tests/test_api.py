from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def test_health(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["gemini_configured"] is False


def test_analyze_without_key_returns_503(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post("/api/analyze", json={"prompt": "hi"})
    assert r.status_code == 503


def test_analyze_rejects_empty_and_long_prompts(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("MAX_PROMPT_CHARS", "10")
    assert client.post("/api/analyze", json={"prompt": ""}).status_code == 422
    assert client.post("/api/analyze", json={"prompt": "x" * 11}).status_code == 413


def test_analyze_proxies_to_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.delenv("MAX_PROMPT_CHARS", raising=False)

    async def fake(prompt, api_key, model):
        return f"echo:{prompt}"

    monkeypatch.setattr(main, "call_gemini", fake)
    r = client.post("/api/analyze", json={"prompt": "lease"})
    assert r.status_code == 200
    assert r.json() == {"text": "echo:lease"}


def test_cors_allows_extension_origin_only():
    ext = "chrome-extension://" + "a" * 32
    ok = client.options("/api/analyze", headers={"Origin": ext, "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == ext
    bad = client.options("/api/analyze", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers
