# Desain Data — ExitRay

Ringkasan implementasi dari dokumen desain §5. DDL di bawah adalah baseline Minggu 1; perubahan berikutnya wajib via migrasi Alembic.

## ERD

```mermaid
erDiagram
    TOKENS ||--o{ POOLS : has
    TOKENS ||--o{ SNAPSHOTS : has
    SNAPSHOTS ||--o{ HOLDER_BALANCES : contains
    SNAPSHOTS ||--o{ RISK_FLAGS : emits
    TOKENS ||--o{ WATCHLIST_ITEMS : watched
    DEVICES ||--o{ WATCHLIST_ITEMS : owns
    SNAPSHOTS ||--o{ COHORT_CLUSTERS : contains
    COHORT_CLUSTERS ||--o{ COHORT_MEMBERS : has
    SCANS }o--|| TOKENS : scans
    KNOWN_ADDRESSES {
        uuid id
        string address
        string category
        string label
    }
    TOKENS {
        string mint PK
        string symbol
        string name
        int decimals
        numeric supply_raw
        timestamptz created_at
    }
    POOLS {
        string address PK
        string mint FK
        string dex
        string model_type
        numeric base_reserve_raw
        numeric quote_reserve_raw
        timestamptz pool_created_at
    }
    SNAPSHOTS {
        uuid id PK
        string mint FK
        timestamptz captured_at
        string depth
        numeric price_usd
        numeric liquidity_usd
        numeric quote_reserve_usd
        numeric top1_pct
        numeric top10_pct
        numeric gini_sample
        numeric hhi_sample
        numeric ecr5
        int risk_index
        numeric confidence
        string config_version
        jsonb modules
    }
    HOLDER_BALANCES {
        uuid snapshot_id FK
        string token_account
        string owner
        numeric balance_raw
        int rank
        string classification
    }
    RISK_FLAGS {
        uuid id PK
        uuid snapshot_id FK
        string code
        string severity
        numeric value
        numeric threshold
        jsonb evidence
    }
    COHORT_CLUSTERS {
        string id PK
        uuid snapshot_id FK
        int wallet_count
        numeric supply_pct
        int score
        numeric confidence
        boolean exchange_funded
        jsonb heuristics
    }
    COHORT_MEMBERS {
        string cluster_id FK
        string owner
        string funder
        int first_buy_slot
    }
    SCANS {
        uuid id PK
        string mint FK
        string status
        int progress
        timestamptz created_at
        timestamptz finished_at
    }
    DEVICES {
        string device_hash PK
        timestamptz created_at
        timestamptz last_seen_at
    }
    WATCHLIST_ITEMS {
        string device_hash FK
        string mint
        string tier
        timestamptz added_at
        timestamptz next_refresh_at
    }
```

