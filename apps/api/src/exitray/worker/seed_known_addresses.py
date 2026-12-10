"""Seed known_addresses (Minggu 1).

Only addresses we are confident about are seeded. CEX hot wallets and DEX
vaults are intentionally NOT hardcoded from memory — add them after
verification against provider/on-chain data (see docs/data-model.md).

Run:  python -m exitray.worker.seed_known_addresses
Env:  DATABASE_URL (postgresql+asyncpg://...)
"""

from __future__ import annotations

import asyncio
import os

import asyncpg

from exitray.worker.snapshot_writer import to_asyncpg_dsn

TABLE_SQL = """
CREATE TABLE IF NOT EXISTS known_addresses (
    address     TEXT PRIMARY KEY,
    category    TEXT NOT NULL CHECK (category IN ('lp_vault','burn','cex_hot','locker','program','dex')),
    label       TEXT,
    source      TEXT,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

# (address, category, label, source)
SEED_ROWS: tuple[tuple[str, str, str, str], ...] = (
    (
        "1nc1nerator111111111111111111111111111111111",
        "burn",
        "Solana incinerator (burn)",
        "seed-v1",
    ),
    (
        "11111111111111111111111111111111",
        "program",
        "System Program",
        "seed-v1",
    ),
    (
        "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
        "program",
        "Token Program",
        "seed-v1",
    ),
    (
        "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEB",
        "program",
        "Token-2022 Program",
        "seed-v1",
    ),
)


async def seed(conn: asyncpg.Connection) -> int:
    await conn.execute(TABLE_SQL)
    for address, category, label, source in SEED_ROWS:
        await conn.execute(
            """
            INSERT INTO known_addresses (address, category, label, source)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (address) DO UPDATE
                SET category = EXCLUDED.category,
                    label = EXCLUDED.label,
                    source = EXCLUDED.source,
                    updated_at = now()
            """,
            address,
            category,
            label,
            source,
        )
    count = await conn.fetchval("SELECT count(*) FROM known_addresses")
    return int(count)


async def main() -> None:
    dsn = to_asyncpg_dsn(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
        )
    )
    conn = await asyncpg.connect(dsn)
    try:
        count = await seed(conn)
        print(f"known_addresses count={count}")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
