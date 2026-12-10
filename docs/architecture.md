# Arsitektur Sistem — ExitRay

Ringkasan implementasi dari dokumen desain §4. Keputusan detail: [adr/](adr/).

## C4 Context

```mermaid
flowchart LR
    Trader["Trader ritel / peneliti<br/>(browser/mobile)"] -->|paste CA, baca laporan| ER["ExitRay"]
    ER -->|pool/harga/OHLCV| GT["GeckoTerminal API"]
    ER -->|fallback pool/token| DS["DexScreener API"]
    ER -->|authority, LP lock (Solana)| RC["RugCheck API"]
    ER -->|security token (EVM)| GP["GoPlus API"]
    ER -->|holder, tx, account| HL["Helius RPC / Solana Public RPC"]
    ER -->|deep link bukti| SS["Solscan"]
```

## C4 Container

```mermaid
flowchart LR
    U["Browser"] --> WEB["Web<br/>Next.js + TS + ECharts"]
    WEB -->|HTTPS /v1, SSE| API["API<br/>FastAPI (async)"]
    API --> PG[("PostgreSQL<br/>snapshot time-series")]
    API --> RD[("Redis<br/>cache, rate limit, lock, queue")]
    WK["Worker<br/>ARQ: deep scan, scheduler, pruning"] --> PG
    WK --> RD
    WK --> EXT["Provider adapters<br/>GeckoTerminal, DexScreener,<br/>RugCheck, Solana RPC"]
    API --> WK
```

Bentuk: **modular monolith + worker terpisah**, satu image container dua entrypoint (API/worker). Alasan: tim 1–2 dev; microservices menambah biaya deploy/debug tanpa manfaat di skala ini. Lihat [ADR-0001](adr/0001-modular-monolith.md).

## C4 Component (Backend)

| Komponen | Tanggung jawab |
|---|---|
| `domain/` | Rumus murni: konsentrasi, AMM simulator, cohort, drift, Risk Index. Tanpa I/O. |
| `ports/` | Interface: `PoolProvider`, `HolderProvider`, `SecurityProvider`, `ChainAdapter`, `SnapshotStore`, `CachePort` |
| `adapters/` | Implementasi per provider (httpx async, retry/backoff/jitter, circuit breaker) |
| `application/` | Use-case: `ScanToken`, `GetReport`, `RefreshWatchlist`; pipeline ingest→normalisasi→klasifikasi→hitung→snapshot |
| `api/` | Route FastAPI, skema Pydantic, handler error RFC 9457, SSE |
| `worker/` | Job ARQ: deep scan, snapshot scheduler (hot/watch), pruning retensi |

## Data Pipeline

```mermaid
flowchart LR
    A["Request CA"] --> B{"Cache segar?"}
    B -- ya --> Z["Sajikan laporan<br/>0 provider call"]
    B -- tidak --> C["Coalescing lock<br/>(Redis, per mint)"]
    C --> D["Fetch provider<br/>(token bucket per provider)"]
    D --> E["Normalisasi<br/>canonical model"]
    E --> F["Klasifikasi alamat<br/>LP/burn/CEX/program/locker"]
    F --> G["Hitung: konsentrasi,<br/>AMM, cohort, drift"]
    G --> H["Risk Index + confidence<br/>+ evidence"]
    H --> I[("Simpan snapshot")]
    I --> Z
```

Prinsip resilience: retry + exponential backoff + jitter; circuit breaker per provider; fallback antar-provider; **graceful degradation** — kegagalan satu provider menghasilkan laporan parsial + `UNKNOWN`, bukan HTTP 500.

## Sequence: Cold Deep Scan

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant R as Redis
    participant W as Worker
    participant P as Provider/RPC
    C->>A: POST /scans {mint, depth:deep}
    A->>R: cek quota + lock per mint
    A-->>C: 202 {scan_id}
    A->>W: enqueue deep scan
    W->>P: pool + authority (HTTP)
    W->>P: getTokenLargestAccounts + getMultipleAccounts
    W->>P: funding/slot lookup (cap 10 wallet)
    W->>W: hitung metrik + AMM + cohort + risk
    W->>R: publish event SSE per modul
    C->>A: GET /scans/{id}/stream (SSE)
    A-->>C: event stage/module/done
    C->>A: GET /tokens/{mint}/report?depth=deep
    A-->>C: 200 laporan lengkap
```

Cache hit / stale-while-revalidate: jika snapshot < TTL, API langsung menyajikan tanpa enqueue; jika stale tetapi < batas SWR, sajikan stale + refresh di background.

## Strategi Cache & TTL

| Data | TTL | Mode |
|---|---|---|
| Harga/likuiditas/reserve | 45–60 dtk | SWR |
| Pool list & metadata pool | 5 mnt | Cache-aside |
| Token metadata & supply | 1 jam | Cache-aside |
| Authority & LP lock | 6 jam | Cache-aside |
| Top-20 holder + owner | 15 mnt hot / 60 mnt watch | Refresh job |
| Cohort analysis | 6–24 jam | On-demand + job |
| Report agregat | 60 dtk | SWR + ETag |
| `known_addresses` | 24 jam | DB + in-process |
| Negative cache (mint invalid) | 24 jam | Cache |

## Budget Kuota (Inti)

Dua tingkat scan: **light** (≤4 HTTP call) dan **deep** (~70 RPC call, cap Top-20). Deep scan global di-cap 15/hari (Mode B) dengan quota counter berbasis bobot per method; background polling berhenti otomatis di 80% budget. Perhitungan lengkap dan matriks provider ada di dokumen desain §3; angka limit provider bertanda † harus diverifikasi di dokumentasi resmi sebelum implementasi.

## Multi-Chain (ADR-0007, diusulkan)

Registry chain di `config/chains.yaml`; desain adapter per-chain, validasi alamat, dan risk engine EVM di [chains.md](chains.md). Solana tetap default; chain EVM wajib parameter `chain`. Provider security per ekosistem: RugCheck (Solana), GoPlus (EVM terdaftar).

## Indeks ADR

| ADR | Keputusan |
|---|---|
| [0001](adr/0001-modular-monolith.md) | Modular monolith + worker terpisah |
| [0002](adr/0002-amm-simulator.md) | AMM simulator CPMM waterfall; CLMM/DLMM lower-bound |
| [0003](adr/0003-top20-cohort-cap.md) | Cohort dibatasi Top-20 token account |
| [0004](adr/0004-postgres-redis-arq.md) | PostgreSQL + Redis + ARQ (bukan TimescaleDB/Celery di MVP) |
| [0005](adr/0005-cache-aside-swr.md) | Cache-aside + stale-while-revalidate |
| [0006](adr/0006-rule-based-risk-engine.md) | Risk engine rule-based explainable (bukan ML) |
| [0007](adr/0007-multi-chain-evm.md) | Multi-chain: EVM masuk scope bertahap (Fase 1 light, Fase 2 deep) |
| [0008](adr/0008-rp0-free-only.md) | Batasan biaya Rp0 & free-only: provider gratis saja, graceful degradation |
| [0009](adr/0009-partial-risk-band.md) | Band PARTIAL saat bobot tersedia <50% + rentang index; LP UniV3 guard; satu penyebab satu penalty |
