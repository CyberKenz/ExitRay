"""H-01: deep scan must never guess fee, pool type, or reserves."""

from decimal import Decimal

from exitray.adapters.geckoterminal import parse_pools
from exitray.application.deep_scan import (
    _pool_type,
    _reserve_base,
    _unknown_waterfall,
)
from exitray.ports.pool import PoolInfo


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
