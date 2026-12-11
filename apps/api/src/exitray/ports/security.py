"""Security provider port (mint/freeze authority, LP lock)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class TopHolder:
    """One top holder from RugCheck report (free holder source, proven 200).

    Mirrors RugCheck ``topHolders[]``: token-account address, raw amount,
    decimals, UI amount, pct of supply, wallet owner, insider flag.
    """

    address: str
    amount: Decimal
    decimals: int
    ui_amount: Decimal | None = None
    pct: Decimal | None = None
    owner: str | None = None
    insider: bool = False


@dataclass(frozen=True)
class SecurityInfo:
    # Solana fields (RugCheck)
    mint_authority_present: bool | None = None
    freeze_authority_present: bool | None = None
    lp_status: str = "unknown"  # locked|burned|unlocked|unknown
    lp_pct_locked: Decimal | None = None
    unlock_at: str | None = None
    locker: str | None = None
    source: str = "unknown"
    chain: str = "solana"
    # EVM fields (GoPlus/Honeypot.is/RPC); None = unknown, never invented
    owner_address: str | None = None
    owner_renounced: bool | None = None
    is_proxy: bool | None = None
    hidden_owner: bool | None = None
    can_take_back_ownership: bool | None = None
    owner_change_balance: bool | None = None
    is_mintable: bool | None = None
    transfer_pausable: bool | None = None
    is_blacklisted: bool | None = None
    is_honeypot: bool | None = None
    buy_tax: Decimal | None = None  # 0..1 fraction
    sell_tax: Decimal | None = None  # 0..1 fraction
    cannot_sell_all: bool | None = None
    slippage_modifiable: bool | None = None
    # RugCheck holders (free fallback when no RPC supports
    # getTokenLargestAccounts); empty tuple = unknown, never invented.
    top_holders: tuple[TopHolder, ...] = ()
    total_holders: int | None = None


class SecurityProvider(Protocol):
    async def get_security(self, address: str, chain: str = "solana") -> SecurityInfo:
        """Return authority/LP/contract status; unknown fields stay None, never invented."""
        ...
