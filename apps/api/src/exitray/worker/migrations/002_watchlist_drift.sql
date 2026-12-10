-- Week 5: Watchlist + Drift tables
-- Run after 001_initial_schema.sql

-- Watchlist: anonymous device-based token tracking (max 3 per device)
CREATE TABLE IF NOT EXISTS watchlist (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_hash     TEXT NOT NULL,  -- SHA-256 of device_id
    mint            TEXT NOT NULL,
    added_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    alias           TEXT,           -- optional user label
    UNIQUE (device_hash, mint)
);

CREATE INDEX IF NOT EXISTS idx_watchlist_device ON watchlist(device_hash);

-- Drift snapshots: deep scan results at intervals for delta comparison
CREATE TABLE IF NOT EXISTS drift_snapshots (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mint              TEXT NOT NULL,
    captured_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    interval_tag      TEXT NOT NULL,  -- '1h', '6h', '24h'
    risk_index        INTEGER,
    risk_band         TEXT,
    confidence        NUMERIC(5,4),
    price_usd         NUMERIC(30,10),
    liquidity_usd     NUMERIC(30,2),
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
    cluster_score     NUMERIC(10,4),
    components        JSONB NOT NULL DEFAULT '{}',
    penalties         JSONB NOT NULL DEFAULT '[]',
    config_version    TEXT NOT NULL,
    model_version     TEXT,
    modules           JSONB NOT NULL DEFAULT '{}',
    provider_status   JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_drift_mint_time ON drift_snapshots(mint, captured_at DESC);
CREATE INDEX IF NOT EXISTS idx_drift_mint_interval ON drift_snapshots(mint, interval_tag, captured_at DESC);

-- Share links: public read-only access to a scan result
CREATE TABLE IF NOT EXISTS share_links (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id         TEXT NOT NULL,  -- references scan_state.scan_id
    mint            TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at      TIMESTAMPTZ,    -- optional TTL
    access_count    INTEGER NOT NULL DEFAULT 0,
    UNIQUE (scan_id)
);

CREATE INDEX IF NOT EXISTS idx_share_links_mint ON share_links(mint);