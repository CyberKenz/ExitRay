"""Pool provider port."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class PoolInfo:
    address: str
    dex: str | None = None
    reserve_usd: Decimal | None = None
    price_usd: Decimal | None = None
    created_at: str | None = None
    chain: str = "solana"


class PoolProvider(Protocol):
    async def list_pools(self, address: str, chain: str = "solana") -> list[PoolInfo]:
        """Return pools for an address on a chain, sorted by reserve_usd descending."""
        ...
