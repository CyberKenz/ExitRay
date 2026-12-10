"""CPMM Waterfall Simulator (matches golden EXMPL)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, getcontext

from exitray.ports.deep import (
    ClassifiedHolder,
    CPMMPoint,
    CPMMWaterfall,
)

# High precision for AMM calculations
getcontext().prec = 50


@dataclass(frozen=True)
class PoolState:
    """CPMM pool state during simulation."""
    x: Decimal  # base reserve
    y: Decimal  # quote reserve
    fee: Decimal  # fee as fraction (e.g., 0.0025 for 25 bps)


def _simulate_sell(
    state: PoolState,
    sell_amount: Decimal,
) -> tuple[Decimal, Decimal, Decimal, Decimal, bool]:
    """
    Simulate selling `sell_amount` base tokens into the pool.
    Returns: (delta_y, new_price, price_impact_pct, avg_execution_impact_pct, saturated)
    """
    x, y, fee = state.x, state.y, state.fee
    if x <= 0 or y <= 0:
        return Decimal(0), Decimal(0), Decimal(0), Decimal(0), True

    # Effective amount after fee
    delta_x_eff = sell_amount * (Decimal(1) - fee)
    # CPMM: x * y = k
    # (x + delta_x_eff) * (y - delta_y) = x * y
    # delta_y = y * delta_x_eff / (x + delta_x_eff)
    delta_y = y * delta_x_eff / (x + delta_x_eff)

    # New reserves
    x_new = x + sell_amount
    y_new = y - delta_y

    if y_new <= 0:
        return Decimal(0), Decimal(0), Decimal(0), Decimal(0), True

    p0 = y / x
    p_new = y_new / x_new
    price_impact = (p_new / p0 - Decimal(1)) * Decimal(100)
    avg_execution_impact = ((delta_y / sell_amount) / p0 - Decimal(1)) * Decimal(100)

    # Saturated if quote reserve drops below 5% or base sold >= reserve
    saturated = (y_new < y * Decimal("0.05")) or (sell_amount >= x)

    return delta_y, p_new, price_impact, avg_execution_impact, saturated


def simulate_cpmm_waterfall(
    holders: list[ClassifiedHolder],
    reserve_base: Decimal,
    reserve_quote: Decimal,
    fee_bps: int,
    price_usd: Decimal | None,
    pool_type: str = "cpmm",
) -> CPMMWaterfall:
    """
    Simulate sequential dump from largest to smallest holder.
    Returns 51-point curve (0% to 100% sell) + summary metrics.
    """
    # Filter non-LP holders (same as concentration)
    non_lp = [
        h for h in holders
        if h.classification not in ("lp_vault", "burn", "cex")
    ]
    non_lp.sort(key=lambda h: h.amount, reverse=True)

    if not non_lp or reserve_base <= 0 or reserve_quote <= 0:
        return CPMMWaterfall(
            pool_type=pool_type,
            points=[],
            top1_impact_pct=None,
            top3_impact_pct=None,
            top5_impact_pct=None,
            top10_impact_pct=None,
            saturated=False,
            confidence=0.0,
            label="no data" if pool_type == "cpmm" else "lower-bound (CLMM/DLMM)",
        )

    fee = Decimal(str(fee_bps)) / Decimal(10000)
    state = PoolState(x=reserve_base, y=reserve_quote, fee=fee)
    p0 = reserve_quote / reserve_base

    # Total sellable amount (sum of non-LP)
    total_sellable = sum(h.amount for h in non_lp)

    points: list[CPMMPoint] = []
    top1_impact = top3_impact = top5_impact = top10_impact = None
    saturated = False

    # Generate 51 points (0% to 100% in 2% steps)
    for i in range(51):
        sell_pct = Decimal(str(i * 2))  # 0, 2, 4, ..., 100
        target_sold = total_sellable * sell_pct / Decimal(100)

        # Simulate selling up to target_sold
        temp_state = PoolState(x=state.x, y=state.y, fee=state.fee)
        sold = Decimal(0)
        last_price = p0
        last_delta_y = Decimal(0)
        point_saturated = False

        for h in non_lp:
            if sold >= target_sold:
                break
            remaining = target_sold - sold
            sell_amt = min(h.amount, remaining)
            delta_y, new_price, _, _, sat = _simulate_sell(temp_state, sell_amt)
            sold += sell_amt
            last_price = new_price
            last_delta_y = delta_y
            temp_state = PoolState(x=temp_state.x + sell_amt, y=temp_state.y - delta_y, fee=fee)
            if sat:
                point_saturated = True
                break

        if sold == 0:
            price_impact = Decimal(0)
            avg_impact = Decimal(0)
        else:
            price_impact = (last_price / p0 - Decimal(1)) * Decimal(100)
            avg_impact = ((last_delta_y / sold) / p0 - Decimal(1)) * Decimal(100)

        remaining_quote = temp_state.y
        points.append(
            CPMMPoint(
                sell_pct=sell_pct,
                price_impact_pct=price_impact,
                avg_execution_impact_pct=avg_impact,
                remaining_quote=remaining_quote,
                saturated=point_saturated,
            )
        )

        if point_saturated:
            saturated = True

    # Calculate Top-N impacts (100% sell of each top holder)
    def _top_n_impact(n: int) -> Decimal | None:
        if n > len(non_lp):
            return None
        temp_state = PoolState(x=state.x, y=state.y, fee=fee)
        sold = Decimal(0)
        for h in non_lp[:n]:
            delta_y, _, _, _, _ = _simulate_sell(temp_state, h.amount)
            sold += h.amount
            temp_state = PoolState(x=temp_state.x + h.amount, y=temp_state.y - delta_y, fee=fee)
        if sold == 0:
            return None
        final_price = temp_state.y / temp_state.x
        return (final_price / p0 - Decimal(1)) * Decimal(100)

    top1_impact = _top_n_impact(1)
    top3_impact = _top_n_impact(3)
    top5_impact = _top_n_impact(5)
    top10_impact = _top_n_impact(10)

    # Confidence & label
    if pool_type == "cpmm":
        confidence = 0.85
        label = None
    elif pool_type in ("clmm", "dlmm"):
        confidence = 0.55
        label = "lower-bound (CLMM/DLMM)"
    else:
        confidence = 0.0
        label = "unknown pool type"

    return CPMMWaterfall(
        pool_type=pool_type,
        points=points,
        top1_impact_pct=top1_impact,
        top3_impact_pct=top3_impact,
        top5_impact_pct=top5_impact,
        top10_impact_pct=top10_impact,
        saturated=saturated,
        confidence=confidence,
        label=label,
    )