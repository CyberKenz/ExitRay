"""Drift scheduler — runs deep scans at intervals for watched mints.

Intervals: 1h (hot), 6h (watch), 24h (cold).
Stores results in drift_snapshots table for delta comparison.

Run once:   python -m exitray.worker.drift_scheduler --once
Run loop:   python -m exitray.worker.drift_scheduler
Env: DATABASE_URL, WATCH_MINTS (comma-separated), HELIUS_API_KEY
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os

import asyncpg

from exitray.adapters.geckoterminal import GeckoTerminalPoolProvider
from exitray.adapters.rugcheck import RugCheckSecurityProvider
from exitray.application.deep_scan import DeepScanService
from exitray.config import Settings
from exitray.worker.snapshot_writer import parse_mints, to_asyncpg_dsn


async def run_drift_scan(
    conn: asyncpg.Connection,
    settings: Settings,
    mint: str,
    interval_tag: str,
    config_version: str,
) -> dict[str, object] | None:
    """Run a deep scan and store as drift snapshot."""
    try:
        # Get pool info
        pool_provider = GeckoTerminalPoolProvider(settings)
        pools = await pool_provider.get_pools(mint)
        top_pool = pools[0] if pools else None

        # Get security info
        security_provider = RugCheckSecurityProvider(settings)
        security_result = await security_provider.get_security(mint)

        # Run deep scan
        deep_scan_service = DeepScanService(settings)
        result = await deep_scan_service.run_deep_scan(
            mint=mint,
            device_id=f"drift-scheduler-{interval_tag}",
            top_pool=top_pool,
            security_result=security_result,
        )

        # Calculate risk index
        from exitray.domain.risk import calculate_risk_index
        risk = calculate_risk_index(
            concentration=result.concentration,
            amm=result.cpmm_waterfall,
            cohort=result.launch_cohort,
            security=security_result,
            pool=top_pool,
            config_path=settings.config_path,
        )

        # Store drift snapshot
        await conn.execute(
            """
            INSERT INTO drift_snapshots (
                mint, interval_tag, risk_index, risk_band, confidence,
                price_usd, liquidity_usd, top1_pct, top3_pct, top5_pct,
                top10_pct, top20_pct, gini_sample, hhi_sample, hhi_supply_lb,
                nakamoto, ecr5, cluster_score, components, penalties,
                config_version, model_version, modules, provider_status
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15,
                $16, $17, $18, $19, $20, $21, $22, $23, $24
            )
            """,
            mint,
            interval_tag,
            int(risk.risk_index) if risk.risk_index is not None else None,
            risk.band,
            float(risk.confidence) if risk.confidence is not None else None,
            str(top_pool.reserve_usd) if top_pool and top_pool.reserve_usd else None,
            str(top_pool.reserve_usd) if top_pool and top_pool.reserve_usd else None,
            str(result.concentration.top1_pct) if result.concentration.top1_pct else None,
            str(result.concentration.top3_pct) if result.concentration.top3_pct else None,
            str(result.concentration.top5_pct) if result.concentration.top5_pct else None,
            str(result.concentration.top10_pct) if result.concentration.top10_pct else None,
            str(result.concentration.top20_pct) if result.concentration.top20_pct else None,
            str(result.concentration.gini_sample) if result.concentration.gini_sample else None,
            str(result.concentration.hhi_sample) if result.concentration.hhi_sample else None,
            str(result.concentration.hhi_supply_lb) if result.concentration.hhi_supply_lb else None,
            result.concentration.nakamoto,
            str(result.concentration.ecr5) if result.concentration.ecr5 else None,
            str(result.launch_cohort.cluster_score) if result.launch_cohort and result.launch_cohort.cluster_score else None,
            str([{"name": c.name, "score": str(c.score) if c.score else None, "weight": str(c.weight), "weighted_score": str(c.weighted_score) if c.weighted_score else None, "reason": c.reason} for c in risk.components]),
            str([{"reason": p.reason, "penalty": str(p.penalty)} for p in risk.penalties]),
            config_version,
            "1.0",
            str({"pool": "ok" if top_pool else "unknown", "security": "ok" if security_result else "unknown", "holders": "ok", "concentration": "ok", "amm": "ok", "cohort": "ok"}),
            str({"helius": "ok", "geckoterminal": "ok" if top_pool else "unknown", "rugcheck": "ok" if security_result else "unknown"}),
        )

        return {
            "mint": mint,
            "interval": interval_tag,
            "risk_index": risk.risk_index,
            "risk_band": risk.band,
            "confidence": risk.confidence,
        }

    except Exception:  # worker boundary: log and skip this mint
        logging.getLogger(__name__).exception(
            "drift scan failed mint=%s interval=%s", mint, interval_tag
        )
        return None


async def run_interval(
    conn: asyncpg.Connection,
    settings: Settings,
    mints: list[str],
    interval_tag: str,
    config_version: str,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for mint in mints:
        result = await run_drift_scan(conn, settings, mint, interval_tag, config_version)
        if result:
            counts[mint] = 1
    return counts


async def main() -> None:
    parser = argparse.ArgumentParser(description="ExitRay drift scheduler")
    parser.add_argument("--once", action="store_true", help="Run one pass and exit")
    parser.add_argument("--interval", choices=["1h", "6h", "24h", "all"], default="all", help="Which interval to run")
    args = parser.parse_args()

    dsn = to_asyncpg_dsn(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
        )
    )
    mints = parse_mints(os.environ.get("WATCH_MINTS", ""))
    config_version = os.environ.get("CONFIG_VERSION", "risk-2026.12.1")

    if not mints:
        print("No WATCH_MINTS configured", flush=True)
        return

    settings = Settings.from_env()

    intervals = ["1h", "6h", "24h"] if args.interval == "all" else [args.interval]
    interval_seconds = {"1h": 3600, "6h": 21600, "24h": 86400}

    conn = await asyncpg.connect(dsn)
    try:
        while True:
            for interval in intervals:
                counts = await run_interval(conn, settings, mints, interval, config_version)
                for mint, count in counts.items():
                    print(f"drift_snapshot mint={mint} interval={interval} count={count}", flush=True)
            if args.once:
                break
            # Sleep for the shortest interval
            min_interval = min(intervals, key=lambda x: interval_seconds[x])
            await asyncio.sleep(interval_seconds[min_interval])
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
