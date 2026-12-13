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

## Deployment (free tier, launch-hardening 2026-12-11)

Stack: Neon Postgres (`sslmode=require`) + SnapDeploy free container
backend (Docker root `Dockerfile`, tanpa kartu kredit) + frontend Vercel
Hobby (root `apps/web`). CI: `.github/workflows/ci.yml` (gate); auto-deploy
dari GitHub setelah push ke `main`.

### Backend (SnapDeploy)

Start command di dashboard: **satu perintah sederhana tanpa tanda kutip/shell
operator** (SnapDeploy menolak `"`, `&&`, `;`, `>`), port container 3000:

```sh
uvicorn exitray.api.main:app --host 0.0.0.0 --port 3000 --workers 1 --timeout-keep-alive 30
```

- Port: `3000`; health check: path `/` (route liveness) atau `/health`.
- Image CMD memakai bentuk `sh -c` internal dan membaca `${PORT:-3000}`; isi
  Start Command dashboard dengan perintah di atas bila field itu wajib.
- Env wajib: `DATABASE_URL` (Neon, `postgresql+asyncpg://…sslmode=require`),
  `DEVICE_SECRET`, `APP_ENV=production`, `PORT=3000`.
- Env opsional: `HELIUS_API_KEY` (kosong → fallback RPC publik dengan timeout 8s),
  `CORS_ORIGINS` (default sudah memuat `https://exitray.vercel.app`, localhost,
  dan regex preview Vercel), `EXITRAY_PUBLIC_WEB_URL`.
- Startup tahan salah konfigurasi: env hilang tidak membuat container crash;
  `/health` tetap 200 dan endpoint yang bergantung padanya membalas 503.
- Scan dibatasi: deep scan ≤25s (`DEEP_SCAN_TIMEOUT_S`), dedup device+mint 600s,
  status akhir `done`/`partial`/`timeout`/`error` — tidak ada loading tanpa batas.

Gate sebelum deploy (wajib hijau; build image + `/health` + CORS + CA valid/invalid):

```sh
make deploy-check
```

### Frontend (Vercel)

Root directory `apps/web`. Produksi memakai proxy same-origin agar browser
tidak memanggil SnapDeploy lintas asal (503 "waking up" jadi terbaca, bukan
`net::ERR_FAILED`):

```dotenv
NEXT_PUBLIC_API_BASE=/api/backend
API_PROXY_TARGET=https://<backend>.containers.snapdeploy.app
```

Keduanya build-time. `next.config.ts` memetakan `/api/backend/:path*` ke
`API_PROXY_TARGET`. Untuk dev lokal, `.env.local` boleh memakai URL absolut
`http://localhost:8001` dan rewrite tidak aktif. Setelah URL backend final
diketahui, pastikan `CORS_ORIGINS` backend memuat domain frontend (masih
berguna untuk pemanggilan langsung) dan redeploy backend bila perlu.

Container free tidur setelah 15 menit idle dan hanya bangun lewat
`POST https://snapdeploy.dev/api/public/wake/<subdomain>`; memanggil container
langsung tetap 503. Route same-origin `app/api/wake` melakukan wake dari
server dan menyediakan probe kesehatan. Klien menunggu probe itu sebelum
memanggil `/api/backend`, sehingga tidak ada 503 wake page di console.
Wake pertama ~45-60 detik.

### Bootstrap database & rollback

1. Neon: buat project + database, ambil connection string. Jalankan bootstrap
   idempoten: `SCHEMA_SQL` di `worker/snapshot_writer.py` lalu
   `worker/migrations/002_*.sql`, `003_*.sql`, `004_*.sql` (urutan nomor).
2. Rollback backend: redeploy commit sebelumnya dari dashboard SnapDeploy
   (image lama tetap tersedia), atau `git revert` commit bermasalah lalu push.
   Rollback frontend: promote deployment sebelumnya di dashboard Vercel.

Batasan yang diterima untuk MVP:
- SnapDeploy free: 100 jam/bulan, tidur setelah 15 menit idle (bangun
  ±60 detik saat dikunjungi), RAM 512 MB.
- State in-memory (quota, rate limit, scan state, cache) hilang saat
  restart/redeploy. Share links tetap hidup karena `result` tersimpan di DB.
- Worker snapshot/drift tidak berjalan terjadwal. Konsekuensinya komponen
  drift berstatus unavailable sampai scheduler ditambahkan; API tetap
  berfungsi penuh untuk scan.
- Budget provider gratis (Helius, GeckoTerminal) dijaga quota counter,
  cache TTL, dan circuit breaker yang sudah ada di kode.
- Rollback: redeploy commit sebelumnya dari dashboard SnapDeploy/Vercel.

## Keputusan Kunci (Q1–Q14)

UI Inggris dan Indonesia (EN/ID) via `lib/i18n.ts`; watchlist anonim maks 3 token/device; cap deep scan 15/hari global; band risiko + confidence; holder count `UNKNOWN` di MVP; pool kanonis = likuiditas terbesar; CLMM/DLMM = lower-bound berlabel; repo privat; hosting Oracle Always Free VM primer + Render fallback; tanpa analitik; launch quality-gate. Detail: [docs/decisions.md](docs/decisions.md).

## Disclaimer

Not financial advice. ExitRay menyajikan data on-chain dan model deterministik. Estimasi AMM mengasumsikan constant-product dan tidak memperhitungkan reaksi pasar lain. `UNKNOWN` berarti data tidak tersedia/terverifikasi — bukan berarti aman.
