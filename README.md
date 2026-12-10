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

Stack: Neon Postgres (free, `sslmode=require`) + SnapDeploy free container
(Docker, health `/v1/health`, tanpa kartu kredit; `render.yaml` disimpan
sebagai alternatif) + frontend Vercel Hobby (root `apps/web`) atau
Cloudflare/Netlify bila dipakai komersial.
CI: `.github/workflows/ci.yml` (gate) lalu `.github/workflows/deploy.yml`;
backend SnapDeploy auto-deploy dari GitHub, frontend lewat integrasi Git Vercel.

Langkah manual (akun dan secret hanya di dashboard platform, tidak pernah di repo/chat):
1. Buat repo GitHub dari repo ini, push branch `main`.
2. Neon: buat project + database, ambil connection string. Jalankan bootstrap
   idempoten: `SCHEMA_SQL` di `worker/snapshot_writer.py` lalu
   `worker/migrations/002_*.sql`, `003_*.sql`, `004_*.sql` (urutan nomor).
3. SnapDeploy: buat container dari repo GitHub (Dockerfile
   `apps/api/Dockerfile`, build context root), isi env `DATABASE_URL`,
   `HELIUS_API_KEY`, `DEVICE_SECRET`, `CORS_ORIGINS`, `EXITRAY_PUBLIC_WEB_URL`.
   Alternatif Render: service dari `render.yaml` + deploy hook sebagai
   GitHub secret `RENDER_DEPLOY_HOOK`.
4. Frontend: import repo, root directory `apps/web`, set
   `NEXT_PUBLIC_API_BASE` ke URL backend HTTPS. Build produksi gagal bila
   variabel ini kosong.
5. Perbarui `CORS_ORIGINS` backend dengan URL frontend final, redeploy backend.

Batasan free tier yang diterima untuk MVP:
- Render free tidur setelah idle; bangun memakan waktu cold start.
- State in-memory (quota, rate limit, scan state, cache) hilang saat
  restart/redeploy. Share links tetap hidup karena `result` tersimpan di DB.
- Worker snapshot/drift tidak berjalan di Render free (tidak ada background
  worker). Konsekuensinya komponen drift berstatus unavailable sampai
  scheduler terjadwal ditambahkan; API tetap berfungsi penuh untuk scan.
- Budget provider gratis (Helius, GeckoTerminal) dijaga quota counter,
  cache TTL, dan circuit breaker yang sudah ada di kode.
- Rollback: redeploy commit sebelumnya dari dashboard Render/Vercel.

## Keputusan Kunci (Q1–Q14)

UI Inggris dan Indonesia (EN/ID) via `lib/i18n.ts`; watchlist anonim maks 3 token/device; cap deep scan 15/hari global; band risiko + confidence; holder count `UNKNOWN` di MVP; pool kanonis = likuiditas terbesar; CLMM/DLMM = lower-bound berlabel; repo privat; hosting Oracle Always Free VM primer + Render fallback; tanpa analitik; launch quality-gate. Detail: [docs/decisions.md](docs/decisions.md).

## Disclaimer

Not financial advice. ExitRay menyajikan data on-chain dan model deterministik. Estimasi AMM mengasumsikan constant-product dan tidak memperhitungkan reaksi pasar lain. `UNKNOWN` berarti data tidak tersedia/terverifikasi — bukan berarti aman.
