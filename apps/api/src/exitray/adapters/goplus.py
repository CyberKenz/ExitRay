"""GoPlus Token Security adapter (EVM, ADR-0007/0008).

Verified against real responses (2026-12-09, Base DEGEN + BSC BabyDoge):
GET /api/v1/token_security/{chain_id}?contract_addresses={addr}
-> {"code": 1, "result": {"<lowercase addr>": {...fields}}}
Free tier: 30 calls/minute without token (docs.gopluslabs.io/reference/support).
Optional access token via constructor (env GO_PLUS_ACCESS_TOKEN in api layer);
some fields are only returned with a token. Missing fields stay None (UNKNOWN).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from exitray.adapters.resilience import CircuitBreaker, parse_retry_after
from exitray.ports.security import SecurityInfo

BASE_URL = "https://api.gopluslabs.io/api/v1"

_BLACKHOLE = "0x0000000000000000000000000000000000000000"


def _bool_or_none(value: Any) -> bool | None:
    """GoPlus returns 1/0 as int or string; missing/empty -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return bool(value)
    if isinstance(value, str):
        if value in ("1", "true"):
            return True
        if value in ("0", "false"):
            return False
    return None


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _owner_fields(raw: dict[str, Any]) -> tuple[str | None, bool | None]:
    """owner_address: missing = unknown; "" or blackhole = renounced."""
    if "owner_address" not in raw:
        return None, None
    owner = raw.get("owner_address")
    if owner is None:
        return None, None
    owner_str = str(owner)
    if owner_str == "" or owner_str.lower() == _BLACKHOLE:
        return None, True
    return owner_str, False


def _lp_fields(raw: dict[str, Any]) -> tuple[str, Decimal | None]:
    """Aggregate LP lock from lp_holders (percent + is_locked).

    F-02 guard: UniV3 NFT positions (holders carry NFT_list) without any
    locked_detail do NOT prove unlock state — top-10 alone cannot see locks
    held elsewhere. Only explicit locked_detail evidence (or plain V2-style
    holders without NFT_list) may derive a status; otherwise UNKNOWN.
    Verified against live fixtures 2026-12-09 (DEGEN Base vs BabyDoge BSC).
    """
    holders = raw.get("lp_holders")
    if not isinstance(holders, list) or not holders:
        return "unknown", None
    dict_holders = [h for h in holders if isinstance(h, dict)]
    has_locked_detail = any("locked_detail" in h for h in dict_holders)
    has_nft_list = any("NFT_list" in h for h in dict_holders)
    if has_nft_list and not has_locked_detail:
        return "unknown", None
    locked_pct = Decimal(0)
    seen = False
    for h in holders:
        if not isinstance(h, dict):
            continue
        pct = _decimal_or_none(h.get("percent"))
        if pct is None:
            continue
        seen = True
        if _bool_or_none(h.get("is_locked")):
            locked_pct += pct
    if not seen:
        return "unknown", None
    pct_locked = locked_pct * Decimal(100)
    return ("locked" if pct_locked > 0 else "unlocked"), pct_locked


def parse_token_security(
    payload: dict[str, Any], address: str, chain: str
) -> SecurityInfo:
    """Parse GoPlus token_security payload for one address."""
    result = payload.get("result") or {}
    raw = result.get(address.lower()) if isinstance(result, dict) else None
    if not isinstance(raw, dict):
        return SecurityInfo(chain=chain, source="goplus")
    owner_address, owner_renounced = _owner_fields(raw)
    lp_status, lp_pct_locked = _lp_fields(raw)
    return SecurityInfo(
        lp_status=lp_status,
        lp_pct_locked=lp_pct_locked,
        source="goplus",
        chain=chain,
        owner_address=owner_address,
        owner_renounced=owner_renounced,
        is_proxy=_bool_or_none(raw.get("is_proxy")),
        hidden_owner=_bool_or_none(raw.get("hidden_owner")),
        can_take_back_ownership=_bool_or_none(raw.get("can_take_back_ownership")),
        owner_change_balance=_bool_or_none(raw.get("owner_change_balance")),
        is_mintable=_bool_or_none(raw.get("is_mintable")),
        transfer_pausable=_bool_or_none(raw.get("transfer_pausable")),
        is_blacklisted=_bool_or_none(raw.get("is_blacklisted")),
        is_honeypot=_bool_or_none(raw.get("is_honeypot")),
        buy_tax=_decimal_or_none(raw.get("buy_tax")),
        sell_tax=_decimal_or_none(raw.get("sell_tax")),
        cannot_sell_all=_bool_or_none(raw.get("cannot_sell_all")),
        slippage_modifiable=_bool_or_none(raw.get("slippage_modifiable")),
    )


class GoPlusSecurityProvider:
    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        goplus_chains: dict[str, str] | None = None,
        access_token: str | None = None,
        breaker: CircuitBreaker | None = None,
    ) -> None:
        self._client = client or httpx.AsyncClient(base_url=BASE_URL, timeout=10.0)
        # registry chain id -> GoPlus chain_id string
        self._chains = goplus_chains or {}
        self._access_token = access_token
        self._breaker = breaker or CircuitBreaker()

    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        goplus_chain_id = self._chains.get(chain)
        if goplus_chain_id is None:
            return SecurityInfo(chain=chain, source="goplus")
        headers = (
            {"Authorization": f"Bearer {self._access_token}"}
            if self._access_token
            else None
        )
        self._breaker.check()
        try:
            resp = await self._client.get(
                f"/token_security/{goplus_chain_id}",
                params={"contract_addresses": address},
                headers=headers,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            retry_after = None
            if isinstance(exc, httpx.HTTPStatusError):
                retry_after = parse_retry_after(exc.response.headers)
            self._breaker.record_failure(retry_after)
            raise
        self._breaker.record_success()
        return parse_token_security(resp.json(), address, chain)
