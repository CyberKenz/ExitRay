from decimal import Decimal

import httpx
from fastapi.testclient import TestClient

from exitray.api.main import app, get_pool_provider, get_security_provider, report_cache
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"


class FakePoolProvider:
    async def list_pools(self, mint: str, chain: str = "solana") -> list[PoolInfo]:
        return [PoolInfo(address="pool1", reserve_usd=Decimal(1000))]


class FakeSecurityProvider:
    def __init__(self, fail: bool = False) -> None:
        self._fail = fail

    async def get_security(self, mint: str, chain: str = "solana") -> SecurityInfo:
        if self._fail:
            raise httpx.ConnectError("boom")
        return SecurityInfo(
            mint_authority_present=False,
            freeze_authority_present=False,
            lp_status="burned",
            lp_pct_locked=Decimal("100.0"),
            source="rugcheck",
        )


def make_client(security: FakeSecurityProvider) -> TestClient:
    app.dependency_overrides[get_pool_provider] = lambda: FakePoolProvider()
    app.dependency_overrides[get_security_provider] = lambda: security
    return TestClient(app, raise_server_exceptions=False)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()


def test_report_security_ok() -> None:
    client = make_client(FakeSecurityProvider())
    resp = client.get(f"/v1/tokens/{USDC_MINT}/report")
    assert resp.status_code == 200
    body = resp.json()
    assert body["modules"]["security"] == "ok"
    assert body["security"]["mint_authority_present"] is False
    assert body["security"]["lp_status"] == "burned"


def test_report_security_failure_partial() -> None:
    client = make_client(FakeSecurityProvider(fail=True))
    resp = client.get(f"/v1/tokens/{USDC_MINT}/report")
    assert resp.status_code == 200
    body = resp.json()
    assert body["modules"]["security"] == "unknown"
    assert body["security"] is None
    assert body["modules"]["pool"] == "ok"  # pool unaffected
