"""H-01: deep scan must never guess fee, pool type, or reserves."""

from decimal import Decimal
from typing import Any, Self

import httpx
import pytest

import exitray.application.deep_scan as deep_scan_module
from exitray.adapters.geckoterminal import parse_pools
from exitray.application.deep_scan import (
    DeepScanService,
    _pool_type,
    _reserve_base,
    _unknown_waterfall,
)
from exitray.config import Settings
from exitray.ports.deep import AccountInfo
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo, TopHolder


def _pool(**kwargs: object) -> PoolInfo:
    return PoolInfo(address="pool1", **kwargs)  # type: ignore[arg-type]


def test_pool_type_passthrough_and_unknown() -> None:
    assert _pool_type(_pool(pool_type="cpmm")) == "cpmm"
    assert _pool_type(_pool(pool_type="clmm")) == "clmm"
    assert _pool_type(_pool(pool_type="dlmm")) == "dlmm"
    assert _pool_type(_pool(pool_type="bonding_curve")) == "unknown"
    assert _pool_type(_pool(pool_type=None)) == "unknown"
    assert _pool_type(None) == "unknown"


def test_reserve_base_only_for_symmetric_cpmm() -> None:
    pool = _pool(reserve_usd=Decimal(200), price_usd=Decimal(2))
    assert _reserve_base(pool, "cpmm") == Decimal(50)
    assert _reserve_base(pool, "clmm") is None
    assert _reserve_base(pool, "unknown") is None
    assert _reserve_base(_pool(reserve_usd=Decimal(200), price_usd=Decimal(0)), "cpmm") is None
    assert _reserve_base(_pool(reserve_usd=None, price_usd=Decimal(2)), "cpmm") is None
    assert _reserve_base(None, "cpmm") is None


def test_unknown_waterfall_shape() -> None:
    wf = _unknown_waterfall("unknown")
    assert wf.pool_type == "unknown"
    assert wf.points == []
    assert wf.top1_impact_pct is None
    assert wf.top3_impact_pct is None
    assert wf.confidence == 0.0
    assert wf.label is not None and "unknown" in wf.label


class _RpcDownAdapter:
    """Fake RPC adapter: largest-accounts always fails (free-RPC reality)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def get_largest_accounts(self, mint: str) -> list[Any]:
        raise httpx.HTTPError("RPC unavailable after 1 endpoint(s): 429")

    async def get_multiple_accounts(self, addresses: list[str]) -> list[AccountInfo]:
        return [
            AccountInfo(address=a, owner="TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                        lamports=1, data=None, executable=False, rent_epoch=None)
            for a in addresses
        ]


@pytest.mark.asyncio
async def test_deep_scan_falls_back_to_rugcheck_holders(monkeypatch: pytest.MonkeyPatch) -> None:
    """RPC down + RugCheck topHolders present -> holders from fallback, partial."""
    monkeypatch.setattr(deep_scan_module, "HeliusDeepScanAdapter", _RpcDownAdapter)
    service = DeepScanService(Settings())
    security = SecurityInfo(
        source="rugcheck",
        top_holders=(
            TopHolder(address="TokenAcct111", amount=Decimal(900), decimals=6,
                      ui_amount=Decimal("0.0009")),
            TopHolder(address="TokenAcct222", amount=Decimal(100), decimals=6,
                      ui_amount=Decimal("0.0001")),
        ),
        total_holders=2,
    )
    result = await service.run_deep_scan("SomeMint111", "fallback-test-device", None, security)
    assert len(result.holders) == 2
    assert result.partial is True
    assert result.warning is not None and "RugCheck fallback" in result.warning


@pytest.mark.asyncio
async def test_deep_scan_partial_when_rpc_and_rugcheck_both_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RPC down + no RugCheck holders -> partial result, never an exception."""
    monkeypatch.setattr(deep_scan_module, "HeliusDeepScanAdapter", _RpcDownAdapter)
    service = DeepScanService(Settings())
    result = await service.run_deep_scan("SomeMint111", "fallback-test-device-2", None, None)
    assert result.holders == []
    assert result.partial is True
    assert result.error_code == "QUOTA_EXCEEDED"  # 429 in fake RPC error


def test_parse_pools_fee_and_type_from_payload() -> None:
    payload = {
        "data": [
            {
                "id": "base_pool1",
                "attributes": {
                    "address": "pool1",
                    "reserve_in_usd": "1000",
                    "base_token_price_usd": "0.5",
                    "fee_bps": 30,
                },
                "relationships": {"dex": {"data": {"id": "uniswap-v3-base"}}},
            },
            {
                "id": "solana_pool2",
                "attributes": {
                    "address": "pool2",
                    "reserve_in_usd": "2000",
                    "base_token_price_usd": "0.5",
                },
                "relationships": {"dex": {"data": {"id": "raydium"}}},
            },
        ]
    }
    pools = parse_pools(payload, chain="base", network="base")
    by_addr = {p.address: p for p in pools}
    assert by_addr["pool1"].fee_bps == 30
    assert by_addr["pool1"].pool_type == "clmm"
    # No fee field in payload -> unknown, never guessed.
    assert by_addr["pool2"].fee_bps is None
    # Ambiguous DEX product (raydium AMM + CLMM) -> unknown type.
    assert by_addr["pool2"].pool_type is None
