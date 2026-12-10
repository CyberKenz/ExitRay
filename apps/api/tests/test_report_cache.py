from decimal import Decimal

from fastapi.testclient import TestClient

from exitray.api.main import app, get_pool_provider, get_security_provider, report_cache
from exitray.application.report_cache import TTLCache
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"
JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


class CountingPoolProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def list_pools(self, mint: str, chain: str = "solana") -> list[PoolInfo]:
        self.calls += 1
        return [PoolInfo(address="pool1", reserve_usd=Decimal(1000))]


class FakeSecurityProvider:
    async def get_security(self, mint: str, chain: str = "solana") -> SecurityInfo:
        return SecurityInfo(source="fake")


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()


def test_second_request_served_from_cache() -> None:
    provider = CountingPoolProvider()
    app.dependency_overrides[get_pool_provider] = lambda: provider
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    client = TestClient(app, raise_server_exceptions=False)

    first = client.get(f"/v1/tokens/{USDC_MINT}/report")
    second = client.get(f"/v1/tokens/{USDC_MINT}/report")

    assert first.status_code == 200
    assert first.json()["meta"]["cache"]["hit"] is False
    assert second.json()["meta"]["cache"]["hit"] is True
    assert provider.calls == 1

    # Different mint -> cache miss.
    client.get(f"/v1/tokens/{JUP_MINT}/report")
    assert provider.calls == 2


def test_ttl_cache_expiry() -> None:
    now = [1000.0]
    cache: TTLCache = TTLCache(ttl_seconds=60.0, clock=lambda: now[0])
    cache.set(("MINT", "light"), {"ok": True})
    assert cache.get(("MINT", "light")) == {"ok": True}
    now[0] += 61.0
    assert cache.get(("MINT", "light")) is None
