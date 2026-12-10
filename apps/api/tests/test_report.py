from decimal import Decimal

import httpx
from fastapi.testclient import TestClient

from exitray.api.main import app, get_pool_provider, get_security_provider, report_cache
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo


class FakeSecurityProvider:
    async def get_security(self, mint: str, chain: str = "solana") -> SecurityInfo:
        return SecurityInfo(source="fake")

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"


class FakeProvider:
    def __init__(self, pools: list[PoolInfo] | None = None, fail: bool = False) -> None:
        self._pools = pools or []
        self._fail = fail

    async def list_pools(self, mint: str, chain: str = "solana") -> list[PoolInfo]:
        if self._fail:
            raise httpx.ConnectError("boom")
        return self._pools


def make_client(provider: FakeProvider) -> TestClient:
    app.dependency_overrides[get_pool_provider] = lambda: provider
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    return TestClient(app, raise_server_exceptions=False)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()


def test_report_ok_with_pool() -> None:
    provider = FakeProvider(
        pools=[
            PoolInfo(
                address="pool1",
                dex="raydium",
                reserve_usd=Decimal(1200000),
                price_usd=Decimal("0.004"),
            )
        ]
    )
    client = make_client(provider)
    resp = client.get(f"/v1/tokens/{USDC_MINT}/report")
    assert resp.status_code == 200
    body = resp.json()
    assert body["modules"]["pool"] == "ok"
    assert body["pool"]["address"] == "pool1"
    assert body["token"]["holder_count"] is None


def test_report_provider_failure_is_partial_not_500() -> None:
    client = make_client(FakeProvider(fail=True))
    resp = client.get(f"/v1/tokens/{USDC_MINT}/report")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pool"] is None
    assert body["modules"]["pool"] == "unknown"


def test_report_invalid_mint_400_problem_json() -> None:
    client = make_client(FakeProvider())
    resp = client.get("/v1/tokens/not-a-mint/report")
    assert resp.status_code == 400
    assert resp.headers["content-type"].startswith("application/problem+json")
    assert resp.json()["code"] == "INVALID_MINT"


def test_report_evm_address_specific_code() -> None:
    # ADR-0007 auto-detect: EVM address with no pools on any live chain
    # -> 404 CA_NOT_RECOGNIZED (was EVM_NOT_SUPPORTED, then CHAIN_REQUIRED)
    client = make_client(FakeProvider())
    resp = client.get("/v1/tokens/0x1234567890abcdef1234567890abcdef12345678/report")
    assert resp.status_code == 404
    assert resp.json()["code"] == "CA_NOT_RECOGNIZED"
