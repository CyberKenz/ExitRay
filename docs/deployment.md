# Deployment Runbook — ExitRay

Artefak Docker sudah diverifikasi lokal (build exit 0, smoke test lulus).
Langkah di bawah adalah urutan staging sampai prod; jangan lompat ke prod
sebelum gate di `docs/roadmap.md` (Status M6) selesai.

## 1. Prasyarat

Repo-root `.env.local` (jangan di-commit; salin dari `.env.example` lalu isi):

```dotenv
HELIUS_API_KEY=...            # key produksi, terpisah dari staging
DATABASE_URL=postgresql+asyncpg://exitray:...@db-host:5432/exitray
REDIS_URL=redis://redis-host:6379/0
POSTGRES_PASSWORD=...         # dipakai compose
NEXT_PUBLIC_API_BASE=https://api.domain-anda        # di-inline saat build web
EXITRAY_ALLOWED_ORIGINS=https://app.domain-anda
EXITRAY_PUBLIC_WEB_URL=https://app.domain-anda  # dipakai share_url
WATCH_MINTS=<mint1,mint2>     # untuk drift worker
```

Catatan:

- Key provider hanya ada di env backend. Frontend tidak pernah memanggil provider.
- `NEXT_PUBLIC_API_BASE` bersifat build-time: ganti domain berarti rebuild image web.
- Produksi Vercel memakai proxy same-origin: `NEXT_PUBLIC_API_BASE=/api/backend`
  dan `API_PROXY_TARGET=https://<backend>.containers.snapdeploy.app`. Rewrite
  Next (`next.config.ts`) meneruskan `/api/backend/:path*` ke target. Ini
  menghapus CORS dari jalur scan dan membuat halaman 503 "waking up" terbaca.
- Container SnapDeploy free tidur setelah 15 menit idle. Memanggil container
  langsung (termasuk `/health`) tidak membangunkan; yang bekerja hanya
  `POST https://snapdeploy.dev/api/public/wake/<subdomain>`. Route same-origin
  `apps/web/app/api/wake/route.ts` melakukan itu dari server: `GET` memeriksa
  `/v1/version` target (4 dtk; bukan `/health`, yang bisa siap sedikit lebih
  dulu), `POST` mengirim sinyal wake (dedupe 30 dtk).
  Klien (`lib/backend-wake.ts`) menunggu gate ini sebelum memanggil
  `/api/backend`, jadi browser tidak pernah menerima 503 wake page. Wake
  pertama setelah idle ~45-60 detik. Balasan `402` dari platform diteruskan
  sebagai pesan error, bukan polling sampai timeout.
- Untuk staging, pakai key dan database terpisah; jangan pakai key prod.

## 2. Build image (dari root repo)

```bash
docker build -f apps/api/Dockerfile -t exitray-api:$(git rev-parse --short HEAD) .
docker build apps/web -t exitray-web:$(git rev-parse --short HEAD) \
  --build-arg NEXT_PUBLIC_API_BASE="$NEXT_PUBLIC_API_BASE"
```

Build context API **wajib** root repo agar `config/risk.yaml` ikut ke image.
Sudah divalidasi: container API membaca `risk-2026.12.1`.

## 3. Bootstrap database (sekali, sebelum start; aman diulang)

```bash
docker compose -f infra/docker-compose.prod.yml run --rm api \
  python -m exitray.worker.bootstrap
```

Perintah ini membuat skema dasar lalu menerapkan semua file di
`src/exitray/worker/migrations/` secara berurutan (`002_watchlist_drift.sql`,
`003_share_result.sql`, ...). Semua migrasi saat ini idempoten
(`IF NOT EXISTS` / `ADD COLUMN IF NOT EXISTS`), jadi aman dijalankan ulang.
Verifikasi cepat:

```bash
docker compose -f infra/docker-compose.prod.yml exec postgres \
  psql -U exitray -d exitray -c '\dt'
```

Migrasi destruktif wajib PR terpisah + catatan rollback (AGENTS.md).

## 4. Start stack

```bash
docker compose -f infra/docker-compose.prod.yml up -d
docker compose -f infra/docker-compose.prod.yml ps
```

Reverse proxy/TLS (Caddy/Nginx) menghadap `web:3000` dan `api:8000`.
HSTS ditambahkan di proxy, bukan di aplikasi.

## 5. Smoke test

```bash
curl -fsS https://api.domain-anda/v1/health
curl -fsSI https://api.domain-anda/v1/health | grep -i x-content-type-options
curl -fsS https://app.domain-anda | grep -o '<title>[^<]*</title>'
```

Scan satu CA valid dari UI; pastikan:
- band/confidence/Jaminan UNKNOWN tampil sesuai data,
- atribusi GeckoTerminal/RugCheck/Helius terlihat di footer,
- tidak ada error console.

## 6. Rollback

1. Simpan tag image sebelumnya (`exitray-api:<sha>`, `exitray-web:<sha>`).
2. `docker compose ... down` lalu jalankan tag sebelumnya (pin `image:` di compose override).
3. Rollback DB hanya untuk migrasi yang punya catatan rollback; jika tidak ada,
   restore snapshot Postgres.
4. Verifikasi `/v1/health` dan scan ulang satu CA.

Uji rollback di staging **sebelum** promosi prod; catat tanggal di PR deploy.

## Known limitations saat ini

- Rate limit per IP masih in-process; multi-instance butuh Redis.
- `scan_state` masih in-memory: link share tetap hidup setelah restart, tetapi polling scan yang sedang berjalan akan 404.
- Backtest AMM pasar nyata belum dijalankan; lihat `docs/testing.md`.
- WCAG otomatis belum masuk CI; jalankan `npm run a11y` sebelum rilis web.
