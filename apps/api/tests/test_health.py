from fastapi.testclient import TestClient

from exitray.api.main import app

client = TestClient(app)


def test_health_ok() -> None:
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "helius" in body["providers"]


def test_version_endpoint_reports_git_sha() -> None:
    resp = client.get("/v1/version")
    assert resp.status_code == 200
    body = resp.json()
    assert "git_sha" in body
    assert "version" in body


def test_cors_allows_localhost_3000() -> None:
    resp = client.options(
        "/v1/tokens/EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj/report",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:3000"
