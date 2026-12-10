"""Behavioral tests for the persisted watchlist API contract.

These use a fake store: no database is required. The real SQL path is covered
by tests/test_postgres_store.py when EXITRAY_TEST_DATABASE_URL is set.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from exitray.adapters.postgres_store import StoreUnavailable, WatchlistLimitReached
from exitray.api import main

DEVICE_A = "device-a"
DEVICE_B = "device-b"
MINT_1 = "So11111111111111111111111111111111111111112"
MINT_2 = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
MINT_3 = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
MINT_4 = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


class FakeStore:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, dict[str, Any]]] = {}
        self.raise_unavailable = False

    def _check(self) -> None:
        if self.raise_unavailable:
            raise StoreUnavailable("down")

    async def list_watchlist(self, device_hash: str) -> list[dict[str, Any]]:
        self._check()
        return list(self.items.get(device_hash, {}).values())

    async def add_watchlist(
        self, device_hash: str, mint: str, alias: str | None
    ) -> tuple[bool, dict[str, Any]]:
        self._check()
        bucket = self.items.setdefault(device_hash, {})
        if mint in bucket:
            bucket[mint]["alias"] = alias
            return False, dict(bucket[mint])
        if len(bucket) >= 3:
            raise WatchlistLimitReached("full")
        item = {"mint": mint, "alias": alias, "added_at": "2026-12-09T00:00:00+00:00"}
        bucket[mint] = item
        return True, dict(item)

    async def remove_watchlist(self, device_hash: str, mint: str) -> bool:
        self._check()
        return self.items.get(device_hash, {}).pop(mint, None) is not None


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    fake = FakeStore()
    monkeypatch.setattr(main, "_store", fake)
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def test_missing_or_blank_device_header_is_401(client: TestClient, store: FakeStore) -> None:
    for headers in ({}, {"X-Device-ID": "   "}):
        response = client.get("/v1/watchlist", headers=headers)
        assert response.status_code == 401
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"] == "DEVICE_REQUIRED"


def test_get_empty_watchlist_shape(client: TestClient, store: FakeStore) -> None:
    response = client.get("/v1/watchlist", headers={"X-Device-ID": DEVICE_A})
    assert response.status_code == 200
    assert response.json() == {"items": [], "count": 0, "limit": 3}
    assert response.headers["cache-control"] == "private, no-store"
    # Never echo the raw device id or its hash.
    assert DEVICE_A not in response.text


def test_add_update_and_isolate_devices(client: TestClient, store: FakeStore) -> None:
    first = client.post(
        "/v1/watchlist", json={"mint": MINT_1}, headers={"X-Device-ID": DEVICE_A}
    )
    assert first.status_code == 201
    assert first.json()["created"] is True
    assert first.json()["item"]["mint"] == MINT_1

    updated = client.post(
        "/v1/watchlist",
        json={"mint": MINT_1, "alias": "my bag"},
        headers={"X-Device-ID": DEVICE_A},
    )
    assert updated.status_code == 200
    assert updated.json()["created"] is False
    assert updated.json()["item"]["alias"] == "my bag"

    other = client.get("/v1/watchlist", headers={"X-Device-ID": DEVICE_B})
    assert other.json()["items"] == []


def test_limit_of_three_is_enforced(client: TestClient, store: FakeStore) -> None:
    for mint in (MINT_1, MINT_2, MINT_3):
        assert (
            client.post(
                "/v1/watchlist", json={"mint": mint}, headers={"X-Device-ID": DEVICE_A}
            ).status_code
            == 201
        )

    over = client.post(
        "/v1/watchlist", json={"mint": MINT_4}, headers={"X-Device-ID": DEVICE_A}
    )
    assert over.status_code == 409
    assert over.json()["code"] == "WATCHLIST_LIMIT_REACHED"
    assert over.headers["content-type"].startswith("application/problem+json")


def test_invalid_mint_and_alias_are_400(client: TestClient, store: FakeStore) -> None:
    bad_mint = client.post(
        "/v1/watchlist", json={"mint": "not-a-mint"}, headers={"X-Device-ID": DEVICE_A}
    )
    assert bad_mint.status_code == 400
    assert bad_mint.json()["code"] == "INVALID_MINT"

    long_alias = client.post(
        "/v1/watchlist",
        json={"mint": MINT_1, "alias": "x" * 61},
        headers={"X-Device-ID": DEVICE_A},
    )
    assert long_alias.status_code == 400
    assert long_alias.json()["code"] == "INVALID_INPUT"


def test_delete_is_204_then_404(client: TestClient, store: FakeStore) -> None:
    client.post("/v1/watchlist", json={"mint": MINT_1}, headers={"X-Device-ID": DEVICE_A})

    deleted = client.delete(f"/v1/watchlist/{MINT_1}", headers={"X-Device-ID": DEVICE_A})
    assert deleted.status_code == 204
    assert deleted.content == b""

    again = client.delete(f"/v1/watchlist/{MINT_1}", headers={"X-Device-ID": DEVICE_A})
    assert again.status_code == 404
    assert again.json()["code"] == "WATCHLIST_NOT_FOUND"


def test_store_outage_is_503_not_fake_success(
    client: TestClient, store: FakeStore
) -> None:
    store.raise_unavailable = True
    response = client.get("/v1/watchlist", headers={"X-Device-ID": DEVICE_A})
    assert response.status_code == 503
    assert response.json()["code"] == "PROVIDER_UNAVAILABLE"

    write = client.post(
        "/v1/watchlist", json={"mint": MINT_1}, headers={"X-Device-ID": DEVICE_A}
    )
    assert write.status_code == 503
