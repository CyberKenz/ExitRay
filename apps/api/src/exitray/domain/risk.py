"""Risk engine calculation (Risk Index, confidence score, band, evidence, penalties)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, getcontext
from typing import Any

from exitray.config import load_risk_config
from exitray.ports.deep import ConcentrationMetrics, CPMMWaterfall, LaunchCohort
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

getcontext().prec = 50


@dataclass(frozen=True)
class RiskComponentScore:
    name: str
    score: Decimal | None
    weight: Decimal
    weighted_score: Decimal | None
    reason: str | None = None


@dataclass(frozen=True)
class ConfidencePenalty:
    reason: str
    penalty: Decimal


@dataclass(frozen=True)
class RiskAssessment:
    risk_index: Decimal | None
    band: str  # "low" | "moderate" | "elevated" | "critical" | "unknown" | "partial"
    confidence: Decimal
    confidence_grade: str  # "high" | "medium" | "low"
    components: list[RiskComponentScore]
    penalties: list[ConfidencePenalty]
    # F-01: when scored components carry <50% of total weight the band is
    # "partial" and the index must be read as the [index_min, index_max]
    # range (unknown components assumed 0 / 100), never a single number.
    partial: bool = False
    index_min: Decimal | None = None
    index_max: Decimal | None = None


def _interpolate(value: Decimal, points: list[list[float | int]]) -> Decimal:
    """Linear interpolation between points [val, score]."""
    if not points:
        return Decimal(0)
    pts = sorted(points, key=lambda p: p[0])
    v = float(value)
    if v <= pts[0][0]:
        return Decimal(str(pts[0][1]))
    if v >= pts[-1][0]:
        return Decimal(str(pts[-1][1]))

    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if x0 <= v <= x1:
            if x0 == x1:
                return Decimal(str(y0))
            slope = (y1 - y0) / (x1 - x0)
            return Decimal(str(y0 + slope * (v - x0)))
    return Decimal(0)


def _evm_security_score(security: SecurityInfo, cfg: dict[str, Any]) -> Decimal | None:
    """EVM security component score (0-100), or None when core fields unknown.

    Honeypot = full score. Taxes interpolated from tax_points (max of
    buy/sell). Owner-power flags add fixed points. None fields add nothing
    (handled by confidence penalty in caller), never counted as safe.
    """
    if (
        security.is_honeypot is None
        and security.buy_tax is None
        and security.sell_tax is None
        and security.is_mintable is None
    ):
        return None
    if security.is_honeypot:
        return Decimal(str(cfg.get("honeypot", 100)))
    score = Decimal(0)
    taxes = [t for t in (security.buy_tax, security.sell_tax) if t is not None]
    if taxes:
        pts = cfg.get("tax_points", [[0, 0], [0.05, 30], [0.15, 60], [0.30, 100]])
        score += _interpolate(max(taxes), pts)
    if security.is_mintable:
        score += Decimal(str(cfg.get("mintable", 25)))
    if security.hidden_owner:
        score += Decimal(str(cfg.get("hidden_owner", 15)))
    if security.can_take_back_ownership:
        score += Decimal(str(cfg.get("can_take_back_ownership", 15)))
    if security.owner_change_balance:
        score += Decimal(str(cfg.get("owner_change_balance", 15)))
    if security.transfer_pausable:
        score += Decimal(str(cfg.get("transfer_pausable", 10)))
    if security.is_blacklisted:
        score += Decimal(str(cfg.get("blacklist", 10)))
    if security.is_proxy and not security.owner_renounced:
        score += Decimal(str(cfg.get("proxy", 10)))
    if security.lp_status == "unlocked":
        score += Decimal(str(cfg.get("lp_unlocked", 30)))
    return min(Decimal(100), score)


def calculate_risk_index(
    concentration: ConcentrationMetrics | None,
    amm: CPMMWaterfall | None,
    cohort: LaunchCohort | None,
    security: SecurityInfo | None,
    pool: PoolInfo | None,
    config_path: str = "config/risk.yaml",
    chain_type: str = "SVM",
) -> RiskAssessment:
    cfg = load_risk_config(config_path)
    weights_cfg = cfg.get("weights", {})
    thresholds = cfg.get("thresholds", {})
    penalties_cfg = cfg.get("confidence_penalties", {})
    bands_cfg = cfg.get("bands", {})

    w_liq = Decimal(str(weights_cfg.get("liquidity_fragility", 0.30)))
    w_conc = Decimal(str(weights_cfg.get("concentration", 0.25)))
    w_cohort = Decimal(str(weights_cfg.get("launch_cohort", 0.20)))
    w_sec = Decimal(str(weights_cfg.get("security", 0.15)))
    w_drift = Decimal(str(weights_cfg.get("drift", 0.10)))

    components: list[RiskComponentScore] = []
    penalties: list[ConfidencePenalty] = []
    confidence = Decimal("1.0")

    # 1. Concentration (top10_pct or ecr5 or gini)
    conc_score: Decimal | None = None
    if concentration and concentration.top10_pct is not None:
        pts = thresholds.get("top10_pct", {}).get("points", [])
        conc_score = _interpolate(concentration.top10_pct, pts)
        components.append(RiskComponentScore("concentration", conc_score, w_conc, conc_score * w_conc))
    else:
        components.append(RiskComponentScore("concentration", None, w_conc, None, "holders unknown"))
        confidence -= Decimal(str(penalties_cfg.get("holders_unknown", 0.25)))
        penalties.append(ConfidencePenalty("holders unknown", Decimal(str(penalties_cfg.get("holders_unknown", 0.25)))))

    # 2. Liquidity Fragility (top3_impact_pct from AMM waterfall)
    liq_score: Decimal | None = None
    if amm and amm.top3_impact_pct is not None:
        pts = thresholds.get("top3_impact_pct", {}).get("points", [])
        liq_score = _interpolate(amm.top3_impact_pct, pts)
        components.append(RiskComponentScore("liquidity_fragility", liq_score, w_liq, liq_score * w_liq))
        if amm.pool_type in ("clmm", "dlmm"):
            confidence -= Decimal(str(penalties_cfg.get("clmm_model", 0.10)))
            penalties.append(ConfidencePenalty("clmm model lower bound", Decimal(str(penalties_cfg.get("clmm_model", 0.10)))))
    else:
        # F-08: no penalty here — missing AMM waterfall is already expressed
        # by the None component; LP-lock uncertainty is penalized once, in
        # the security component (lp_status unknown).
        components.append(RiskComponentScore("liquidity_fragility", None, w_liq, None, "pool or liquidity unknown"))

    # 3. Launch Cohort (cluster_score)
    cohort_score: Decimal | None = None
    if cohort and cohort.cluster_score is not None:
        pts = thresholds.get("cluster_score", {}).get("points", [])
        cohort_score = _interpolate(cohort.cluster_score, pts)
        components.append(RiskComponentScore("launch_cohort", cohort_score, w_cohort, cohort_score * w_cohort))
    else:
        components.append(RiskComponentScore("launch_cohort", None, w_cohort, None, "cohort unknown"))
        confidence -= Decimal(str(penalties_cfg.get("cohort_unknown", 0.10)))
        penalties.append(ConfidencePenalty("cohort unknown", Decimal(str(penalties_cfg.get("cohort_unknown", 0.10)))))

    # 4. Security: SVM = authorities + LP; EVM = honeypot/tax/owner powers (ADR-0007)
    sec_score: Decimal | None = None
    if security and chain_type == "EVM":
        sec_score = _evm_security_score(security, thresholds.get("security_evm", {}))
        if sec_score is None:
            components.append(RiskComponentScore("security", None, w_sec, None, "security unknown"))
            confidence -= Decimal(str(penalties_cfg.get("evm_security_unknown", 0.25)))
            penalties.append(ConfidencePenalty("evm security unknown", Decimal(str(penalties_cfg.get("evm_security_unknown", 0.25)))))
        else:
            components.append(RiskComponentScore("security", sec_score, w_sec, sec_score * w_sec))
            if security.is_honeypot is None:
                confidence -= Decimal(str(penalties_cfg.get("evm_security_unknown", 0.25)))
                penalties.append(ConfidencePenalty("evm security unknown", Decimal(str(penalties_cfg.get("evm_security_unknown", 0.25)))))
            if security.lp_status == "unknown":
                confidence -= Decimal(str(penalties_cfg.get("lp_unknown", 0.15)))
                penalties.append(ConfidencePenalty("lp status unknown", Decimal(str(penalties_cfg.get("lp_unknown", 0.15)))))
    elif security:
        sec_pts = thresholds.get("security", {})
        s_val = Decimal(0)
        if security.mint_authority_present:
            s_val += Decimal(str(sec_pts.get("mint_authority_present", 40)))
        if security.freeze_authority_present:
            s_val += Decimal(str(sec_pts.get("freeze_authority_present", 30)))
        if security.lp_status == "unlocked":
            s_val += Decimal(str(sec_pts.get("lp_unlocked", 30)))
        sec_score = min(Decimal(100), s_val)
        components.append(RiskComponentScore("security", sec_score, w_sec, sec_score * w_sec))
        if security.lp_status == "unknown":
            confidence -= Decimal(str(penalties_cfg.get("lp_unknown", 0.15)))
            penalties.append(ConfidencePenalty("lp status unknown", Decimal(str(penalties_cfg.get("lp_unknown", 0.15)))))
        if security.mint_authority_present is None or security.freeze_authority_present is None:
            confidence -= Decimal(str(penalties_cfg.get("authority_unknown", 0.10)))
            penalties.append(ConfidencePenalty("authority status unknown", Decimal(str(penalties_cfg.get("authority_unknown", 0.10)))))
    else:
        components.append(RiskComponentScore("security", None, w_sec, None, "security unknown"))
        confidence -= Decimal(str(penalties_cfg.get("authority_unknown", 0.10)))
        penalties.append(ConfidencePenalty("security unknown", Decimal(str(penalties_cfg.get("authority_unknown", 0.10)))))

    # 5. Drift (MVP: default moderate 50 if no snapshot history yet, or unknown with penalty)
    drift_score = Decimal(50)  # Neutral baseline for MVP without multi-snapshot history
    components.append(RiskComponentScore("drift", drift_score, w_drift, drift_score * w_drift, "no history (baseline)"))
    confidence -= Decimal(str(penalties_cfg.get("drift_unknown", 0.05)))
    penalties.append(ConfidencePenalty("drift history unknown", Decimal(str(penalties_cfg.get("drift_unknown", 0.05)))))

    # Floor confidence at 0.05
    confidence = max(Decimal("0.05"), confidence)

    # Calculate weighted average over available components
    total_weight = Decimal(0)
    total_weighted_score = Decimal(0)
    for comp in components:
        if comp.score is not None and comp.weighted_score is not None:
            total_weight += comp.weight
            total_weighted_score += comp.weighted_score

    risk_index: Decimal | None = None
    if total_weight > 0:
        risk_index = total_weighted_score / total_weight

    # F-01 partial gate: scored weight < 50% of total -> band "partial" with
    # an honest [min, max] range instead of a single reassuring number.
    total_all_weight = sum((c.weight for c in components), Decimal(0))
    partial = (
        total_all_weight > 0
        and risk_index is not None
        and (total_weight / total_all_weight) < Decimal("0.5")
    )
    index_min: Decimal | None = None
    index_max: Decimal | None = None
    if partial:
        index_min = total_weighted_score / total_all_weight
        index_max = (
            total_weighted_score + (total_all_weight - total_weight) * Decimal(100)
        ) / total_all_weight

    # Band determination
    low_max = bands_cfg.get("low_max", 24)
    mod_max = bands_cfg.get("moderate_max", 49)
    elev_max = bands_cfg.get("elevated_max", 74)

    if risk_index is None:
        band = "unknown"
    elif partial:
        band = "partial"
    elif risk_index <= low_max:
        band = "low"
    elif risk_index <= mod_max:
        band = "moderate"
    elif risk_index <= elev_max:
        band = "elevated"
    else:
        band = "critical"

    # Confidence grade
    if confidence >= Decimal("0.75"):
        conf_grade = "high"
    elif confidence >= Decimal("0.45"):
        conf_grade = "medium"
    else:
        conf_grade = "low"

    return RiskAssessment(
        risk_index=risk_index,
        band=band,
        confidence=confidence,
        confidence_grade=conf_grade,
        components=components,
        penalties=penalties,
        partial=partial,
        index_min=index_min,
        index_max=index_max,
    )
