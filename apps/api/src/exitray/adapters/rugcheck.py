"""RugCheck adapter.

Verified against real responses (2026-12-07):
- GET /v1/tokens/{id}/report -> token.mintAuthority / token.freezeAuthority
  (string address or null)
- GET /v1/tokens/{id}/report/summary -> lpLockedPct (number, % locked)
Free tier returns cached reports only; unknown tokens may 400/404 ->
caller maps that to UNKNOWN, never to "safe".
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from exitray.ports.security import SecurityInfo, TopHolder

BASE_URL = "https://api.rugcheck.xyz/v1"


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _authority_present(token: dict[str, Any], key: str) -> bool | None:
    if key not in token:
        return None
    return token[key] is not None


def _parse_top_holders(payload: dict[str, Any]) -> tuple[TopHolder, ...]:
    """Parse RugCheck topHolders[] defensively; bad rows are skipped."""
    holders: list[TopHolder] = []
    raw = payload.get("topHolders")
    if not isinstance(raw, list):
        return ()
    for item in raw:
        if not isinstance(item, dict):
            continue
        address = item.get("address")
        amount = _decimal_or_none(item.get("amount"))
        if not isinstance(address, str) or not address or amount is None:
            continue
        decimals = item.get("decimals")
        holders.append(
            TopHolder(
                address=address,
                amount=amount,
                decimals=int(decimals) if isinstance(decimals, int) else 0,
                ui_amount=_decimal_or_none(item.get("uiAmount")),
                pct=_decimal_or_none(item.get("pct")),
                owner=item.get("owner") if isinstance(item.get("owner"), str) else None,
                insider=bool(item.get("insider")),
            )
        )
    return tuple(holders)


def parse_report(payload: dict[str, Any]) -> SecurityInfo:
    """Parse full report: authorities live under payload['token']."""
    token = payload.get("token") or {}
    total = payload.get("totalHolders")
    return SecurityInfo(
        mint_authority_present=_authority_present(token, "mintAuthority"),
        freeze_authority_present=_authority_present(token, "freezeAuthority"),
        lp_status="unknown",  # LP lock % comes from summary endpoint
        source="rugcheck",
        top_holders=_parse_top_holders(payload),
        total_holders=int(total) if isinstance(total, int) else None,
    )


def parse_summary(payload: dict[str, Any]) -> SecurityInfo:
    """Parse summary: lpLockedPct -> lp_pct_locked + coarse lp_status."""
    pct = _decimal_or_none(payload.get("lpLockedPct"))
    if pct is None:
        lp_status = "unknown"
    elif pct > 0:
        lp_status = "locked"  # conservative: pct alone cannot prove burn
    else:
        lp_status = "unlocked"
    return SecurityInfo(lp_status=lp_status, lp_pct_locked=pct, source="rugcheck")


def merge_security(report: SecurityInfo, summary: SecurityInfo) -> SecurityInfo:
    return SecurityInfo(
        mint_authority_present=report.mint_authority_present,
        freeze_authority_present=report.freeze_authority_present,
        lp_status=summary.lp_status,
        lp_pct_locked=summary.lp_pct_locked,
        unlock_at=summary.unlock_at,
        locker=summary.locker,
        source="rugcheck",
        top_holders=report.top_holders,
        total_holders=report.total_holders,
    )


class RugCheckSecurityProvider:
    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(base_url=BASE_URL, timeout=10.0)

    async def get_security(self, mint: str, chain: str = "solana") -> SecurityInfo:
        report_resp = await self._client.get(f"/tokens/{mint}/report")
        report_resp.raise_for_status()
        summary_resp = await self._client.get(f"/tokens/{mint}/report/summary")
        summary_resp.raise_for_status()
        return merge_security(parse_report(report_resp.json()), parse_summary(summary_resp.json()))
