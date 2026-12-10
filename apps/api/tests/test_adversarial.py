"""Permanent adversarial regression tests (audit 2026-12-09, Fase 2).

Every case here was verified live during the audit; they must keep passing
so regressions in input handling cannot silently return.
"""

from fastapi.testclient import TestClient

from exitray.api.main import (
    app,
    get_pool_provider,
    get_security_provider,
    negative_cache,
    report_cache,
)
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

SOLANA_USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"
EVM_DEGEN = "0x4ed4E862860beD51a9570b96d89aF5E1B0Efefed"


class EmptyPoolProvider:
    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        return []


class FakeSecurityProvider:
    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        return SecurityInfo(chain=chain, source="fake")


def make_client() -> TestClient:
    app.dependency_overrides[get_pool_provider] = lambda: EmptyPoolProvider()
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    return TestClient(app, raise_server_exceptions=False)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()
    negative_cache.clear()


def _assert_no_leak(resp) -> None:
    text = resp.text
    for needle in ("Traceback", "/home/", "site-packages", 'File "'):
        assert needle not in text


def test_huge_address_rejected() -> None:
    client = make_client()
    resp = client.get("/v1/tokens/" + "A" * 8000 + "/report")
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_MINT"
    _assert_no_leak(resp)


def test_chain_path_injection_rejected() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{EVM_DEGEN}/report", params={"chain": "../../etc/passwd"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "CHAIN_UNSUPPORTED"
    _assert_no_leak(resp)


def test_chain_null_byte_rejected() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{EVM_DEGEN}/report", params={"chain": "base\x00.evil"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "CHAIN_UNSUPPORTED"


def test_chain_unicode_lookalike_rejected() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{EVM_DEGEN}/report", params={"chain": "ｂase"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "CHAIN_UNSUPPORTED"


def test_bad_eip55_checksum_rejected() -> None:
    client = make_client()
    resp = client.get(
        "/v1/tokens/0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAee/report",
        params={"chain": "base"},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_EVM_ADDRESS"


def test_solana_address_with_evm_chain_rejected() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{SOLANA_USDC}/report", params={"chain": "base"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "INVALID_ADDRESS"


def test_watchlist_without_device_rejected() -> None:
    client = make_client()
    resp = client.get("/v1/watchlist")
    assert resp.status_code == 401
    assert resp.json()["code"] == "DEVICE_REQUIRED"
    _assert_no_leak(resp)


def test_deep_scan_evm_rejected() -> None:
    client = make_client()
    resp = client.post(
        "/v1/scans",
        json={"mint": EVM_DEGEN, "chain": "base"},
        headers={"X-Device-ID": "adversarial-device"},
    )
    assert resp.status_code == 400
    assert resp.json()["code"] == "CHAIN_UNSUPPORTED"
    _assert_no_leak(resp)


def test_chain_param_case_insensitive() -> None:
    # F-13: chain ids normalized to lowercase.
    client = make_client()
    resp = client.get(f"/v1/tokens/{SOLANA_USDC}/report", params={"chain": "SOLANA"})
    assert resp.status_code == 200
    assert resp.json()["meta"]["chain"] == "solana"
