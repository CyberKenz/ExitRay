"""H-04: domain coverage for amm, concentration, cohort modules.

Happy paths, edge cases, empty data, and Decimal precision. These tests
pin current behavior; where a heuristic is crude (cohort supply_pct),
the test documents it rather than silently blessing it.
"""

from decimal import Decimal

import pytest

from exitray.domain.amm import PoolState, _simulate_sell, simulate_cpmm_waterfall
from exitray.domain.cohort import _heuristic_cluster_score, analyze_launch_cohort
from exitray.domain.concentration import (
    NonLPHolder,
    _nakamoto,
    calculate_concentration,
)
from exitray.ports.deep import ClassifiedHolder, CohortWallet


def _holder(address: str, amount: str, classification: str = "unknown") -> ClassifiedHolder:
    return ClassifiedHolder(
        address=address,
        amount=Decimal(amount),
        ui_amount=Decimal(amount),
        classification=classification,
        confidence=0.9,
        source="test",
    )


# --- amm.py -----------------------------------------------------------------


def test_waterfall_happy_path_cpmm() -> None:
    holders = [_holder("a", "100"), _holder("b", "50"), _holder("c", "25")]
    wf = simulate_cpmm_waterfall(
        holders, Decimal(1000), Decimal(1000), 25, Decimal(1), pool_type="cpmm"
    )
    assert len(wf.points) == 51
    assert wf.top1_impact_pct is not None and wf.top1_impact_pct < 0
    assert wf.top3_impact_pct is not None and wf.top3_impact_pct < wf.top1_impact_pct
    assert wf.confidence == 0.85
    assert wf.label is None
    assert wf.saturated is False


def test_waterfall_no_data_empty_and_zero_reserve() -> None:
    wf = simulate_cpmm_waterfall([], Decimal(1000), Decimal(1000), 25, Decimal(1))
    assert wf.points == []
    assert wf.top1_impact_pct is None
    assert wf.confidence == 0.0
    assert wf.label == "no data"

    wf_zero = simulate_cpmm_waterfall(
        [_holder("a", "10")], Decimal(0), Decimal(1000), 25, Decimal(1)
    )
    assert wf_zero.points == []
    assert wf_zero.top3_impact_pct is None


def test_waterfall_filters_lp_burn_cex() -> None:
    holders = [
        _holder("lp", "500", "lp_vault"),
        _holder("burn", "500", "burn"),
        _holder("cex", "500", "cex"),
    ]
    wf = simulate_cpmm_waterfall(
        holders, Decimal(1000), Decimal(1000), 25, Decimal(1), pool_type="cpmm"
    )
    assert wf.points == []
    assert wf.label == "no data"


def test_waterfall_clmm_lower_bound_and_unknown_type() -> None:
    holders = [_holder("a", "100")]
    clmm = simulate_cpmm_waterfall(
        holders, Decimal(1000), Decimal(1000), 25, Decimal(1), pool_type="clmm"
    )
    assert clmm.confidence == 0.55
    assert clmm.label == "lower-bound (CLMM/DLMM)"

    unknown = simulate_cpmm_waterfall(
        holders, Decimal(1000), Decimal(1000), 25, Decimal(1), pool_type="unknown"
    )
    assert unknown.confidence == 0.0
    assert unknown.label == "unknown pool type"


def test_waterfall_saturates_on_huge_holder() -> None:
    holders = [_holder("whale", "5000")]
    wf = simulate_cpmm_waterfall(
        holders, Decimal(1000), Decimal(1000), 25, Decimal(1), pool_type="cpmm"
    )
    assert wf.saturated is True
    assert any(p.saturated for p in wf.points)


def test_simulate_sell_edges_and_precision() -> None:
    state = PoolState(x=Decimal(0), y=Decimal(100), fee=Decimal("0.0025"))
    delta_y, _, _, _, saturated = _simulate_sell(state, Decimal(10))
    assert delta_y == 0 and saturated is True

    state = PoolState(x=Decimal(1000), y=Decimal(1000), fee=Decimal(0))
    delta_y, new_price, impact, _, saturated = _simulate_sell(state, Decimal(100))
    assert delta_y > 0
    assert new_price < Decimal(1)
    assert impact < 0
    assert saturated is False

    # Decimal precision: tiny amounts keep full precision, no float drift.
    tiny = PoolState(x=Decimal("0.000000001"), y=Decimal("0.000000001"), fee=Decimal(0))
    delta_y, _, _, _, _ = _simulate_sell(tiny, Decimal("0.0000000001"))
    assert delta_y > 0


# --- concentration.py --------------------------------------------------------


def test_concentration_empty_and_all_lp() -> None:
    empty = calculate_concentration([], Decimal(100), Decimal(1))
    assert empty.top1_pct is None
    assert empty.gini_sample is None
    assert empty.hhi_sample is None
    assert empty.nakamoto is None
    assert empty.non_lp_supply is None
    assert empty.sample_size == 0

    lp_only = calculate_concentration(
        [_holder("lp", "100", "lp_vault")], Decimal(100), Decimal(1)
    )
    assert lp_only.top10_pct is None
    assert lp_only.sample_size == 0


