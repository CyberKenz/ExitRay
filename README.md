# ExitRay

**One-Page Exit-Risk & Silent-Rug Forensics Dashboard untuk Token Solana, Base, dan BNB Chain**

Read-only web app: paste satu Contract Address (CA) Solana atau EVM → satu halaman berisi pool dan harga, status authority/LP lock, indeks risiko deterministik, dan status per modul. Setiap angka membawa label sumber dan status UNKNOWN bila belum terverifikasi. Bukan trading terminal, bukan screener, bukan nasihat keuangan.

## Status

| Item | Nilai |
|---|---|
| Tahap | Minggu 1–6 diimplementasikan; hardening M6 lulus lokal (2026-12-09). Launch menunggu gate eksternal: key provider produksi, kredensial registry/host, verifikasi ToS, persistensi watchlist |
| Target | MVP ≤ 6 minggu, 1–2 developer, biaya API Rp0 |
| Stack | Python 3.12 FastAPI + PostgreSQL + ARQ (worker); Next.js 15 App Router + TypeScript + CSS kustom (tanpa Tailwind/ECharts) |
| Prinsip | `UNKNOWN ≠ aman` — data hilang tidak pernah dirender sebagai 0 atau "aman" |

## Dokumentasi

| File | Isi |
|---|---|
| [docs/architecture.md](docs/architecture.md) | C4, pipeline, sequence, cache/TTL, indeks ADR |
| [docs/data-model.md](docs/data-model.md) | ERD, DDL PostgreSQL, retensi snapshot, `known_addresses` |
| [docs/api.md](docs/api.md) | REST `/v1`, error RFC 9457, paginasi, SSE |
| [docs/risk-engine.md](docs/risk-engine.md) | Rumus konsentrasi, AMM simulator, cohort, drift, Risk Index |
| [docs/ui-ux.md](docs/ui-ux.md) | One-page forensics, wireframe, chart, state, WCAG 2.2 AA |
| [docs/security-compliance.md](docs/security-compliance.md) | OWASP, validasi alamat, status hardening |
| [docs/compliance.md](docs/compliance.md) | Checklist ToS provider + status atribusi UI |
| [docs/deployment.md](docs/deployment.md) | Runbook build, bootstrap DB, smoke, rollback |
| [docs/testing.md](docs/testing.md) | Piramida test, property-based invariants, CI gates |
| [docs/roadmap.md](docs/roadmap.md) | Milestone 6 minggu + Definition of Done |
| [docs/decisions.md](docs/decisions.md) | Keputusan Q1–Q15 yang terkunci |
| [docs/adr/](docs/adr/) | 8 Architecture Decision Records |
| [docs/chains.md](docs/chains.md) | Multi-chain (ADR-0007): registry, validasi, adapter, risk EVM — draft |
| [config/risk.yaml](config/risk.yaml) | Ambang & bobot risiko (satu-satunya sumber) |
| [config/chains.yaml](config/chains.yaml) | Chain registry multi-chain (draft ADR-0007, belum dibaca kode) |

## Menjalankan Dev (setelah kode Minggu 1–2 ada)

```bash
cp .env.example .env        # isi nilai lokal, jangan commit .env
docker compose -f infra/docker-compose.yml up -d postgres redis
```

```bash
# backend (port 8001)
cd apps/api && PYTHONPATH=src uvicorn exitray.api.main:app --port 8001

# frontend (port 3000, terminal terpisah)
cd apps/web && npm run dev

# gate
cd apps/api && PYTHONPATH=src python3 -m pytest tests/ -q
cd apps/web && npm run typecheck && npm run build && npm test && npm run a11y
```

Deploy produksi mengikuti [docs/deployment.md](docs/deployment.md).

## Deployment (free tier, launch-hardening 2026-12-10)

Stack: Neon Postgres (`sslmode=require`) + Railway web service
(`railway.toml`, Docker `apps/api/Dockerfile`, health `/v1/health`) +
frontend Vercel Hobby (root `apps/web`) atau Cloudflare/Netlify bila
dipakai komersial. CI: `.github/workflows/ci.yml` (gate); backend dan
frontend auto-deploy dari GitHub setelah gate hijau.

Langkah manual (akun dan secret hanya di dashboard platform, tidak pernah di repo/chat):
1. Buat repo GitHub dari repo ini, push branch `main`.
2. Neon: buat project + database, ambil connection string. Jalankan bootstrap
   idempoten: `SCHEMA_SQL` di `worker/snapshot_writer.py` lalu
   `worker/migrations/002_*.sql`, `003_*.sql`, `004_*.sql` (urutan nomor).
3. Railway: buat service dari repo GitHub (config `railway.toml` terbaca
   otomatis, root directory biarkan default root repo), isi env
   `DATABASE_URL`, `HELIUS_API_KEY`, `DEVICE_SECRET`, `CORS_ORIGINS`,
   `EXITRAY_PUBLIC_WEB_URL`, lalu generate domain publik service.
4. Frontend: import repo, root directory `apps/web`, set
   `NEXT_PUBLIC_API_BASE` ke URL backend HTTPS. Build produksi gagal bila
   variabel ini kosong.
5. Perbarui `CORS_ORIGINS` backend dengan URL frontend final, redeploy backend.

Batasan yang diterima untuk MVP:
- Railway trial memakai kredit gratis terbatas; setelah habis perlu plan
  berbayar (kartu). Pantau usage di dashboard Railway.
- State in-memory (quota, rate limit, scan state, cache) hilang saat
  restart/redeploy. Share links tetap hidup karena `result` tersimpan di DB.
- Worker snapshot/drift tidak berjalan sebagai service terpisah.
  Konsekuensinya komponen drift berstatus unavailable sampai scheduler
  terjadwal ditambahkan; API tetap berfungsi penuh untuk scan.
- Budget provider gratis (Helius, GeckoTerminal) dijaga quota counter,
  cache TTL, dan circuit breaker yang sudah ada di kode.
- Rollback: redeploy commit sebelumnya dari dashboard Railway/Vercel.

## Keputusan Kunci (Q1–Q14)

UI Inggris dan Indonesia (EN/ID) via `lib/i18n.ts`; watchlist anonim maks 3 token/device; cap deep scan 15/hari global; band risiko + confidence; holder count `UNKNOWN` di MVP; pool kanonis = likuiditas terbesar; CLMM/DLMM = lower-bound berlabel; repo privat; hosting Oracle Always Free VM primer + Render fallback; tanpa analitik; launch quality-gate. Detail: [docs/decisions.md](docs/decisions.md).

## Disclaimer

Not financial advice. ExitRay menyajikan data on-chain dan model deterministik. Estimasi AMM mengasumsikan constant-product dan tidak memperhitungkan reaksi pasar lain. `UNKNOWN` berarti data tidak tersedia/terverifikasi — bukan berarti aman.
