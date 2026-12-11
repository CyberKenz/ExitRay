"""Postgres persistence for anonymous watchlists and public share links.

Only hashes of device identifiers are stored. Every method raises
StoreUnavailable rather than pretending a write succeeded, so the API can
return 503 instead of a fake success.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import asyncpg

from exitray.dsn import to_asyncpg_dsn

WATCHLIST_LIMIT = 3


class StoreUnavailable(RuntimeError):
    """Database unreachable or the query failed."""


class WatchlistLimitReached(RuntimeError):
    """Device already has the maximum number of watchlist entries."""


class PostgresStore:
    def __init__(self, database_url: str, *, pool_min: int = 1, pool_max: int = 5) -> None:
        # Stored raw; resolved lazily at pool creation so Workers can
        # inject the Hyperdrive-derived DSN via os.environ per isolate.
        self._database_url = database_url
        self._pool_min = pool_min
        self._pool_max = pool_max
        self._pool: asyncpg.Pool | None = None
        self._lock = asyncio.Lock()

    async def _get_pool(self) -> asyncpg.Pool:
        if self._pool is None:
            async with self._lock:
                if self._pool is None:
                    raw = os.environ.get("DATABASE_URL") or self._database_url
                    if not raw:
                        raise StoreUnavailable("DATABASE_URL is not configured")
                    try:
                        dsn = to_asyncpg_dsn(raw)
                        self._pool = await asyncpg.create_pool(
                            dsn,
                            min_size=self._pool_min,
                            max_size=self._pool_max,
                            timeout=5.0,
                        )
                    except (OSError, ValueError, asyncpg.PostgresError) as exc:
                        raise StoreUnavailable("database unavailable") from exc
        return self._pool

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    async def list_watchlist(self, device_hash: str) -> list[dict[str, Any]]:
        try:
            pool = await self._get_pool()
            rows = await pool.fetch(
                """
                SELECT mint, alias, added_at
                FROM watchlist
                WHERE device_hash = $1
                ORDER BY added_at, mint
                """,
                device_hash,
            )
        except StoreUnavailable:
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("watchlist read failed") from exc

        return [
            {
                "mint": row["mint"],
                "alias": row["alias"],
                "added_at": row["added_at"].isoformat(),
            }
            for row in rows
        ]

    async def add_watchlist(
        self, device_hash: str, mint: str, alias: str | None
    ) -> tuple[bool, dict[str, Any]]:
        """Add or update one entry. Returns (created, item)."""
        try:
            pool = await self._get_pool()
            async with pool.acquire() as conn, conn.transaction():
                # Serialize concurrent adds for the same device so the
                # three-token cap cannot be exceeded by a race.
                await conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtext($1))", device_hash
                )
                existing = await conn.fetchrow(
                    """
                        SELECT mint, added_at FROM watchlist
                        WHERE device_hash = $1 AND mint = $2
                        """,
                    device_hash,
                    mint,
                )
                if existing is not None:
                    await conn.execute(
                        """
                            UPDATE watchlist SET alias = $3
                            WHERE device_hash = $1 AND mint = $2
                            """,
                        device_hash,
                        mint,
                        alias,
                    )
                    return False, {
                        "mint": existing["mint"],
                        "alias": alias,
                        "added_at": existing["added_at"].isoformat(),
                    }

                count = await conn.fetchval(
                    "SELECT count(*) FROM watchlist WHERE device_hash = $1",
                    device_hash,
                )
                if count >= WATCHLIST_LIMIT:
                    raise WatchlistLimitReached(
                        f"watchlist is limited to {WATCHLIST_LIMIT} tokens per device"
                    )

                row = await conn.fetchrow(
                    """
                        INSERT INTO watchlist (device_hash, mint, alias)
                        VALUES ($1, $2, $3)
                        RETURNING mint, alias, added_at
                        """,
                    device_hash,
                    mint,
                    alias,
                )
                if row is None:
                    raise StoreUnavailable("watchlist insert returned no row")
                return True, {
                    "mint": row["mint"],
                    "alias": row["alias"],
                    "added_at": row["added_at"].isoformat(),
                }
        except (StoreUnavailable, WatchlistLimitReached):
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("watchlist write failed") from exc

    async def remove_watchlist(self, device_hash: str, mint: str) -> bool:
        try:
            pool = await self._get_pool()
            deleted = await pool.fetchval(
                """
                DELETE FROM watchlist
                WHERE device_hash = $1 AND mint = $2
                RETURNING 1
                """,
                device_hash,
                mint,
            )
        except StoreUnavailable:
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("watchlist delete failed") from exc
        return deleted is not None

    async def create_share_link(
        self, scan_id: str, mint: str, result: dict[str, Any]
    ) -> dict[str, Any]:
        payload = json.dumps(result, default=str)
        try:
            pool = await self._get_pool()
            row = await pool.fetchrow(
                """
                INSERT INTO share_links (scan_id, mint, result)
                VALUES ($1, $2, $3::jsonb)
                ON CONFLICT (scan_id) DO UPDATE SET result = EXCLUDED.result
                RETURNING scan_id, mint, created_at, expires_at
                """,
                scan_id,
                mint,
                payload,
            )
        except StoreUnavailable:
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("share write failed") from exc
        if row is None:
            raise StoreUnavailable("share insert returned no row")
        return {
            "scan_id": row["scan_id"],
            "mint": row["mint"],
            "created_at": row["created_at"].isoformat(),
            "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
        }

    async def get_share_link(self, scan_id: str) -> dict[str, Any] | None:
        try:
            pool = await self._get_pool()
            row = await pool.fetchrow(
                """
                UPDATE share_links
                SET access_count = access_count + 1
                WHERE scan_id = $1
                  AND (expires_at IS NULL OR expires_at > now())
                RETURNING mint, result, created_at, expires_at
                """,
                scan_id,
            )
        except StoreUnavailable:
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("share read failed") from exc
        if row is None:
            return None

        raw_result = row["result"]
        # asyncpg returns json/jsonb as text unless a codec is registered.
        result = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        return {
            "scan_id": scan_id,
            "mint": row["mint"],
            "result": result,
            "created_at": row["created_at"].isoformat(),
            "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
        }

    async def get_share_by_mint(self, mint: str) -> dict[str, Any] | None:
        """Look up share link by mint address for public page access."""
        try:
            pool = await self._get_pool()
            row = await pool.fetchrow(
                """
                UPDATE share_links
                SET access_count = access_count + 1
                WHERE mint = $1
                  AND (expires_at IS NULL OR expires_at > now())
                RETURNING scan_id, mint, result, created_at, expires_at
                """,
                mint,
            )
        except StoreUnavailable:
            raise
        except (OSError, asyncpg.PostgresError) as exc:
            raise StoreUnavailable("share read failed") from exc
        if row is None:
            return None

        raw_result = row["result"]
        result = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        return {
            "scan_id": row["scan_id"],
            "mint": row["mint"],
            "result": result,
            "created_at": row["created_at"].isoformat(),
            "expires_at": row["expires_at"].isoformat() if row["expires_at"] else None,
        }
