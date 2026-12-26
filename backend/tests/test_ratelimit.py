from fastapi.testclient import TestClient

from app import main
from app.ratelimit import RateLimiter


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def test_blocks_over_the_limit_then_lets_go():
    clock = Clock()
    limiter = RateLimiter(window=60, clock=clock)
    assert [limiter.check("a", 2) for _ in range(3)] == [0, 0, 60]
    assert limiter.check("b", 2) == 0  # other clients are not affected
    clock.now = 59.5
    assert limiter.check("a", 2) == 1
    clock.now = 60
    assert limiter.check("a", 2) == 0


def test_forgets_idle_clients():
    clock = Clock()
    limiter = RateLimiter(window=60, max_clients=2, clock=clock)
    limiter.check("a", 5)
    limiter.check("b", 5)
    clock.now = 100
    limiter.check("c", 5)
    assert set(limiter.hits) == {"c"}


def test_api_answers_429_with_retry_after(monkeypatch):
    main.limiter.hits.clear()
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "1")
    client = TestClient(main.app)
    assert client.post("/api/check", json={"text": "lease"}).status_code == 200
    r = client.post("/api/check", json={"text": "lease"})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) >= 1
    assert client.get("/health").status_code == 200  # health checks are never limited
    main.limiter.hits.clear()
