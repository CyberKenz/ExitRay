"""Concentration metrics calculator (Top-N%, ECR, Gini, HHI, Nakamoto)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, getcontext

from exitray.ports.deep import ClassifiedHolder, ConcentrationMetrics

# High precision for financial calculations
getcontext().prec = 50


@dataclass(frozen=True)
class NonLPHolder:
    """Non-LP holder with share calculation."""
    address: str
    amount: Decimal
    ui_amount: Decimal | None
    share: Decimal  # amount / S_nonLP


def _filter_non_lp(holders: list[ClassifiedHolder]) -> list[NonLPHolder]:
    """Filter out LP vaults, burn, CEX; return non-LP holders sorted by amount desc."""
    non_lp = [
        h for h in holders
        if h.classification not in ("lp_vault", "burn", "cex")
    ]
    non_lp.sort(key=lambda h: h.amount, reverse=True)
    total = sum(h.amount for h in non_lp)
    if total == 0:
        return []
    return [
        NonLPHolder(
            address=h.address,
            amount=h.amount,
            ui_amount=h.ui_amount,
            share=h.amount / total,
        )
        for h in non_lp
    ]


def _top_n_pct(non_lp: list[NonLPHolder], n: int) -> Decimal | None:
    if not non_lp:
        return None
    k = min(n, len(non_lp))
    return sum(h.share for h in non_lp[:k]) * Decimal(100)


def _ecr_n(non_lp: list[NonLPHolder], n: int, pool_reserve_base: Decimal | None) -> Decimal | None:
    """ECR_N = (sum top N amounts) / pool_reserve_base."""
    if not non_lp or pool_reserve_base is None or pool_reserve_base == 0:
        return None
    k = min(n, len(non_lp))
    top_n_sum = sum(h.amount for h in non_lp[:k])
    return top_n_sum / pool_reserve_base


def _gini_sample(non_lp: list[NonLPHolder]) -> Decimal | None:
    """Gini coefficient on sample (non-LP holders, max 20)."""
    if not non_lp:
        return None
    n = len(non_lp)
    # Sort ascending for Gini formula
    amounts = sorted(h.amount for h in non_lp)
    sum_amounts = sum(amounts)
    if sum_amounts == 0:
        return Decimal(0)
    # G = (2 * sum(i * y_i)) / (n * sum(y_i)) - (n + 1) / n
    weighted_sum = sum(Decimal(str(i + 1)) * amt for i, amt in enumerate(amounts))
    gini = (Decimal(2) * weighted_sum) / (Decimal(str(n)) * sum_amounts) - (Decimal(str(n + 1)) / Decimal(str(n)))
    return max(Decimal(0), min(Decimal(1), gini))


def _hhi_sample(non_lp: list[NonLPHolder]) -> Decimal | None:
    """HHI on sample (non-LP holders, max 20). HHI = 10000 * sum((share)^2)."""
    if not non_lp:
        return None
    sample_sum = sum(h.amount for h in non_lp)
    if sample_sum == 0:
        return Decimal(0)
    hhi = Decimal(10000) * sum((h.amount / sample_sum) ** 2 for h in non_lp)
    return hhi


def _hhi_supply_lb(non_lp: list[NonLPHolder]) -> Decimal | None:
    """HHI lower bound on full supply (using shares of non-LP)."""
    if not non_lp:
        return None
    # Sum of squared shares of non-LP holders
    hhi = Decimal(10000) * sum(h.share ** 2 for h in non_lp)
    return hhi


def _nakamoto(non_lp: list[NonLPHolder]) -> int | None:
    """Nakamoto coefficient: smallest k where sum shares >= 50%."""
    if not non_lp:
        return None
    cum = Decimal(0)
    for i, h in enumerate(non_lp):
        cum += h.share
        if cum >= Decimal("0.5"):
            return i + 1
    return None  # Top-20 < 50%


def calculate_concentration(
    holders: list[ClassifiedHolder],
    pool_reserve_base: Decimal | None,
    pool_price_usd: Decimal | None,
) -> ConcentrationMetrics:
    """Calculate all concentration metrics from classified holders."""
    non_lp = _filter_non_lp(holders)
    # Limit to top 20 for sample metrics
    sample = non_lp[:20]

    top1 = _top_n_pct(sample, 1)
    top3 = _top_n_pct(sample, 3)
    top5 = _top_n_pct(sample, 5)
    top10 = _top_n_pct(sample, 10)
    top20 = _top_n_pct(sample, 20)
    ecr5 = _ecr_n(sample, 5, pool_reserve_base)
    gini = _gini_sample(sample)
    hhi_s = _hhi_sample(sample)
    hhi_lb = _hhi_supply_lb(non_lp)
    nakamoto = _nakamoto(non_lp)
    non_lp_supply: Decimal | None = None
    if non_lp:
        total = Decimal(0)
        for h in non_lp:
            total += h.amount
        non_lp_supply = total

    return ConcentrationMetrics(
        top1_pct=top1,
        top3_pct=top3,
        top5_pct=top5,
        top10_pct=top10,
        top20_pct=top20,
        ecr5=ecr5,
        gini_sample=gini,
        hhi_sample=hhi_s,
        hhi_supply_lb=hhi_lb,
        nakamoto=nakamoto,
        non_lp_supply=non_lp_supply,
        sample_size=len(sample),
    )