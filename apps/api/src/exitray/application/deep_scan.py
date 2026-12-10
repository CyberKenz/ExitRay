"""Deep scan orchestration service."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from exitray.adapters.classification import ClassificationAdapter, merge_amounts
from exitray.adapters.helius import HeliusDeepScanAdapter
from exitray.application.quota import get_quota_counter
from exitray.config import Settings
from exitray.domain.amm import simulate_cpmm_waterfall
from exitray.domain.cohort import analyze_launch_cohort
from exitray.domain.concentration import calculate_concentration
from exitray.ports.deep import (
    DeepScanResult,
)
from exitray.ports.pool import PoolInfo
from exitray.ports.security import SecurityInfo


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
        """Execute complete deep scan pipeline."""
        # Check quota
        allowed, error = self._quota.check_quota(device_id)
        if not allowed:
            raise QuotaExceededError(error)

        async with HeliusDeepScanAdapter(self._settings) as helius:
            # 1. Get largest token accounts
            holders = await helius.get_largest_accounts(mint)
            if not holders:
                raise DeepScanError("No token accounts found")

            # 2. Get account info for classification
            addresses = [h.address for h in holders]
            accounts = await helius.get_multiple_accounts(addresses)

            # 3. Classify addresses
            classifier = ClassificationAdapter(helius)
            classified = await classifier.classify_addresses(accounts)

            # 4. Merge amounts
            classified = merge_amounts(holders, classified)

            # 5. Calculate concentration metrics
            pool_reserve_base = None
            pool_price_usd = None
            if pool_info and pool_info.reserve_usd and pool_info.price_usd:
                # Estimate base reserve from USD reserve and price
                pool_price_usd = pool_info.price_usd
                # reserve_usd = reserve_base * price_usd + reserve_quote
                # For CPMM, reserve_base * price_usd ≈ reserve_quote (roughly)
                # So reserve_usd ≈ 2 * reserve_base * price_usd
                # reserve_base ≈ reserve_usd / (2 * price_usd)
                if pool_price_usd > 0:
                    pool_reserve_base = pool_info.reserve_usd / (Decimal(2) * pool_price_usd)

            concentration = calculate_concentration(
                classified,
                pool_reserve_base,
                pool_price_usd,
            )

            # 6. Simulate CPMM waterfall
            fee_bps = 25  # Default 0.25%; production reads from pool
            cpmm_waterfall = simulate_cpmm_waterfall(
                classified,
                pool_reserve_base or Decimal(0),
                pool_info.reserve_usd or Decimal(0) if pool_info else Decimal(0),
                fee_bps,
                pool_price_usd,
                pool_type="cpmm",  # Would detect from pool DEX in production
            )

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
            )


class QuotaExceededError(Exception):
    """Raised when quota is exceeded."""


class DeepScanError(Exception):
    """Raised when deep scan fails."""
