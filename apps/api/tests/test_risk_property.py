"""Property-based tests for risk engine using Hypothesis."""

from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from exitray.domain.risk import _interpolate, calculate_risk_index
from exitray.ports.deep import ConcentrationMetrics, CPMMWaterfall, LaunchCohort
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo


class TestInterpolation:
    @given(st.lists(st.tuples(st.floats(min_value=-100, max_value=100, allow_nan=False, allow_infinity=False), st.floats(min_value=0, max_value=100, allow_nan=False, allow_infinity=False)), min_size=2, max_size=10))
    @settings(max_examples=50)
    def test_interpolate_monotonic(self, points):
        pts = sorted(points, key=lambda p: p[0])
        unique = []
        for x, y in pts:
            if not unique or abs(x - unique[-1][0]) > 1e-10:
                unique.append((x, y))
        if len(unique) < 2:
            return
        for i in range(len(unique) - 1):
            x0, y0 = unique[i]
            x1, y1 = unique[i + 1]
            if abs(x1 - x0) < 1e-10:
                continue
            mid = (x0 + x1) / 2
            result = _interpolate(Decimal(str(mid)), [[x0, y0], [x1, y1]])
            expected = Decimal(str(y0 + (y1 - y0) * (mid - x0) / (x1 - x0)))
            assert abs(result - expected) < Decimal("0.01")


class TestRiskEngineProperties:
    def test_risk_index_bounds(self):
        concentration = ConcentrationMetrics(
            top1_pct=Decimal(10), top3_pct=Decimal(20), top5_pct=Decimal(25),
            top10_pct=Decimal(30), top20_pct=Decimal(35), ecr5=Decimal("0.5"),
            gini_sample=Decimal("0.5"), hhi_sample=Decimal(1000), hhi_supply_lb=Decimal(500),
            nakamoto=5, non_lp_supply=Decimal(1000000), sample_size=20,
        )
        amm = CPMMWaterfall(
            pool_type="cpmm", points=[], top1_impact_pct=Decimal(-10),
            top3_impact_pct=Decimal(-25), top5_impact_pct=Decimal(-30),
            top10_impact_pct=Decimal(-35), saturated=False, confidence=0.9, label=None,
        )
        cohort = LaunchCohort(
            cluster_score=Decimal(30), cluster_confidence=0.8, wallet_count=5,
            supply_pct=Decimal(10), edges_above_threshold=3, label="normal", wallets=[],
        )
        security = SecurityInfo(
            mint_authority_present=False, freeze_authority_present=False,
            lp_status="locked", lp_pct_locked=Decimal(100), unlock_at=None, locker=None, source="rugcheck",
        )
        pool = PoolInfo(
            address="test", dex="raydium", reserve_usd=Decimal(100000),
            price_usd=Decimal("0.01"), created_at=None,
        )

        risk = calculate_risk_index(concentration, amm, cohort, security, pool)
        assert risk.risk_index is not None
        assert Decimal(0) <= risk.risk_index <= Decimal(100)

    def test_evidence_strings_present(self):
        concentration = ConcentrationMetrics(
            top1_pct=None, top3_pct=None, top5_pct=None,
            top10_pct=None, top20_pct=None, ecr5=None,
            gini_sample=None, hhi_sample=None, hhi_supply_lb=None,
            nakamoto=None, non_lp_supply=None, sample_size=0,
        )
        amm = None
        cohort = None
        security = SecurityInfo(
            mint_authority_present=None, freeze_authority_present=None,
            lp_status="unknown", lp_pct_locked=Decimal(0), unlock_at=None, locker=None, source="unknown",
        )
        pool = None

        risk = calculate_risk_index(concentration, amm, cohort, security, pool)

        for comp in risk.components:
            if comp.score is None:
                assert comp.reason is not None
                assert len(comp.reason) > 0

        for penalty in risk.penalties:
            assert penalty.reason is not None
            assert len(penalty.reason) > 0
            assert penalty.penalty > Decimal(0)

    @given(
        st.booleans(),
        st.booleans(),
        st.booleans(),
        st.decimals(min_value=Decimal(0), max_value=Decimal(1), allow_nan=False),
        st.decimals(min_value=Decimal(0), max_value=Decimal(1), allow_nan=False),
    )
    @settings(max_examples=60)
    def test_partial_band_invariant(self, has_conc, has_amm, has_cohort, buy_tax, sell_tax):
        # F-01 property: scored weight <50% => band "partial" (never low),
        # index inside [index_min, index_max], everything finite in [0,100].
        concentration = (
            ConcentrationMetrics(
                top1_pct=Decimal(10), top3_pct=Decimal(20), top5_pct=Decimal(25),
                top10_pct=Decimal(30), top20_pct=Decimal(35), ecr5=Decimal("0.5"),
                gini_sample=Decimal("0.5"), hhi_sample=Decimal(1000), hhi_supply_lb=Decimal(500),
                nakamoto=5, non_lp_supply=Decimal(1000000), sample_size=20,
            )
            if has_conc else None
        )
        amm = (
            CPMMWaterfall(
                pool_type="cpmm", points=[], top1_impact_pct=Decimal(-10),
                top3_impact_pct=Decimal(-25), top5_impact_pct=Decimal(-30),
                top10_impact_pct=Decimal(-35), saturated=False, confidence=0.9, label=None,
            )
            if has_amm else None
        )
        cohort = (
            LaunchCohort(
                cluster_score=Decimal(30), cluster_confidence=0.8, wallet_count=5,
                supply_pct=Decimal(10), edges_above_threshold=3, label="normal", wallets=[],
            )
            if has_cohort else None
        )
        security = SecurityInfo(
            chain="base", source="goplus", is_honeypot=False,
            buy_tax=buy_tax, sell_tax=sell_tax, is_mintable=False, lp_status="locked",
        )
        risk = calculate_risk_index(concentration, amm, cohort, security, None, chain_type="EVM")
        assert risk.risk_index is not None
        assert risk.risk_index.is_finite()
        assert Decimal(0) <= risk.risk_index <= Decimal(100)
        total_weight = sum((c.weight for c in risk.components), Decimal(0))
        scored_weight = sum(
            (c.weight for c in risk.components if c.score is not None), Decimal(0)
        )
        if total_weight > 0 and (scored_weight / total_weight) < Decimal("0.5"):
            assert risk.partial is True
            assert risk.band == "partial"
            assert risk.band != "low"
            assert risk.index_min is not None and risk.index_max is not None
            assert risk.index_min <= risk.risk_index <= risk.index_max
        else:
            assert risk.partial is False
            assert risk.band != "partial"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
