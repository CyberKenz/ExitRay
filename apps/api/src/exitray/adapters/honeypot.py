"""Honeypot.is adapter (EVM security fallback, ADR-0008/F-07).

Verified against live responses (2026-12-09, Base DEGEN + BSC BabyDoge):
GET https://api.honeypot.is/v2/IsHoneypot?address={addr}&chainID={id}
Free public API, no key required. Response: honeypotResult.isHoneypot (bool),
simulationResult.buyTax/sellTax (numbers), contractCode.isProxy (bool).

Tax scale is not stated in the docs: values > 1 are treated as percent
(10 -> 0.10), values <= 1 as fraction. This assumption is documented here
and in docs/chains.md; GoPlus remains the primary tax source where available.
Only chains verified live (1, 56, 8453) are queried; others return UNKNOWN.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from exitray.adapters.resilience import CircuitBreaker, parse_retry_after
from exitray.ports.security import SecurityInfo

BASE_URL = "https://api.honeypot.is/v2"
VERIFIED_CHAIN_IDS = {"ethereum": "1", "bsc": "56", "base": "8453"}


def _tax_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
    except InvalidOperation:
        return None
    return dec / Decimal(100) if dec > 1 else dec


def _bool_or_none(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def parse_honeypot(payload: dict[str, Any], address: str, chain: str) -> SecurityInfo:
    """Parse Honeypot.is payload; malformed/missing sections stay UNKNOWN."""
    honeypot_result = payload.get("honeypotResult") or {}
    simulation = payload.get("simulationResult") or {}
    contract_code = payload.get("contractCode") or {}
    return SecurityInfo(
        source="honeypot.is",
        chain=chain,
        is_honeypot=_bool_or_none(honeypot_result.get("isHoneypot")),
        buy_tax=_tax_or_none(simulation.get("buyTax")),
        sell_tax=_tax_or_none(simulation.get("sellTax")),
        is_proxy=_bool_or_none(contract_code.get("isProxy")),
    )


class HoneypotSecurityProvider:
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        breaker: CircuitBreaker | None = None,
    ) -> None:
        self._client = client or httpx.AsyncClient(base_url=BASE_URL, timeout=15.0)
        self._breaker = breaker or CircuitBreaker()

    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        chain_id = VERIFIED_CHAIN_IDS.get(chain)
        if chain_id is None:
            return SecurityInfo(chain=chain, source="honeypot.is")
        self._breaker.check()
        try:
            resp = await self._client.get(
                "/IsHoneypot", params={"address": address, "chainID": chain_id}
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            retry_after = None
            if isinstance(exc, httpx.HTTPStatusError):
                retry_after = parse_retry_after(exc.response.headers)
            self._breaker.record_failure(retry_after)
            raise
        self._breaker.record_success()
        return parse_honeypot(resp.json(), address, chain)
