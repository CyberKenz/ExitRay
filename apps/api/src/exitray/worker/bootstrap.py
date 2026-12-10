"""Idempotent database bootstrap: base schema plus every SQL migration.

Run inside the API image before first start:
    python -m exitray.worker.bootstrap

Env: DATABASE_URL (postgresql+asyncpg://... or postgresql://...)
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg

from exitray.dsn import to_asyncpg_dsn
from exitray.worker.snapshot_writer import SCHEMA_SQL

MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("*.sql"))


async def apply_schema(dsn: str) -> list[str]:
    """Create the base schema and apply migrations; safe to re-run."""
    conn = await asyncpg.connect(dsn)
    applied: list[str] = []
    try:
        await conn.execute(SCHEMA_SQL)
        for path in migration_files():
            await conn.execute(path.read_text(encoding="utf-8"))
            applied.append(path.name)
    finally:
        await conn.close()
    return applied


def main() -> None:
    dsn = to_asyncpg_dsn(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+asyncpg://exitray:exitray@localhost:5432/exitray",
        )
    )
    applied = asyncio.run(apply_schema(dsn))
    print(f"bootstrap complete: base schema + {', '.join(applied) or 'no migrations'}")


if __name__ == "__main__":
    main()
