"""Behavioral checks for API hardening middleware.

The static audit (test_security_audit.py) greps for patterns; these tests prove
the controls actually run on a response.
"""

from fastapi.testclient import TestClient

from exitray.api import main


def test_security_headers_present() -> None:
    client = TestClient(main.app)
    response = client.get("/v1/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "geolocation=()" in response.headers["permissions-policy"]
    assert "default-src 'none'" in response.headers["content-security-policy"]


def test_rate_limit_returns_problem_json(monkeypatch) -> None:
    monkeypatch.setattr(main, "_RATE_LIMIT_PER_MIN", 2)
    main._rate_buckets.clear()
    client = TestClient(main.app)

    assert client.get("/v1/health").status_code == 200
    assert client.get("/v1/health").status_code == 200
    limited = client.get(
        "/v1/health", headers={"Origin": "http://localhost:3000"}
    )

    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "1"
    assert limited.headers["content-type"].startswith("application/problem+json")
    # CORS must stay the outermost middleware so browsers can read the error.
    assert (
        limited.headers.get("access-control-allow-origin")
        == "http://localhost:3000"
    )
    body = limited.json()
    assert body["code"] == "RATE_LIMITED"
    assert body["status"] == 429

    main._rate_buckets.clear()
