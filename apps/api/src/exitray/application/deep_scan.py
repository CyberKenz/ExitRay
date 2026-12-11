"""Deep scan orchestration service."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx

from exitray.adapters.classification import ClassificationAdapter, merge_amounts
from exitray.adapters.helius import HeliusDeepScanAdapter
from exitray.application.quota import get_quota_counter
from exitray.config import Settings
from exitray.domain.amm import simulate_cpmm_waterfall
from exitray.domain.cohort import analyze_launch_cohort
from exitray.domain.concentration import calculate_concentration
from exitray.ports.deep import (
    AccountInfo,
    ConcentrationMetrics,
    CPMMWaterfall,
    DeepScanResult,
    HolderInfo,
    LaunchCohort,
)
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo

# Pool types the CPMM waterfall can simulate (clmm/dlmm as lower bound).
_SIMULATABLE_POOL_TYPES = ("cpmm", "clmm", "dlmm")


def _pool_type(pool_info: PoolInfo | None) -> str:
    """Pool type from provider data only; anything else is unknown."""
    if pool_info and pool_info.pool_type in _SIMULATABLE_POOL_TYPES:
        return pool_info.pool_type
    return "unknown"


def _reserve_base(pool_info: PoolInfo | None, pool_type: str) -> Decimal | None:
    """Estimate base reserve for symmetric CPMM pools only.

    reserve_usd ~= 2 * reserve_base * price_usd holds only when both
    sides carry equal USD value. For any other pool type the estimate
    would be fabricated, so the reserve stays unknown (None).
    """
    if pool_type != "cpmm" or pool_info is None:
        return None
    if not pool_info.reserve_usd or not pool_info.price_usd:
        return None
    if pool_info.price_usd <= 0:
        return None
    return pool_info.reserve_usd / (Decimal(2) * pool_info.price_usd)


def _unknown_waterfall(pool_type: str) -> CPMMWaterfall:
    """Waterfall placeholder when fee/type/reserves are unavailable."""
    return CPMMWaterfall(
        pool_type=pool_type,
        points=[],
        top1_impact_pct=None,
        top3_impact_pct=None,
        top5_impact_pct=None,
        top10_impact_pct=None,
        saturated=False,
        confidence=0.0,
        label="unknown: fee, pool type, or reserves unavailable",
    )


def _empty_concentration() -> ConcentrationMetrics:
    """Concentration metrics when holders unavailable."""
    return ConcentrationMetrics(
        top1_pct=None,
        top3_pct=None,
        top5_pct=None,
        top10_pct=None,
        top20_pct=None,
        ecr5=None,
        gini_sample=None,
        hhi_sample=None,
        hhi_supply_lb=None,
        nakamoto=None,
        non_lp_supply=None,
        sample_size=0,
    )


def _empty_cohort() -> LaunchCohort:
    """Cohort placeholder when holders unavailable."""
    return LaunchCohort(
        cluster_score=None,
        cluster_confidence=0.0,
        wallet_count=0,
        supply_pct=None,
        edges_above_threshold=0,
        label="insufficient data: holders unavailable",
        wallets=[],
    )


class DeepScanService:
    """Orchestrates deep scan: holders -> classification -> concentration -> AMM -> cohort."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._quota = get_quota_counter(settings.config_path)

    async def run_deep_scan(
        self,
        mint: str,
        device_id: str,
        pool_info: PoolInfo | None,
        security_info: SecurityInfo | None,
    ) -> DeepScanResult:
        """Execute complete deep scan pipeline with graceful degradation."""
        # Check quota
        allowed, error = self._quota.check_quota(device_id)
        if not allowed:
            raise QuotaExceededError(error)

        holders: list[HolderInfo] = []
        warning: str | None = None
        partial = False

        async with HeliusDeepScanAdapter(self._settings) as helius:
            # 1. Get largest token accounts (may fail for huge-holder tokens,
            # or on every free RPC — proven 2026-12-11, see probe script).
            # Failure here must never fail the scan: fall back to RugCheck
            # topHolders (already fetched for the security section), and
            # only then degrade to holders="unavailable" + partial.
            error_code: str | None = None
            try:
                holders = await helius.get_largest_accounts(mint)
                if not holders:
                    error_code = "RPC_UNAVAILABLE"
                    warning = "Holder data unavailable: no token accounts returned"
                    partial = True
            except httpx.HTTPError as exc:  # RPC unavailable, -32600, etc.
                warning = f"Holder data unavailable: {exc}"
                partial = True
                holders = []
                # Extract error code from exception for downstream propagation
                error_code = "RPC_UNAVAILABLE"
                if "429" in str(exc) or "Too Many Requests" in str(exc):
                    error_code = "QUOTA_EXCEEDED"
                elif "403" in str(exc) or "Forbidden" in str(exc):
                    error_code = "RPC_UNAVAILABLE"
                elif "timeout" in str(exc).lower() or "Timeout" in str(exc):
                    error_code = "TIMEOUT"

            if not holders and security_info is not None and security_info.top_holders:
                holders = [
                    HolderInfo(
                        address=h.address,
                        amount=h.amount,
                        decimals=h.decimals,
                        ui_amount=h.ui_amount,
                    )
                    for h in security_info.top_holders
                ]
                warning = (
                    f"Holder data via RugCheck fallback (RPC: {error_code or 'empty'})"
                )

            # If we have holders, continue full pipeline
            if holders:
                # 2. Get account info for classification. A failure here
                # must not discard the holders we already have: classify
                # with unknown owners (heuristic "unknown") instead.
                addresses = [h.address for h in holders]
                try:
                    accounts = await helius.get_multiple_accounts(addresses)
                except httpx.HTTPError as exc:
                    warning = f"{warning or ''} Classification RPC unavailable: {exc}".strip()
                    partial = True
                    accounts = [
                        AccountInfo(
                            address=a,
                            owner="",
                            lamports=0,
                            data=None,
                            executable=False,
                            rent_epoch=None,
                        )
                        for a in addresses
                    ]

                # 3. Classify addresses
                classifier = ClassificationAdapter(helius)
                classified = await classifier.classify_addresses(accounts)

                # 4. Merge amounts
                classified = merge_amounts(holders, classified)

                # 5. Pool type/fee/reserves from provider data only (H-01):
                # unknown fee or type means no simulation, never a guess.
                pool_type = _pool_type(pool_info)
                fee_bps = pool_info.fee_bps if pool_info else None
                pool_price_usd = pool_info.price_usd if pool_info else None
                pool_reserve_base = _reserve_base(pool_info, pool_type)
                reserve_quote = pool_info.reserve_usd if pool_info else None

                concentration = calculate_concentration(
                    classified,
                    pool_reserve_base,
                    pool_price_usd,
                )

                # 6. Simulate CPMM waterfall only with known fee + reserves.
                # Unknown inputs yield an unknown waterfall; the risk engine
                # then scores liquidity_fragility as None (no fabricated impact).
                if (
                    fee_bps is not None
                    and pool_type in _SIMULATABLE_POOL_TYPES
                    and pool_reserve_base
                    and reserve_quote
                ):
                    cpmm_waterfall = simulate_cpmm_waterfall(
                        classified,
                        pool_reserve_base,
                        reserve_quote,
                        fee_bps,
                        pool_price_usd,
                        pool_type=pool_type,
                    )
                else:
                    cpmm_waterfall = _unknown_waterfall(pool_type)

                # 7. Analyze launch cohort
                launch_cohort = await analyze_launch_cohort(classified, mint)

                # 8. Consume quota
                self._quota.consume(device_id)

                return DeepScanResult(
                    mint=mint,
                    holders=classified,
                    concentration=concentration,
                    cpmm_waterfall=cpmm_waterfall,
                    launch_cohort=launch_cohort,
                    generated_at=datetime.now(UTC).isoformat(),
                    depth="deep",
                    partial=partial,
                    warning=warning,
                    error_code=error_code,
                )

        # Partial path: no holders, return what we have with warning
        pool_type = _pool_type(pool_info)
        cpmm_waterfall = _unknown_waterfall(pool_type)
        concentration = _empty_concentration()
        launch_cohort = _empty_cohort()

        return DeepScanResult(
            mint=mint,
            holders=[],
            concentration=concentration,
            cpmm_waterfall=cpmm_waterfall,
            launch_cohort=launch_cohort,
            generated_at=datetime.now(UTC).isoformat(),
            depth="deep",
            partial=True,
            warning=warning or "Holder data unavailable",
            error_code=error_code,
        )


class QuotaExceededError(Exception):
    """Raised when quota is exceeded."""


class DeepScanError(Exception):
    """Raised when deep scan fails."""