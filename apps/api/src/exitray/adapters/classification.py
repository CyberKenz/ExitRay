"""Address classification (CEX, LP vault, burn, creator, deployer, unknown)."""

from __future__ import annotations

from decimal import Decimal

from exitray.adapters.helius import HeliusDeepScanAdapter
from exitray.config import load_risk_config
from exitray.ports.deep import AccountInfo, ClassificationProvider, ClassifiedHolder, HolderInfo

# Known address registry (loaded from config/known_addresses.yaml in production)
# For MVP, hardcoded minimal set; production loads from DB seeded by snapshot writer.
CEX_HOT_WALLETS: set[str] = {
    # Binance
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUuXqyS",
    "8888888888888888888888888888888888888888888888888888888888888888",
    # Coinbase
    "CoinbaseWallet111111111111111111111111111111111111111111111111111111",
    # Kraken
    "KrakenWallet111111111111111111111111111111111111111111111111111111111111",
    # Bybit
    "BybitWallet111111111111111111111111111111111111111111111111111111111111111",
    # OKX
    "OKXWallet11111111111111111111111111111111111111111111111111111111111111111",
    # KuCoin
    "KuCoinWallet11111111111111111111111111111111111111111111111111111111111111111",
    # Huobi/HTX
    "HuobiWallet111111111111111111111111111111111111111111111111111111111111111111",
    # Gate.io
    "GateWallet1111111111111111111111111111111111111111111111111111111111111111111",
    # MEXC
    "MEXCWallet1111111111111111111111111111111111111111111111111111111111111111111",
    # Crypto.com
    "CryptoComWallet111111111111111111111111111111111111111111111111111111111111111111",
}

LP_VAULTS: set[str] = {
    # Raydium AMM v4
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8",
    # Orca Whirlpool
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
    # Meteora DLMM
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo",
}

BURN_ADDRESSES: set[str] = {
    "11111111111111111111111111111111",  # System program (burn)
    "So11111111111111111111111111111111111111112",  # Wrapped SOL (often used as burn proxy)
}


def _is_cex(address: str) -> bool:
    return address in CEX_HOT_WALLETS


def _is_lp_vault(address: str) -> bool:
    return address in LP_VAULTS


def _is_burn(address: str) -> bool:
    return address in BURN_ADDRESSES


def _classify_by_owner(account: AccountInfo) -> tuple[str, float]:
    """Heuristic classification by account owner program."""
    owner = account.owner
    # Token program = regular token account (unknown holder)
    if owner == "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA":
        return "unknown", 0.3
    # Associated token account program
    if owner == "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL":
        return "unknown", 0.3
    # Raydium AMM v4
    if owner == "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8":
        return "lp_vault", 0.9
    # Orca Whirlpool
    if owner == "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc":
        return "lp_vault", 0.9
    # Meteora DLMM
    if owner == "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo":
        return "lp_vault", 0.9
    # Serum DEX
    if owner == "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin":
        return "unknown", 0.3
    # Pump.fun bonding curve
    if owner == "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P":
        return "bonding_curve", 0.8
    # System program (burn)
    if owner == "11111111111111111111111111111111":
        return "burn", 0.95
    return "unknown", 0.2


class ClassificationAdapter(ClassificationProvider):
    """Classify addresses using registry + owner heuristics."""

    def __init__(self, helius: HeliusDeepScanAdapter | None = None) -> None:
        self._helius = helius
        self._config = load_risk_config("config/risk.yaml")

    async def classify_addresses(self, accounts: list[AccountInfo]) -> list[ClassifiedHolder]:
        """Classify each address using registry + heuristics."""
        results: list[ClassifiedHolder] = []
        for acc in accounts:
            classification, confidence = _classify_by_owner(acc)
            source = "heuristic"

            # Registry overrides
            if _is_cex(acc.address):
                classification = "cex"
                confidence = 0.95
                source = "registry"
            elif _is_lp_vault(acc.address):
                classification = "lp_vault"
                confidence = 0.95
                source = "registry"
            elif _is_burn(acc.address):
                classification = "burn"
                confidence = 0.99
                source = "registry"

            # Amount is not available here; will be merged later
            results.append(
                ClassifiedHolder(
                    address=acc.address,
                    amount=Decimal(0),
                    ui_amount=None,
                    classification=classification,
                    confidence=confidence,
                    source=source,
                )
            )
        return results


def merge_amounts(
    holders: list[HolderInfo],
    classified: list[ClassifiedHolder],
) -> list[ClassifiedHolder]:
    """Merge raw amounts from HolderInfo into ClassifiedHolder."""
    amount_map = {h.address: h for h in holders}
    merged: list[ClassifiedHolder] = []
    for c in classified:
        h = amount_map.get(c.address)
        if h:
            merged.append(
                ClassifiedHolder(
                    address=c.address,
                    amount=h.amount,
                    ui_amount=h.ui_amount,
                    classification=c.classification,
                    confidence=c.confidence,
                    source=c.source,
                )
            )
        else:
            merged.append(c)
    return merged