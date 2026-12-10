"""Integration tests against a real Postgres database.

Skipped unless EXITRAY_TEST_DATABASE_URL is set, e.g.:

    docker run -d --rm --name exitray-pg-test \
      -e POSTGRES_USER=exitray -e POSTGRES_PASSWORD=exitray -e POSTGRES_DB=exitray \
      -p 55432:5432 postgres:16-alpine
    EXITRAY_TEST_DATABASE_URL=postgresql://exitray:exitray@localhost:55432/exitray \
      PYTHONPATH=src python3 -m pytest tests/test_postgres_store.py -q

CI without a database still runs the fake-store contract tests.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio

from exitray.adapters.postgres_store import (
    PostgresStore,
    WatchlistLimitReached,
)
from exitray.worker.bootstrap import apply_schema

DSN = os.environ.get("EXITRAY_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DSN, reason="EXITRAY_TEST_DATABASE_URL is not set"
)

MINT_1 = "So11111111111111111111111111111111111111112"
MINT_2 = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
MINT_3 = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
MINT_4 = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


async def _fresh_store() -> PostgresStore:
    assert DSN is not None
    await apply_schema(DSN)
    conn = await asyncpg.connect(DSN)
    try:
        await conn.execute("TRUNCATE watchlist, share_links")
    finally:
        await conn.close()
    return PostgresStore(DSN, pool_min=1, pool_max=3)


@pytest_asyncio.fixture
async def store() -> AsyncIterator[PostgresStore]:
    item = await _fresh_store()
    try:
        yield item
    finally:
        await item.close()


@pytest.mark.asyncio
async def test_watchlist_roundtrip_and_limit(store: PostgresStore) -> None:
    assert await store.list_watchlist("hash-a") == []

    created, item = await store.add_watchlist("hash-a", MINT_1, None)
    assert created is True
    assert item["mint"] == MINT_1
    assert item["added_at"]

    created, item = await store.add_watchlist("hash-a", MINT_1, "my bag")
    assert created is False
    assert item["alias"] == "my bag"

    assert (await store.add_watchlist("hash-a", MINT_2, None))[0] is True
    assert (await store.add_watchlist("hash-a", MINT_3, None))[0] is True
    with pytest.raises(WatchlistLimitReached):
        await store.add_watchlist("hash-a", MINT_4, None)

    assert await store.list_watchlist("hash-b") == []
    assert len(await store.list_watchlist("hash-a")) == 3

    assert await store.remove_watchlist("hash-a", MINT_1) is True
    assert await store.remove_watchlist("hash-a", MINT_1) is False
    assert len(await store.list_watchlist("hash-a")) == 2
    assert (await store.add_watchlist("hash-a", MINT_4, None))[0] is True


@pytest.mark.asyncio
async def test_concurrent_adds_cannot_exceed_limit(store: PostgresStore) -> None:
    await store.add_watchlist("hash-c", MINT_1, None)
    await store.add_watchlist("hash-c", MINT_2, None)

    results = await asyncio.gather(
        store.add_watchlist("hash-c", MINT_3, None),
        store.add_watchlist("hash-c", MINT_4, None),
        return_exceptions=True,
    )

    successes = [r for r in results if not isinstance(r, Exception)]
    failures = [r for r in results if isinstance(r, WatchlistLimitReached)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert len(await store.list_watchlist("hash-c")) == 3


@pytest.mark.asyncio
async def test_share_link_survives_without_scan_state(store: PostgresStore) -> None:
    result = {"risk": {"index": 72, "band": "HIGH"}, "meta": {"depth": "deep"}}

    created = await store.create_share_link("scan-abc", MINT_1, result)
    assert created["scan_id"] == "scan-abc"
    assert created["expires_at"] is None

    fetched = await store.get_share_link("scan-abc")
    assert fetched is not None
    assert fetched["mint"] == MINT_1
    assert fetched["result"] == result

    assert await store.get_share_link("scan-missing") is None

    # Expired links are not served.
    assert DSN is not None
    conn = await asyncpg.connect(DSN)
    try:
        await conn.execute(
            "UPDATE share_links SET expires_at = now() - interval '1 hour' WHERE scan_id = $1",
            "scan-abc",
        )
    finally:
        await conn.close()
    assert await store.get_share_link("scan-abc") is None
