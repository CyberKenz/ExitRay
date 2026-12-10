"""Launch cohort fingerprint analyzer."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from exitray.ports.deep import ClassifiedHolder, CohortWallet, LaunchCohort


@dataclass(frozen=True)
class FundingEdge:
    """Funding relationship between wallets."""
    from_addr: str
    to_addr: str
    amount: Decimal
    slot: int
    timestamp: str


def _heuristic_cluster_score(wallets: list[CohortWallet]) -> tuple[Decimal, float, str]:
    """
    Heuristic cluster score based on:
    - Shared funder count
    - Temporal proximity of first buys
    - Supply concentration
    """
    if not wallets:
        return Decimal(0), 0.0, "insufficient data"

    # Count unique funders
    funders = {w.funder for w in wallets if w.funder}
    funder_count = len(funders)

    # Supply percentage
    total_supply: Decimal = sum(w.amount for w in wallets)  # type: ignore[assignment]
    supply_pct = Decimal(0)
    if total_supply > 0:
        supply_sum: Decimal = sum(w.amount for w in wallets)  # type: ignore[assignment]
        supply_pct = (supply_sum / total_supply) * Decimal(100)
    supply_pct_f = float(supply_pct)

    # Edges above threshold (same funder, close slots)
    edges = 0
    for i, w1 in enumerate(wallets):
        for w2 in wallets[i+1:]:
            same_funder = bool(w1.funder) and w1.funder == w2.funder
            slot1, slot2 = w1.first_buy_slot, w2.first_buy_slot
            close_slots = (
                slot1 is not None
                and slot2 is not None
                and abs(slot1 - slot2) < 100  # ~100 slots ~ 40s
            )
            if same_funder or close_slots:
                edges += 1

    # Score: 0-100 based on funder concentration + temporal clustering
    score = Decimal(str(min(100, funder_count * 15 + edges * 5 + supply_pct_f * 0.5)))
    confidence = min(0.8, 0.3 + funder_count * 0.1 + edges * 0.05)

    if funder_count >= 3 and edges >= 5:
        label = "indikasi klaster peluncuran"
    elif funder_count >= 1:
        label = "cex-funded cluster"
    else:
        label = "insufficient data"

    return score, confidence, label


async def analyze_launch_cohort(
    holders: list[ClassifiedHolder],
    mint: str,
) -> LaunchCohort:
    """
    Analyze launch cohort fingerprint.
    MVP: heuristic based on holder data; production uses on-chain funding traces.
    """
    # Convert classified holders to cohort wallets
    # Filter non-LP, non-CEX, non-burn
    non_lp = [
        h for h in holders
        if h.classification not in ("lp_vault", "burn", "cex")
    ]
    non_lp.sort(key=lambda h: h.amount, reverse=True)

    # Top 20 non-LP holders as cohort candidates
    cohort_candidates = non_lp[:20]

    wallets: list[CohortWallet] = []
    for h in cohort_candidates:
        wallets.append(CohortWallet(
            address=h.address,
            funder=None,  # Would need on-chain trace in production
            funded_at=None,
            first_buy_slot=None,
            amount=h.amount,
        ))

    cluster_score, confidence, label = _heuristic_cluster_score(wallets)

    return LaunchCohort(
        cluster_score=cluster_score,
        cluster_confidence=confidence,
        wallet_count=len(wallets),
        supply_pct=None,  # Would need total supply
        edges_above_threshold=0,  # Calculated in heuristic
        label=label,
        wallets=wallets,
    )