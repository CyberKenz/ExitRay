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

from exitray.ports.security import SecurityInfo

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


def parse_report(payload: dict[str, Any]) -> SecurityInfo:
    """Parse full report: authorities live under payload['token']."""
    token = payload.get("token") or {}
    return SecurityInfo(
        mint_authority_present=_authority_present(token, "mintAuthority"),
        freeze_authority_present=_authority_present(token, "freezeAuthority"),
        lp_status="unknown",  # LP lock % comes from summary endpoint
        source="rugcheck",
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
