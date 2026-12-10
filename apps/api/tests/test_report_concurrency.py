import asyncio
import time
from decimal import Decimal

from fastapi.testclient import TestClient

from exitray.api.main import app, get_pool_provider, get_security_provider, report_cache
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"


class SlowPoolProvider:
    async def list_pools(self, mint: str, chain: str = "solana") -> list[PoolInfo]:
        await asyncio.sleep(0.2)
        return [PoolInfo(address="pool1", dex="raydium", reserve_usd=Decimal(1000))]


class SlowSecurityProvider:
    async def get_security(self, mint: str, chain: str = "solana") -> SecurityInfo:
        await asyncio.sleep(0.2)
        return SecurityInfo(source="fake")


def make_client() -> TestClient:
    app.dependency_overrides[get_pool_provider] = lambda: SlowPoolProvider()
    app.dependency_overrides[get_security_provider] = lambda: SlowSecurityProvider()
    return TestClient(app, raise_server_exceptions=False)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()


def test_report_providers_run_concurrently() -> None:
    # Each provider sleeps 0.2 s. Sequential calls would take ~0.4 s; concurrent
    # calls should finish in ~0.2 s. Threshold 0.35 s keeps margin for CI jitter
    # while still failing if the calls revert to sequential execution.
    client = make_client()
    start = time.perf_counter()
    resp = client.get(f"/v1/tokens/{USDC_MINT}/report")
    elapsed = time.perf_counter() - start

    assert resp.status_code == 200
    body = resp.json()
    assert body["modules"]["pool"] == "ok"
    assert body["modules"]["security"] == "ok"
    assert body["pool_count"] == 1
    assert elapsed < 0.35, f"providers ran sequentially: {elapsed:.3f}s"
