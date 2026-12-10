"""Snapshot scheduler — Minggu 1 skeleton.

Periodically writes one light snapshot per watched mint. Real market/holder
data arrives with provider adapters in Minggu 2–3; until then symbol/supply
are placeholders from env/defaults. The scheduling loop itself is the
critical-path piece for Risk Drift (histories must accumulate from day one).

Run once:   python -m exitray.worker.scheduler --once
Run loop:   python -m exitray.worker.scheduler
Env: DATABASE_URL, WATCH_MINTS (comma-separated), SNAPSHOT_INTERVAL_S (default 900)
"""

from __future__ import annotations

import argparse
import asyncio
import os
from decimal import Decimal

import asyncpg

from exitray.worker.snapshot_writer import DEFAULT_TEST_MINT, to_asyncpg_dsn, write_snapshot


def parse_mints(raw: str) -> list[str]:
    """Parse comma-separated mints: trim, drop empties, dedupe preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for part in raw.split(","):
        mint = part.strip()
        if mint and mint not in seen:
            seen.add(mint)
            result.append(mint)
    return result


async def run_once(conn: asyncpg.Connection, mints: list[str], config_version: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for mint in mints:
        counts[mint] = await write_snapshot(
            conn,
            mint=mint,
            symbol="TEST",
            decimals=6,
            supply_raw=Decimal(1000000000),
            config_version=config_version,
        )
    return counts


async def main() -> None:
    parser = argparse.ArgumentParser(description="ExitRay snapshot scheduler")
    parser.add_argument("--once", action="store_true", help="Run one pass and exit")
    args = parser.parse_args()

    dsn = to_asyncpg_dsn(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
        )
    )
    mints = parse_mints(os.environ.get("WATCH_MINTS", DEFAULT_TEST_MINT))
    interval = int(os.environ.get("SNAPSHOT_INTERVAL_S", "900"))
    config_version = os.environ.get("CONFIG_VERSION", "risk-2026.12.1")

    conn = await asyncpg.connect(dsn)
    try:
        while True:
            counts = await run_once(conn, mints, config_version)
            for mint, count in counts.items():
                print(f"snapshot mint={mint} count={count}", flush=True)
            if args.once:
                break
            await asyncio.sleep(interval)
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
