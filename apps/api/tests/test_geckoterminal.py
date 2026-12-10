from decimal import Decimal

from exitray.adapters.geckoterminal import parse_pools

# Shape verified against real GeckoTerminal response (2026-12-07), trimmed.
FIXTURE = {
    "data": [
        {
            "id": "solana_pool-small",
            "type": "pool",
            "attributes": {
                "address": "pool-small",
                "reserve_in_usd": "100.5",
                "base_token_price_usd": "0.004",
                "pool_created_at": "2026-12-05T09:12:00Z",
            },
            "relationships": {"dex": {"data": {"id": "raydium", "type": "dex"}}},
        },
        {
            "id": "solana_pool-big",
            "type": "pool",
            "attributes": {
                "address": "pool-big",
                "reserve_in_usd": "1200000",
                "base_token_price_usd": "0.0041",
                "pool_created_at": "2026-12-06T09:12:00Z",
            },
            "relationships": {"dex": {"data": {"id": "pumpswap", "type": "dex"}}},
        },
        {"attributes": {"reserve_in_usd": "999"}},  # no address -> skipped
        {"id": "solana_pool-nodata", "attributes": {}},  # missing fields -> None
    ]
}


def test_parse_pools_sorted_desc() -> None:
    pools = parse_pools(FIXTURE)
    assert [p.address for p in pools] == ["pool-big", "pool-small", "pool-nodata"]
    assert pools[0].reserve_usd == Decimal(1200000)
    assert pools[0].dex == "pumpswap"


def test_parse_pools_missing_fields_become_none() -> None:
    pools = parse_pools(FIXTURE)
    nodata = pools[-1]
    assert nodata.address == "pool-nodata"  # solana_ prefix stripped
    assert nodata.reserve_usd is None
    assert nodata.price_usd is None


def test_parse_pools_empty() -> None:
    assert parse_pools({}) == []
    assert parse_pools({"data": []}) == []
