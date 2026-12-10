from exitray.worker.snapshot_writer import SCHEMA_SQL, to_asyncpg_dsn


def test_schema_has_core_tables() -> None:
    assert "CREATE TABLE IF NOT EXISTS tokens" in SCHEMA_SQL
    assert "CREATE TABLE IF NOT EXISTS snapshots" in SCHEMA_SQL


def test_dsn_conversion() -> None:
    assert (
        to_asyncpg_dsn("postgresql+asyncpg://u:p@h/db") == "postgresql://u:p@h/db"
    )
    assert to_asyncpg_dsn("postgresql://u:p@h/db") == "postgresql://u:p@h/db"
