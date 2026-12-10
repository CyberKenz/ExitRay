"""Backtest: run the production risk engine over a 30-scenario matrix.

This is a synthetic scenario matrix, not a replay of historical on-chain
transactions. It exists to pin engine invariants that a bad refactor would
break: weighted-score arithmetic, band boundaries from config/risk.yaml,
confidence penalties and monotonicity of component scores.

Real historical snapshots are still required before claiming a market-accuracy
backtest. This file must not be described as one.
"""

from decimal import Decimal

from exitray.config import load_risk_config
from exitray.domain.risk import calculate_risk_index
from exitray.ports.deep import ConcentrationMetrics, CPMMWaterfall, LaunchCohort
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo


def _concentration(top10_pct: Decimal) -> ConcentrationMetrics:
    return ConcentrationMetrics(
        top1_pct=top10_pct / 4,
        top3_pct=top10_pct / 2,
        top5_pct=top10_pct * Decimal("0.7"),
        top10_pct=top10_pct,
        top20_pct=top10_pct,
        ecr5=top10_pct / 2,
        gini_sample=Decimal("0.5"),
        hhi_sample=Decimal("0.1"),
        hhi_supply_lb=Decimal("0.1"),
        nakamoto=10,
        non_lp_supply=Decimal(1000000),
        sample_size=20,
    )


def _waterfall(top3_impact_pct: Decimal, pool_type: str = "cpmm") -> CPMMWaterfall:
    return CPMMWaterfall(
        pool_type=pool_type,
        points=[],
        top1_impact_pct=top3_impact_pct / 3,
        top3_impact_pct=top3_impact_pct,
        top5_impact_pct=top3_impact_pct * Decimal("1.5"),
        top10_impact_pct=top3_impact_pct * Decimal(2),
        saturated=False,
        confidence=0.9,
    )


def _cohort(cluster_score: Decimal) -> LaunchCohort:
    return LaunchCohort(
        cluster_score=cluster_score,
        cluster_confidence=0.8,
        wallet_count=40,
        supply_pct=cluster_score / 5,
        edges_above_threshold=6,
        label="indikasi klaster peluncuran",
        wallets=[],
    )


def _security(
    mint_authority: bool | None,
    freeze_authority: bool | None,
    lp_status: str,
) -> SecurityInfo:
    return SecurityInfo(
        mint_authority_present=mint_authority,
        freeze_authority_present=freeze_authority,
        lp_status=lp_status,
    )


def _pool() -> PoolInfo:
    return PoolInfo(address="So11111111111111111111111111111111111111112", dex="Raydium")


def _assert_engine_invariants(assessment, cfg: dict) -> None:
    bands = cfg["bands"]
    low_max = Decimal(str(bands.get("low_max", 24)))
    mod_max = Decimal(str(bands.get("moderate_max", 49)))
    elev_max = Decimal(str(bands.get("elevated_max", 74)))

    assert assessment.band in {"low", "moderate", "elevated", "critical", "unknown", "partial"}
    assert Decimal("0.05") <= assessment.confidence <= Decimal("1.0")

    total_weight = sum(
        (c.weight for c in assessment.components if c.score is not None), Decimal(0)
    )
    total_weighted = sum(
        (c.weighted_score for c in assessment.components if c.weighted_score is not None),
        Decimal(0),
    )

    if assessment.risk_index is None:
        # No scored component (drift is unavailable without history):
        # band must be unknown and no component may carry a score.
        assert assessment.band == "unknown"
        assert total_weight == 0
    else:
        assert Decimal(0) <= assessment.risk_index <= Decimal(100)
        if assessment.partial:
            # F-01: <50% scored weight -> band "partial" with honest range.
            assert assessment.band == "partial"
            assert assessment.index_min is not None and assessment.index_max is not None
            assert assessment.index_min <= assessment.risk_index <= assessment.index_max
        else:
            expected_band = (
                "low"
                if assessment.risk_index <= low_max
                else "moderate"
                if assessment.risk_index <= mod_max
                else "elevated"
                if assessment.risk_index <= elev_max
                else "critical"
            )
            assert assessment.band == expected_band, (assessment.risk_index, assessment.band)
        assert total_weight > 0
        assert abs((total_weighted / total_weight) - assessment.risk_index) < Decimal("1e-9")

    for component in assessment.components:
        if component.score is not None:
            assert Decimal(0) <= component.score <= Decimal(100), component.name


def test_backtest_30_transactions():
    """30 scenarios through the real engine; invariants must hold for each."""
    cfg = load_risk_config("config/risk.yaml")

    scenarios: list[dict] = []
    for i in range(30):
        # Vary inputs across the full risk space deterministically.
        top10 = Decimal(10 + i * 3)  # 10 .. 97
        impact = Decimal(2 + (i % 10) * 6)  # 2 .. 56
        cluster = Decimal(10 + (i * 7) % 85)
        style = i % 3
        if style == 0:
            security = _security(False, False, "burned")
        elif style == 1:
            security = _security(True, None, "locked")
        else:
            security = _security(None, None, "unknown")
        scenarios.append(
            {
                "top10": top10,
                "impact": impact,
                "cluster": cluster,
                "security": security,
                "pool_type": "clmm" if i % 7 == 0 else "cpmm",
            }
        )

    assert len(scenarios) == 30

    for case in scenarios:
        assessment = calculate_risk_index(
            concentration=_concentration(case["top10"]),
            amm=_waterfall(case["impact"], case["pool_type"]),
            cohort=_cohort(case["cluster"]),
            security=case["security"],
            pool=_pool(),
            config_path="config/risk.yaml",
        )
        _assert_engine_invariants(assessment, cfg)

    # Concentration score must be monotonic non-decreasing with top10 share.
    scores = []
    for pct in (Decimal(10), Decimal(30), Decimal(60), Decimal(95)):
        assessment = calculate_risk_index(
            concentration=_concentration(pct),
            amm=_waterfall(Decimal(10)),
            cohort=_cohort(Decimal(20)),
            security=_security(False, False, "burned"),
            pool=_pool(),
            config_path="config/risk.yaml",
        )
        concentration = next(c for c in assessment.components if c.name == "concentration")
        assert concentration.score is not None
        scores.append(concentration.score)
    assert scores == sorted(scores), f"concentration not monotonic: {scores}"

    # Missing data must lower confidence, never raise it.
    full = calculate_risk_index(
        concentration=_concentration(Decimal(30)),
        amm=_waterfall(Decimal(10)),
        cohort=_cohort(Decimal(20)),
        security=_security(False, False, "burned"),
        pool=_pool(),
        config_path="config/risk.yaml",
    )
    empty = calculate_risk_index(
        concentration=None,
        amm=None,
        cohort=None,
        security=None,
        pool=None,
        config_path="config/risk.yaml",
    )
    _assert_engine_invariants(empty, cfg)
    assert empty.confidence < full.confidence
    # H-02: with no scored component (drift unavailable), index is None.
    assert empty.risk_index is None
    assert empty.band == "unknown"
    assert any(c.score is None for c in empty.components)

    print("Backtest passed: 30 scenarios through the production risk engine")
