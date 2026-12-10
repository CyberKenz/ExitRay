"""Multi-chain Fase 1 (ADR-0007): EVM validation, registry, adapters, risk, API."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exitray.adapters.geckoterminal import parse_pools
from exitray.adapters.goplus import parse_token_security
from exitray.api.main import (
    app,
    get_pool_provider,
    get_security_provider,
    negative_cache,
    report_cache,
)
from exitray.config import load_chains
from exitray.domain.risk import calculate_risk_index
from exitray.domain.validation import (
    MintValidationError,
    keccak256,
    validate_evm_address,
)
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

FIXTURES = Path(__file__).parent / "fixtures"
DEGEN_BASE = "0x4ed4E862860beD51a9570b96d89aF5E1B0Efefed"
BABYDOGE_BSC = "0xc748673057861a797275cd8a068abb95a902e8de"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


# --- Keccak / EIP-55 ---------------------------------------------------------

def test_keccak256_empty_vector() -> None:
    assert keccak256(b"").hex() == (
        "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    )


@pytest.mark.parametrize(
    "checksummed",
    [
        "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed",
        "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
        "0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB",
        "0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb",
    ],
)
def test_eip55_official_vectors(checksummed: str) -> None:
    assert validate_evm_address(checksummed) == "0x" + checksummed[2:].lower()


def test_evm_bad_checksum_rejected() -> None:
    with pytest.raises(MintValidationError) as exc:
        validate_evm_address("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAee")
    assert exc.value.code == "INVALID_EVM_ADDRESS"


def test_evm_lowercase_and_bad_shapes() -> None:
    assert validate_evm_address(DEGEN_BASE.lower()) == DEGEN_BASE.lower()
    for bad in ["0x123", "4ed4E862860beD51a9570b96d89aF5E1B0Efefed", "0xZZZZE862860beD51a9570b96d89aF5E1B0Efefed"]:
        with pytest.raises(MintValidationError):
            validate_evm_address(bad)


# --- Registry ----------------------------------------------------------------

def test_chain_registry_loads_all_targets() -> None:
    chains = load_chains()
    for key in ["solana", "ethereum", "bsc", "base", "robinhood", "arc", "hyperevm", "ink", "elysium"]:
        assert key in chains, key
    assert chains["base"].chain_id == 8453
    assert chains["base"].geckoterminal_network == "base"
    assert chains["base"].goplus_chain_id == "8453"
    assert chains["elysium"].chain_id == 99901
    assert chains["solana"].type == "SVM"


# --- GeckoTerminal per-chain fixtures (live responses 2026-12-09) ------------

def test_parse_pools_base_fixture() -> None:
    pools = parse_pools(_load("geckoterminal_base_degen_pools.json"), chain="base", network="base")
    assert pools
    assert pools[0].chain == "base"
    assert pools[0].address.startswith("0x")
    assert pools[0].reserve_usd is not None and pools[0].reserve_usd > 0
    assert pools[0].price_usd is not None


def test_parse_pools_bsc_fixture() -> None:
    pools = parse_pools(_load("geckoterminal_bsc_babydoge_pools.json"), chain="bsc", network="bsc")
    assert pools
    assert pools[0].chain == "bsc"
    assert pools[0].reserve_usd is not None and pools[0].reserve_usd > 0


# --- GoPlus fixtures (live responses 2026-12-09) -----------------------------

def test_parse_goplus_base_degen() -> None:
    sec = parse_token_security(_load("goplus_base_degen.json"), DEGEN_BASE, "base")
    assert sec.chain == "base"
    assert sec.source == "goplus"
    assert sec.is_honeypot is False
    assert sec.buy_tax == Decimal(0)
    assert sec.sell_tax == Decimal(0)
    assert sec.is_mintable is True
    assert sec.owner_address is not None


def test_parse_goplus_base_degen_lp_unknown_without_locked_detail() -> None:
    # F-02: UniV3 NFT positions without locked_detail must NOT be read as
    # "unlocked 0%" — lock status is unknown from top-10 holders alone.
    sec = parse_token_security(_load("goplus_base_degen.json"), DEGEN_BASE, "base")
    assert sec.lp_status == "unknown"
    assert sec.lp_pct_locked is None


def test_parse_goplus_bsc_babydoge() -> None:
    sec = parse_token_security(_load("goplus_bsc_babydoge.json"), BABYDOGE_BSC, "bsc")
    assert sec.chain == "bsc"
    assert sec.is_honeypot is False
    assert sec.buy_tax == Decimal(0)


def test_parse_goplus_missing_address_is_unknown() -> None:
    sec = parse_token_security({"code": 1, "result": {}}, DEGEN_BASE, "base")
    assert sec.is_honeypot is None
    assert sec.buy_tax is None
    assert sec.lp_status == "unknown"


def test_geckoterminal_404_is_empty_not_failure() -> None:
    # Regression (2026-12-09): GT 404 (token not on network) must return []
    # and must not trip the circuit breaker or surface as provider failure.
    import asyncio

    import httpx

    from exitray.adapters.geckoterminal import GeckoTerminalPoolProvider

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"errors": [{"status": "404", "title": "Not Found"}]})

    client = httpx.AsyncClient(
        base_url="https://api.geckoterminal.com/api/v2",
        transport=httpx.MockTransport(handler),
    )
    provider = GeckoTerminalPoolProvider(client=client, networks={"base": "base"})
    result = asyncio.run(provider.list_pools(DEGEN_BASE, "base"))
    assert result == []
    assert provider._breaker.allow()  # breaker untouched by 404


# --- Honeypot.is fallback (F-07) ---------------------------------------------

def test_parse_honeypot_base_fixture() -> None:
    from exitray.adapters.honeypot import parse_honeypot

    sec = parse_honeypot(_load("honeypot_base_degen.json"), DEGEN_BASE, "base")
    assert sec.chain == "base"
    assert sec.source == "honeypot.is"
    assert sec.is_honeypot is False
    assert sec.buy_tax == Decimal(0)
    assert sec.is_proxy is False


def test_parse_honeypot_malformed_is_unknown() -> None:
    from exitray.adapters.honeypot import parse_honeypot

    sec = parse_honeypot({"error": "nope"}, DEGEN_BASE, "base")
    assert sec.is_honeypot is None
    assert sec.buy_tax is None


def test_security_dispatcher_falls_back_to_honeypot() -> None:
    # GoPlus returns all-None core fields -> Honeypot.is fills honeypot/tax.
    from exitray.api.main import _merge_evm_security

    primary = SecurityInfo(chain="base", source="goplus")
    fallback = SecurityInfo(
        chain="base", source="honeypot.is", is_honeypot=True,
        buy_tax=Decimal("0.1"), sell_tax=Decimal("0.2"), is_proxy=True,
    )
    merged = _merge_evm_security(primary, fallback)
    assert merged.is_honeypot is True
    assert merged.buy_tax == Decimal("0.1")
    assert merged.is_proxy is True
    assert merged.source == "goplus+honeypot.is"


# --- Risk engine EVM branch ----------------------------------------------------

def test_risk_evm_honeypot_scores_100() -> None:
    sec = SecurityInfo(chain="base", source="goplus", is_honeypot=True)
    r = calculate_risk_index(None, None, None, sec, None, chain_type="EVM")
    comp = next(c for c in r.components if c.name == "security")
    assert comp.score == Decimal(100)


def test_risk_evm_clean_token_low_security_score() -> None:
    sec = SecurityInfo(
        chain="base", source="goplus", is_honeypot=False,
        buy_tax=Decimal(0), sell_tax=Decimal(0), is_mintable=False,
        lp_status="locked",
    )
    r = calculate_risk_index(None, None, None, sec, None, chain_type="EVM")
    comp = next(c for c in r.components if c.name == "security")
    assert comp.score == Decimal(0)


def test_risk_evm_unknown_security_penalized() -> None:
    sec = SecurityInfo(chain="hyperevm", source="goplus")  # all EVM fields None
    r = calculate_risk_index(None, None, None, sec, None, chain_type="EVM")
    comp = next(c for c in r.components if c.name == "security")
    assert comp.score is None
    assert any(p.reason == "evm security unknown" for p in r.penalties)


def test_risk_partial_when_available_weight_below_half() -> None:
    # F-01: light-mode data (only security scored = 15% weight; drift is
    # unavailable without history) must never produce a plain band.
    sec = SecurityInfo(
        chain="base", source="goplus", is_honeypot=False,
        buy_tax=Decimal(0), sell_tax=Decimal(0), is_mintable=False,
        lp_status="locked",
    )
    r = calculate_risk_index(None, None, None, sec, None, chain_type="EVM")
    assert r.partial is True
    assert r.band == "partial"
    assert r.index_min is not None and r.index_max is not None
    assert r.index_min <= r.risk_index <= r.index_max
    assert r.index_max - r.index_min >= Decimal(50)  # wide honest range


def test_risk_drift_unavailable_without_history() -> None:
    # H-02: drift must be unavailable (None), never a fabricated baseline 50.
    sec = SecurityInfo(
        chain="base", source="goplus", is_honeypot=False,
        buy_tax=Decimal(0), sell_tax=Decimal(0), is_mintable=False,
        lp_status="locked",
    )
    r = calculate_risk_index(None, None, None, sec, None, chain_type="EVM")
    comp = next(c for c in r.components if c.name == "drift")
    assert comp.score is None
    assert comp.weighted_score is None
    assert any(p.reason == "drift history unknown" for p in r.penalties)


def test_risk_full_data_not_partial() -> None:
    from decimal import Decimal as D

    from exitray.ports.deep import ConcentrationMetrics, CPMMWaterfall, LaunchCohort

    conc = ConcentrationMetrics(
        top1_pct=D(5), top3_pct=D(10), top5_pct=D(15), top10_pct=D(20), top20_pct=D(25),
        ecr5=D(1), gini_sample=D("0.5"), hhi_sample=D(1000), hhi_supply_lb=D(1000),
        nakamoto=3, non_lp_supply=D(0), sample_size=20,
    )
    amm = CPMMWaterfall(
        pool_type="cpmm", points=[], top1_impact_pct=D(-2), top3_impact_pct=D(-10),
        top5_impact_pct=D(-15), top10_impact_pct=D(-20),
        saturated=False, confidence=0.9, label="ok",
    )
    cohort = LaunchCohort(
        cluster_score=D(10), cluster_confidence=0.9, wallet_count=20,
        supply_pct=D(5), edges_above_threshold=0, label="ok", wallets=[],
    )
    sec = SecurityInfo(
        chain="base", source="goplus", is_honeypot=False,
        buy_tax=Decimal(0), sell_tax=Decimal(0), is_mintable=False, lp_status="locked",
    )
    r = calculate_risk_index(conc, amm, cohort, sec, None, chain_type="EVM")
    assert r.partial is False
    assert r.band in ("low", "moderate", "elevated", "critical")


def test_risk_no_double_lp_penalty() -> None:
    # F-08: one cause (LP unknown) = one penalty, not two.
    sec = SecurityInfo(lp_status="unknown", source="fake")
    r = calculate_risk_index(None, None, None, sec, None)
    lp_penalties = [p for p in r.penalties if "lp" in p.reason.lower()]
    assert len(lp_penalties) == 1


def test_risk_svm_unchanged_by_evm_branch() -> None:
    sec = SecurityInfo(mint_authority_present=False, freeze_authority_present=False, lp_status="locked")
    r = calculate_risk_index(None, None, None, sec, None)  # default SVM
    comp = next(c for c in r.components if c.name == "security")
    assert comp.score == Decimal(0)


# --- API chain resolution ------------------------------------------------------

class FakePoolProvider:
    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        return [PoolInfo(address="0xpool", dex="uniswap", reserve_usd=Decimal(1000), chain=chain)]


class FakeSecurityProvider:
    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        return SecurityInfo(chain=chain, source="fake", is_honeypot=False, buy_tax=Decimal(0), sell_tax=Decimal(0))


def make_client() -> TestClient:
    app.dependency_overrides[get_pool_provider] = lambda: FakePoolProvider()
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    return TestClient(app, raise_server_exceptions=False)


def teardown_function() -> None:
    app.dependency_overrides.clear()
    report_cache.clear()
    negative_cache.clear()


def test_api_evm_without_chain_auto_detects_base() -> None:
    # Owner decision: no chain dropdown; backend probes live EVM chains.
    # FakePoolProvider returns pools for every chain -> first live wins (base).
    client = make_client()
    resp = client.get(f"/v1/tokens/{DEGEN_BASE}/report")
    assert resp.status_code == 200
    assert resp.json()["meta"]["chain"] == "base"


class EmptyPoolProvider:
    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        return []


def test_api_unknown_evm_address_not_recognized() -> None:
    app.dependency_overrides[get_pool_provider] = lambda: EmptyPoolProvider()
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/v1/tokens/0x000000000000000000000000000000000000dEaD/report")
    assert resp.status_code == 404
    assert resp.json()["code"] == "CA_NOT_RECOGNIZED"


class CountingEmptyPoolProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        self.calls += 1
        return []


def test_api_unknown_evm_negative_cache_prevents_reprobe() -> None:
    # F-05: repeated unknown-CA scans must not burn provider quota each time.
    counter = CountingEmptyPoolProvider()
    app.dependency_overrides[get_pool_provider] = lambda: counter
    app.dependency_overrides[get_security_provider] = lambda: FakeSecurityProvider()
    client = TestClient(app, raise_server_exceptions=False)
    addr = "/v1/tokens/0x000000000000000000000000000000000000dEaD/report"
    assert client.get(addr).status_code == 404
    calls_after_first = counter.calls
    assert calls_after_first > 0
    assert client.get(addr).status_code == 404
    assert counter.calls == calls_after_first  # served from negative cache


def test_circuit_breaker_opens_after_consecutive_failures() -> None:
    from exitray.adapters.resilience import CircuitBreaker, CircuitOpenError

    now = [1000.0]
    breaker = CircuitBreaker(failure_threshold=3, reset_timeout_s=30.0, clock=lambda: now[0])
    assert breaker.allow()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.allow()
    breaker.record_failure()
    assert not breaker.allow()
    with pytest.raises(CircuitOpenError):
        breaker.check()
    now[0] += 31.0  # half-open after reset timeout
    assert breaker.allow()
    breaker.record_success()
    assert breaker.allow()


def test_api_evm_with_chain_base_ok() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{DEGEN_BASE}/report", params={"chain": "base"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["meta"]["chain"] == "base"
    assert body["meta"]["chain_type"] == "EVM"
    assert body["pool"]["chain"] == "base"
    assert body["security"]["chain"] == "base"
    assert body["security"]["is_honeypot"] is False
    assert body["risk"]["risk_index"] is not None


def test_api_unknown_chain_unsupported() -> None:
    client = make_client()
    resp = client.get(f"/v1/tokens/{DEGEN_BASE}/report", params={"chain": "nosuchchain"})
    assert resp.status_code == 400
    assert resp.json()["code"] == "CHAIN_UNSUPPORTED"


def test_api_solana_still_default() -> None:
    client = make_client()
    resp = client.get("/v1/tokens/EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj/report")
    assert resp.status_code == 200
    assert resp.json()["meta"]["chain"] == "solana"