## DDL PostgreSQL (Baseline)

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE tokens (
    mint            TEXT PRIMARY KEY,
    symbol          TEXT,
    name            TEXT,
    decimals        INTEGER NOT NULL,
    supply_raw      NUMERIC(78,0) NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pools (
    address           TEXT PRIMARY KEY,
    mint              TEXT NOT NULL REFERENCES tokens(mint),
    dex               TEXT NOT NULL,
    model_type        TEXT NOT NULL CHECK (model_type IN ('cpmm','clmm','dlmm','bonding_curve','unknown')),
    quote_symbol      TEXT,
    base_reserve_raw  NUMERIC(78,0),
    quote_reserve_raw NUMERIC(78,0),
    fee_bps           INTEGER,
    pool_created_at   TIMESTAMPTZ,
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_pools_mint ON pools(mint);

CREATE TABLE snapshots (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mint              TEXT NOT NULL REFERENCES tokens(mint),
    captured_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    depth             TEXT NOT NULL CHECK (depth IN ('light','holders','deep')),
    pool_address      TEXT REFERENCES pools(address),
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
    risk_index        INTEGER CHECK (risk_index BETWEEN 0 AND 100),
    risk_band         TEXT,
    confidence        NUMERIC(5,4),
    config_version    TEXT NOT NULL,
    model_version     TEXT,
    modules           JSONB NOT NULL DEFAULT '{}',
    provider_status   JSONB NOT NULL DEFAULT '{}'
);
CREATE INDEX idx_snapshots_mint_time ON snapshots(mint, captured_at DESC);
CREATE INDEX idx_snapshots_captured ON snapshots(captured_at DESC);

CREATE TABLE holder_balances (
    snapshot_id     UUID NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    token_account   TEXT NOT NULL,
    owner           TEXT,
    balance_raw     NUMERIC(78,0) NOT NULL,
    rank            INTEGER NOT NULL,
    classification  TEXT NOT NULL DEFAULT 'holder'
        CHECK (classification IN ('holder','lp_vault','burn','cex','program','locker','unknown')),
    PRIMARY KEY (snapshot_id, token_account)
);

CREATE TABLE risk_flags (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    snapshot_id  UUID NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    code         TEXT NOT NULL,
    severity     TEXT NOT NULL CHECK (severity IN ('info','low','medium','high','critical')),
    title        TEXT NOT NULL,
    value        NUMERIC(20,6),
    threshold    NUMERIC(20,6),
    confidence   NUMERIC(5,4),
    evidence     JSONB NOT NULL DEFAULT '[]',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_flags_snapshot ON risk_flags(snapshot_id);

CREATE TABLE cohort_clusters (
    id                TEXT NOT NULL,
    snapshot_id       UUID NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    wallet_count      INTEGER NOT NULL,
    supply_pct        NUMERIC(10,4) NOT NULL,
    score             INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
    confidence        NUMERIC(5,4) NOT NULL,
    exchange_funded   BOOLEAN NOT NULL DEFAULT FALSE,
    heuristics        JSONB NOT NULL DEFAULT '{}',
    notes             TEXT,
    PRIMARY KEY (snapshot_id, id)
);

CREATE TABLE cohort_members (
    snapshot_id  UUID NOT NULL,
    cluster_id   TEXT NOT NULL,
    owner        TEXT NOT NULL,
    funder       TEXT,
    funded_at    TIMESTAMPTZ,
    first_buy_slot INTEGER,
    PRIMARY KEY (snapshot_id, cluster_id, owner),
    FOREIGN KEY (snapshot_id, cluster_id)
        REFERENCES cohort_clusters(snapshot_id, id) ON DELETE CASCADE
);

CREATE TABLE scans (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mint        TEXT NOT NULL REFERENCES tokens(mint),
    depth       TEXT NOT NULL DEFAULT 'deep',
    status      TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','succeeded','failed','degraded','canceled')),
    progress    INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
    stage       TEXT,
    error_code  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);
CREATE INDEX idx_scans_mint_created ON scans(mint, created_at DESC);

CREATE TABLE known_addresses (
    address     TEXT PRIMARY KEY,
    category    TEXT NOT NULL CHECK (category IN ('lp_vault','burn','cex_hot','locker','program','dex')),
    label       TEXT,
    source      TEXT,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Implemented in worker/migrations/002_watchlist_drift.sql.
-- Anonymous device watchlist: only the SHA-256 hash of the device id is stored.
CREATE TABLE watchlist (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_hash TEXT NOT NULL,
    mint        TEXT NOT NULL,
    added_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    alias       TEXT,
    UNIQUE (device_hash, mint)
);

-- Public share links: the completed scan result is stored so a link survives
-- an API restart (scan_state is in-memory). result added by migration 003.
CREATE TABLE share_links (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id      TEXT NOT NULL UNIQUE,
    mint         TEXT NOT NULL,
    result       JSONB,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ,
    access_count INTEGER NOT NULL DEFAULT 0
);
```

## Penyimpanan Snapshot & Retensi (Muat Free Tier)

| Data | Retensi | Alasan |
|---|---|---|
| Snapshot raw (hot set) | 7 hari | Drift 15m/1h/6h |
| Snapshot raw (watch) | 30 hari | Drift 24h/7d |
| Rollup per jam (agregat) | 90 hari | Grafik drift panjang, ukuran kecil |
| Rollup harian | 1 tahun | Histori risiko jangka panjang |
| Holder balances per snapshot | Mengikuti snapshot induk (`ON DELETE CASCADE`) | Tidak ada yatim |
| Flags/clusters | Mengikuti snapshot induk | Sama |

Job pruning harian di worker menghapus yang melewati retensi dan mencatat jumlah baris terhapus sebagai metrik. Estimasi kasar: 1 snapshot ≈ 1–3 KB + ≤20 holder rows; 250 token unik/hari × 30 hari ≈ 7.500 snapshot — jauh di bawah 0,5 GB free tier bila rollup diterapkan.

## `known_addresses`

Sumber klasifikasi sebelum semua rumus. Kategori: `lp_vault`, `burn`, `cex_hot`, `locker`, `program`, `dex`. Seed v1 (Minggu 1): burn addresses standar Solana, vault pool utama (Raydium/PumpSwap/Meteora — diverifikasi dari data pool, bukan daftar manual), hot wallet CEX besar (Binance/OKX/Bybit — †perlu verifikasi alamat terkini), locker yang dikenal. Alamat tak dikenal tidak pernah diasumsikan kategori apa pun; masuk `unknown` dan tetap dihitung sebagai holder dengan catatan.

## Indeks Kunci

- `snapshots(mint, captured_at DESC)` — query laporan & drift terbaru.
- `snapshots(captured_at DESC)` — pruning & rollup.
- `scans(mint, created_at DESC)` — status scan terakhir per token.
- `holder_balances(snapshot_id, rank)` — tampilan holder terurut.
