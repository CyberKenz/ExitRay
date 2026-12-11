-- ExitRay database schema — run once on fresh PostgreSQL
-- Applied automatically via docker-entrypoint-initdb.d

-- Extensions
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Tokens table (minimal metadata)
CREATE TABLE IF NOT EXISTS tokens (
    mint       TEXT PRIMARY KEY,
    symbol     TEXT,
    name       TEXT,
    decimals   INTEGER NOT NULL,
    supply_raw NUMERIC(78,0) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Snapshots for Risk Drift (light + deep)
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

-- Drift snapshots (scheduled deep scans at 1h/6h/24h)
CREATE TABLE IF NOT EXISTS drift_snapshots (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mint              TEXT NOT NULL REFERENCES tokens(mint),
    interval_tag      TEXT NOT NULL,  -- '1h', '6h', '24h'
    captured_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    risk_index        NUMERIC(5,2),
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
    cluster_score     NUMERIC(10,6),
    components        JSONB NOT NULL DEFAULT '[]',
    penalties         JSONB NOT NULL DEFAULT '[]',
    config_version    TEXT NOT NULL,
    model_version     TEXT,
    modules           JSONB NOT NULL DEFAULT '{}',
    provider_status   JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_drift_mint_interval_time
    ON drift_snapshots(mint, interval_tag, captured_at DESC);

-- Anonymous watchlists (max 3 per device hash)
CREATE TABLE IF NOT EXISTS watchlist (
    id          BIGSERIAL PRIMARY KEY,
    device_hash TEXT NOT NULL,
    mint        TEXT NOT NULL REFERENCES tokens(mint),
    alias       TEXT,
    added_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (device_hash, mint)
);
CREATE INDEX IF NOT EXISTS idx_watchlist_device
    ON watchlist(device_hash, added_at);

-- Public share links (durable across restarts)
CREATE TABLE IF NOT EXISTS share_links (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id     TEXT NOT NULL UNIQUE,
    mint        TEXT NOT NULL REFERENCES tokens(mint),
    result      JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at  TIMESTAMPTZ,
    access_count BIGINT NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_share_mint
    ON share_links(mint, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_share_expires
    ON share_links(expires_at) WHERE expires_at IS NOT NULL;

-- Helpful view: latest snapshot per mint
CREATE OR REPLACE VIEW latest_snapshots AS
SELECT DISTINCT ON (mint)
    mint,
    captured_at,
    depth,
    risk_index,
    risk_band,
    confidence,
    price_usd,
    liquidity_usd
FROM snapshots
ORDER BY mint, captured_at DESC;

-- Helpful view: latest drift per mint per interval
CREATE OR REPLACE VIEW latest_drift AS
SELECT DISTINCT ON (mint, interval_tag)
    mint,
    interval_tag,
    captured_at,
    risk_index,
    risk_band,
    confidence
FROM drift_snapshots
ORDER BY mint, interval_tag, captured_at DESC;