def test_concentration_equal_holders() -> None:
    holders = [_holder(f"h{i}", "25") for i in range(4)]
    m = calculate_concentration(holders, Decimal(200), Decimal(1))
    assert m.top1_pct == Decimal(25)
    assert m.top10_pct == Decimal(100)
    assert m.top20_pct == Decimal(100)
    assert m.gini_sample == Decimal(0)
    assert m.hhi_sample == Decimal(2500)
    assert m.nakamoto == 2
    assert m.ecr5 == Decimal("0.5")
    assert m.non_lp_supply == Decimal(100)
    assert m.sample_size == 4


def test_concentration_single_and_skewed() -> None:
    single = calculate_concentration([_holder("only", "100")], None, None)
    assert single.top1_pct == Decimal(100)
    assert single.gini_sample == Decimal(0)
    assert single.hhi_sample == Decimal(10000)
    assert single.nakamoto == 1
    assert single.ecr5 is None  # no reserve base -> unknown, not 0

    skewed = calculate_concentration(
        [_holder("big", "90"), _holder("small", "10")], Decimal(0), Decimal(1)
    )
    assert skewed.gini_sample == Decimal("0.4")
    assert skewed.ecr5 is None  # zero reserve -> unknown


def test_concentration_zero_amounts_and_sample_cap() -> None:
    zero = calculate_concentration([_holder("z", "0")], Decimal(100), Decimal(1))
    assert zero.top1_pct is None
    assert zero.sample_size == 0

    many = [_holder(f"h{i}", "1") for i in range(25)]
    capped = calculate_concentration(many, None, None)
    assert capped.sample_size == 20
    # Shares are over all 25 non-LP holders; sample top-20 covers 80%.
    assert capped.top20_pct == Decimal(80)


def test_nakamoto_none_when_shares_below_half() -> None:
    # Direct helper check: crafted shares summing below 50% -> None.
    holders = [
        NonLPHolder(address="a", amount=Decimal(10), ui_amount=None, share=Decimal("0.2")),
        NonLPHolder(address="b", amount=Decimal(10), ui_amount=None, share=Decimal("0.2")),
    ]
    assert _nakamoto(holders) is None
    assert _nakamoto([]) is None


# --- cohort.py ---------------------------------------------------------------


def _wallet(address: str, amount: str, funder: str | None = None, slot: int | None = None) -> CohortWallet:
    return CohortWallet(
        address=address, funder=funder, funded_at=None, first_buy_slot=slot, amount=Decimal(amount)
    )


def test_cohort_empty() -> None:
    score, confidence, label = _heuristic_cluster_score([])
    assert score == Decimal(0)
    assert confidence == 0.0
    assert label == "insufficient data"


def test_cohort_no_funder_no_slots() -> None:
    # Current heuristic: supply_pct is always 100 for non-empty wallets,
    # so the score floor is 50 even with no clustering evidence.
    score, confidence, label = _heuristic_cluster_score(
        [_wallet("a", "10"), _wallet("b", "10")]
    )
    assert score == Decimal(50)
    assert confidence == pytest.approx(0.3)
    assert label == "insufficient data"


def test_cohort_shared_funder() -> None:
    wallets = [
        _wallet("a", "10", funder="F1", slot=100),
        _wallet("b", "10", funder="F1", slot=110),
        _wallet("c", "10", funder="F1", slot=120),
    ]
    score, confidence, label = _heuristic_cluster_score(wallets)
    # funder_count=1, edges=3 (all pairs share funder): 15 + 15 + 50 = 80.
    assert score == Decimal(80)
    assert confidence == pytest.approx(0.55)
    assert label == "cex-funded cluster"


def test_cohort_cluster_label() -> None:
    wallets = [
        _wallet("a", "10", funder="F1", slot=100),
        _wallet("b", "10", funder="F1", slot=110),
        _wallet("c", "10", funder="F2", slot=105),
        _wallet("d", "10", funder="F2", slot=115),
        _wallet("e", "10", funder="F3", slot=1000),
    ]
    score, _, label = _heuristic_cluster_score(wallets)
    assert label == "indikasi klaster peluncuran"
    assert score == Decimal(100)  # capped: 45 + 30 + 50 > 100


def test_cohort_zero_amounts() -> None:
    score, _, _ = _heuristic_cluster_score([_wallet("a", "0"), _wallet("b", "0")])
    assert score == Decimal(0)


@pytest.mark.asyncio
async def test_analyze_launch_cohort_filters_and_caps() -> None:
    holders = [_holder(f"h{i}", "10") for i in range(25)]
    holders.append(_holder("lp", "999", "lp_vault"))
    result = await analyze_launch_cohort(holders, "mint1")
    assert result.wallet_count == 20  # capped, LP excluded
    assert result.supply_pct is None
    assert result.edges_above_threshold == 0
    assert result.label == "insufficient data"  # MVP: no funder traces yet
