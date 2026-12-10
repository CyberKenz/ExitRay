"""GeckoTerminal adapter (multi-chain, ADR-0007).

Verified against real responses (2026-12-07 Solana; 2026-12-09 Base/BSC):
GET /networks/{network}/tokens/{address}/pools -> {"data": [...]}
Item: id="{network}_<address>", attributes.address=<address>,
attributes.reserve_in_usd, attributes.base_token_price_usd,
attributes.pool_created_at; dex via relationships.dex.data.id.
Parser stays defensive: missing fields become None (UNKNOWN upstream).
"""

from __future__ import annotations

import asyncio
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from exitray.adapters.resilience import CircuitBreaker, parse_retry_after
from exitray.ports.pool import PoolInfo

BASE_URL = "https://api.geckoterminal.com/api/v2"


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _strip_network_prefix(value: str, network: str = "solana") -> str:
    return value.removeprefix(f"{network}_")


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(Decimal(str(value)))
    except (InvalidOperation, ValueError):
        return None


# Only unambiguous DEX product ids map to a pool type; everything else
# stays unknown (None) instead of being guessed. Fee is read from the
# payload when present (verified GT fixtures carry no fee field -> None).
_DEX_POOL_TYPE_PREFIXES: tuple[tuple[str, str], ...] = (
    ("uniswap-v3", "clmm"),
    ("orca-whirlpool", "clmm"),
    ("meteora-dlmm", "dlmm"),
)


def _pool_type_from_dex(dex: str | None) -> str | None:
    if not dex:
        return None
    for prefix, pool_type in _DEX_POOL_TYPE_PREFIXES:
        if dex.startswith(prefix):
            return pool_type
    return None


def parse_pools(
    payload: dict[str, Any], chain: str = "solana", network: str = "solana"
) -> list[PoolInfo]:
    """Parse GeckoTerminal pools payload. Sorted by reserve_usd descending."""
    items = payload.get("data") or []
    pools: list[PoolInfo] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        raw_address = attrs.get("address") or item.get("id")
        if not raw_address:
            continue
        dex = attrs.get("dex_id")
        if not dex:
            rel = (item.get("relationships") or {}).get("dex") or {}
            dex = ((rel.get("data") or {}).get("id"))
        pools.append(
            PoolInfo(
                address=_strip_network_prefix(str(raw_address), network),
                dex=dex,
                reserve_usd=_decimal_or_none(attrs.get("reserve_in_usd")),
                price_usd=_decimal_or_none(attrs.get("base_token_price_usd")),
                created_at=attrs.get("pool_created_at"),
                chain=chain,
                fee_bps=_int_or_none(attrs.get("fee_bps", attrs.get("fee"))),
                pool_type=_pool_type_from_dex(dex),
            )
        )
    pools.sort(key=lambda p: p.reserve_usd or Decimal(0), reverse=True)
    return pools


class GeckoTerminalPoolProvider:
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        networks: dict[str, str] | None = None,
        breaker: CircuitBreaker | None = None,
    ) -> None:
        self._client = client or httpx.AsyncClient(base_url=BASE_URL, timeout=10.0)
        # registry chain id -> GeckoTerminal network slug
        self._networks = networks or {"solana": "solana"}
        self._breaker = breaker or CircuitBreaker()

    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        network = self._networks.get(chain)
        if network is None:
            return []
        self._breaker.check()
        url = f"/networks/{network}/tokens/{address}/pools"
        try:
            resp = await self._client.get(url)
            if resp.status_code == 429:
                # Free-tier rate limit (ADR-0008): honor Retry-After (cap 10s),
                # one backoff retry, then surface the failure.
                wait = parse_retry_after(resp.headers) or 2.0
                await asyncio.sleep(min(wait, 10.0))
                resp = await self._client.get(url)
            if resp.status_code == 404:
                # Token not on this network: empty result, NOT a provider
                # failure (auto-detect relies on this distinction).
                self._breaker.record_success()
                return []
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            retry_after = None
            if isinstance(exc, httpx.HTTPStatusError):
                retry_after = parse_retry_after(exc.response.headers)
            self._breaker.record_failure(retry_after)
            raise
        self._breaker.record_success()
        return parse_pools(resp.json(), chain=chain, network=network)
