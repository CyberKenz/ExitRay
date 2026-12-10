"""Database DSN helpers shared by the API adapter and workers."""

from __future__ import annotations


def to_asyncpg_dsn(database_url: str) -> str:
    """Convert a SQLAlchemy-style DSN to the native asyncpg form."""
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
