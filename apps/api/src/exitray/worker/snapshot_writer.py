"""Snapshot writer — Minggu 1 critical path for Risk Drift.

Writes token + snapshot rows to PostgreSQL. Schema here is the bootstrap
subset of docs/data-model.md. Alembic adoption is deferred (launch
hardening 2026-12-10): bootstrap + worker/migrations/*.sql stay
idempotent (IF NOT EXISTS / guarded ALTER) so they are safe on managed
Postgres such as Neon. No destructive operations.
Run:  python -m exitray.worker.snapshot_writer
Env:  DATABASE_URL (postgresql+asyncpg://...), TEST_MINT (optional)
"""

from __future__ import annotations

import asyncio
import os
from decimal import Decimal

import asyncpg

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS tokens (
    mint       TEXT PRIMARY KEY,
    symbol     TEXT,
    name       TEXT,
    decimals   INTEGER NOT NULL,
    supply_raw NUMERIC(78,0) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS snapshots (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mint              TEXT NOT NULL REFERENCES tokens(mint),
    captured_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    depth             TEXT NOT NULL,
    price_usd         NUMERIC(30,10),
    liquidity_usd     NUMERIC(30,2),
    quote_reserve_usd NUMERIC(30,2),
    market_cap_usd    NUMERIC(30,2),
    top1_pct          NUMERIC(10,4),
    top3_pct          NUMERIC(10,4),
    top5_pct          NUMERIC(10,4),
    top10_pct         NUMERIC(10,4),
    top20_pct         NUMERIC(10,4),
    gini_sample       NUMERIC(8,6),
    hhi_sample        NUMERIC(12,4),
    hhi_supply_lb     NUMERIC(12,4),
    nakamoto          INTEGER,
    ecr5              NUMERIC(14,6),
    risk_index        NUMERIC(5,2),
    risk_band         TEXT,
    confidence        NUMERIC(5,4),
    config_version    TEXT NOT NULL,
    model_version     TEXT,
    modules           JSONB NOT NULL DEFAULT '{}',
    provider_status   JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_snapshots_mint_time
    ON snapshots(mint, captured_at DESC);
"""

DEFAULT_TEST_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"  # USDC


from exitray.dsn import to_asyncpg_dsn


async def write_snapshot(
    conn: asyncpg.Connection,
    *,
    mint: str,
    symbol: str,
    decimals: int,
    supply_raw: Decimal,
    config_version: str,
) -> int:
    """Insert token (upsert) + one light snapshot. Returns snapshot count for mint."""
    await conn.execute(SCHEMA_SQL)
    await conn.execute(
        """
        INSERT INTO tokens (mint, symbol, name, decimals, supply_raw)
        VALUES ($1, $2, $3, $4, $5)
        ON CONFLICT (mint) DO UPDATE
            SET symbol = EXCLUDED.symbol, supply_raw = EXCLUDED.supply_raw
        """,
        mint,
        symbol,
        symbol,
        decimals,
        supply_raw,
    )
    await conn.execute(
        """
        INSERT INTO snapshots (mint, depth, config_version, modules)
        VALUES ($1, 'light', $2, '{"pool":"unknown"}'::jsonb)
        """,
        mint,
        config_version,
    )
    count = await conn.fetchval("SELECT count(*) FROM snapshots WHERE mint = $1", mint)
    return int(count)


async def main() -> None:
    dsn = to_asyncpg_dsn(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
        )
    )
    mint = os.environ.get("TEST_MINT", DEFAULT_TEST_MINT)
    conn = await asyncpg.connect(dsn)
    try:
        count = await write_snapshot(
            conn,
            mint=mint,
            symbol="TEST",
            decimals=6,
            supply_raw=Decimal(1000000000),
            config_version="risk-2026.12.1",
        )
        print(f"snapshot_count mint={mint} count={count}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
