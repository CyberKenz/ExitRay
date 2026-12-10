"""Behavioral tests for durable share links.

The fake store models the share_links row; real SQL is covered by
tests/test_postgres_store.py when EXITRAY_TEST_DATABASE_URL is set.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from exitray.adapters.postgres_store import StoreUnavailable
from exitray.api import main

MINT = "So11111111111111111111111111111111111111112"
RESULT: dict[str, Any] = {
    "risk": {"index": 72, "band": "HIGH", "confidence": "0.8100"},
    "meta": {"depth": "deep", "version": "risk-2026.12.1"},
}


class FakeScanState:
    def __init__(self, scans: dict[str, dict[str, Any]]) -> None:
        self._scans = scans

    async def get(self, scan_id: str) -> dict[str, Any] | None:
        return self._scans.get(scan_id)


class FakeShareStore:
    def __init__(self) -> None:
        self.shares: dict[str, dict[str, Any]] = {}
        self.raise_unavailable = False

    def _check(self) -> None:
        if self.raise_unavailable:
            raise StoreUnavailable("down")

    async def create_share_link(
        self, scan_id: str, mint: str, result: dict[str, Any]
    ) -> dict[str, Any]:
        self._check()
        row = {
            "scan_id": scan_id,
            "mint": mint,
            "created_at": "2026-12-09T00:00:00+00:00",
            "expires_at": None,
        }
        self.shares[scan_id] = {**row, "result": result}
        return row

    async def get_share_link(self, scan_id: str) -> dict[str, Any] | None:
        self._check()
        return self.shares.get(scan_id)


def completed_scan(scan_id: str = "abc12345") -> dict[str, Any]:
    return {
        "scan_id": scan_id,
        "mint": MINT,
        "status": "completed",
        "result": RESULT,
        "created_at": "2026-12-09T00:00:00+00:00",
    }


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeShareStore:
    fake = FakeShareStore()
    monkeypatch.setattr(main, "_store", fake)
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def test_create_share_persists_result(
    client: TestClient, store: FakeShareStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "scan_state", FakeScanState({"abc12345": completed_scan()}))

    response = client.post("/v1/share", json={"scan_id": "abc12345"})
    assert response.status_code == 200
    body = response.json()
    assert body["mint"] == MINT
    assert body["share_url"].endswith(f"/s/{MINT}")
    assert body["expires_at"] is None
    assert store.shares["abc12345"]["result"] == RESULT


def test_create_share_rejects_unknown_or_unfinished(
    client: TestClient, store: FakeShareStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    pending = completed_scan("pending1")
    pending["status"] = "running"
    monkeypatch.setattr(
        main,
        "scan_state",
        FakeScanState({"pending1": pending, "noresult": {**completed_scan("noresult"), "result": None}}),
    )

    missing = client.post("/v1/share", json={"scan_id": "nope"})
    assert missing.status_code == 404
    assert missing.json()["code"] == "SCAN_NOT_FOUND"

    unfinished = client.post("/v1/share", json={"scan_id": "pending1"})
    assert unfinished.status_code == 400
    assert unfinished.json()["code"] == "SCAN_NOT_COMPLETED"

    empty = client.post("/v1/share", json={"scan_id": "noresult"})
    assert empty.status_code == 409
    assert empty.json()["code"] == "SHARE_UNAVAILABLE"


def test_create_share_requires_scan_id(client: TestClient, store: FakeShareStore) -> None:
    response = client.post("/v1/share", json={})
    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_INPUT"


def test_get_share_returns_persisted_result(
    client: TestClient, store: FakeShareStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "scan_state", FakeScanState({"abc12345": completed_scan()}))
    client.post("/v1/share", json={"scan_id": "abc12345"})

    # The in-memory scan is gone (simulates an API restart); the share survives.
    monkeypatch.setattr(main, "scan_state", FakeScanState({}))

    response = client.get("/v1/share/abc12345")
    assert response.status_code == 200
    assert response.json()["result"] == RESULT
    assert response.headers["cache-control"] == "public, max-age=60"


def test_get_unknown_share_is_404(client: TestClient, store: FakeShareStore) -> None:
    response = client.get("/v1/share/missing")
    assert response.status_code == 404
    assert response.json()["code"] == "SHARE_NOT_FOUND"

    too_long = client.get("/v1/share/" + "x" * 65)
    assert too_long.status_code == 400


def test_share_store_outage_is_503(
    client: TestClient, store: FakeShareStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "scan_state", FakeScanState({"abc12345": completed_scan()}))
    store.raise_unavailable = True

    created = client.post("/v1/share", json={"scan_id": "abc12345"})
    assert created.status_code == 503
    assert created.json()["code"] == "PROVIDER_UNAVAILABLE"

    fetched = client.get("/v1/share/abc12345")
    assert fetched.status_code == 503
