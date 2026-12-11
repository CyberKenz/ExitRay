# ExitRay — Render Free Tier Deployment Guide (Bahasa Indonesia)

## Kenapa Render?

| Faktor | SnapDeploy | Render Free Tier |
|--------|------------|------------------|
| **Kartu Kredit** | Diperlukan | **Tidak diperlukan** |
| **Sleep** | 15 menit idle → 60s cold start | **15 menit idle → ~1 menit cold start** |
| **PostgreSQL** | Termasuk | **Gratis 30 hari saja**, lalu $7/bulan |
| **Deploy** | Container registry | **GitHub auto-deploy** |
| **Biaya** | Free tier terbatas | **Free tier tanpa expired** (web service + worker) |
| **Region** | US/EU | **Singapore** (dekat Indonesia) |

**Kesimpulan**: Cocok untuk MVP/prototyping. **Perhatian**: PostgreSQL gratis hanya 30 hari. Untuk production, gunakan **Neon** (free tier persistent) atau **Supabase** sebagai database eksternal.

---

## Arsitektur di Render

```
┌─────────────────────────────────────────────────────────────┐
│  Render Free Tier (Singapore Region)                       │
├─────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
│  │  Web Service │  │   Worker     │  │   Worker     │      │
│  │  exitray-api │  │  scheduler   │  │    drift     │      │
│  │  (FastAPI)   │  │  (15 menit)  │  │ (1h/6h/24h)  │      │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
│         │                 │                 │               │
│         └─────────────────┼─────────────────┘               │
│                           ▼                                 │
│                  ┌──────────────┐                           │
│                  │ PostgreSQL   │                           │
│                  │ (30 hari gratis)                         │
│                  │ Atau: Neon/  │                           │
│                  │ Supabase     │                           │
│                  └──────────────┘                           │
└─────────────────────────────────────────────────────────────┘
```

**Quota Bulanan**: 750 jam **total** dibagi antara Web Service + Worker. Dengan 3 service (1 web + 2 worker), bisa jalan ~250 jam/bulan masing-masing (cukup untuk 24/7 kalau tidak sleep). Tapi **web service akan sleep** setelah 15 menit idle.

---

## Prasyarat

1. **Akun GitHub** (repo public/private)
2. **Akun Render** (daftar di render.com, **tanpa kartu kredit**)
3. **Helius API key** (untuk Solana deep scan)
4. **Domain Vercel** untuk frontend (sudah ada)

---

## Langkah 1: Push ke GitHub

```bash
# Pastikan semua file sudah commit
git add .
git commit -m "feat: add Render deployment config"
git push origin main
```

---

## Langkah 2: Buat Database (Pilih Satu)

### Opsi A: Render PostgreSQL (Gratis 30 Hari Saja)
1. Di Render Dashboard → **New +** → **PostgreSQL**
2. Name: `exitray-db`
3. Plan: **Free** (30-day trial)
4. Region: **Singapore**
5. Catat **Internal Connection String** (format: `postgresql://user:pass@host:port/db`)
6. Ubah ke format asyncpg: `postgresql+asyncpg://user:pass@host:port/db`

### Opsi B: Neon (Free Tier Persistent) — **Direkomendasikan**
1. Daftar di https://neon.tech (tanpa kartu kredit)
2. Buat project → pilih region **Singapore (ap-southeast-1)**
3. Catat connection string → ubah ke `postgresql+asyncpg://...`
4. **Gratis selamanya** (0.5 GB storage, autoscaling)

### Opsi C: Supabase (Free Tier Persistent)
1. Daftar di https://supabase.com
2. Buat project → region **Singapore**
3. Settings → Database → Connection string → Transaction pooler
4. **Gratis selamanya** (500 MB storage)

---

## Langkah 3: Deploy via render.yaml (Infrastructure as Code)

1. Login Render Dashboard
2. **New +** → **Blueprint** → **Connect GitHub repo**
3. Render otomatis detect `render.yaml` di root repo
4. Klik **Apply** → Render buat 4 service:
   - `exitray-api` (Web Service)
   - `exitray-scheduler` (Background Worker)
   - `exitray-drift` (Background Worker)
   - `exitray-db` (PostgreSQL, kalau pilih Opsi A)

---

## Langkah 4: Set Environment Variables (Secret)

Di Render Dashboard, untuk **setiap service** (api, scheduler, drift):

1. Pilih service → **Environment** → **Add Environment Variable**
2. Tambahkan **Secret** (bukan plain text) untuk:

| Variable | Value | Catatan |
|----------|-------|---------|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Dari Neon/Supabase/Render PG |
| `HELIUS_API_KEY` | `xxx` | Dari helius.dev |
| `GO_PLUS_ACCESS_TOKEN` | `xxx` | Opsional, dari gopluslabs.io |
| `DEVICE_SECRET` | `openssl rand -hex 32` | Generate sekali, sama untuk semua service |
| `CORS_ORIGINS` | `https://exitray.vercel.app,https://exitray-git-main-xxx.vercel.app` | Vercel production + preview |
| `CORS_ORIGIN_REGEX` | `https://exitray(-[a-z0-9-]+)?-cyberkenzs-projects\.vercel\.app` | Regex preview Vercel |
| `EXITRAY_PUBLIC_WEB_URL` | `https://exitray.vercel.app` | Frontend URL |
| `WATCH_MINTS` | `EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj` | Mint yang di-watch (pisah koma) |
| `CONFIG_VERSION` | `risk-2026.12.1` | Harus sama dengan config/risk.yaml |

**Penting**: `DEVICE_SECRET` harus **sama** di ketiga service (api, scheduler, drift) supaya quota device hash konsisten.

---

## Langkah 5: Verifikasi Deploy

```bash
# Health check (ganti dengan URL Render kamu)
curl https://exitray-api.onrender.com/health
curl https://exitray-api.onrender.com/healthz

# Test API
curl "https://exitray-api.onrender.com/v1/tokens/EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj/report"

# Test deep scan
curl -X POST https://exitray-api.onrender.com/v1/scans \
  -H "Content-Type: application/json" \
  -H "X-Device-ID: test-device-123" \
  -d '{"mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8KGT8EzCDk31adj"}'
```

**Catatan**: Request pertama setelah idle 15 menit butuh ~60-90 detik (cold start). Render akan show "Waking up..." page.

---

## Langkah 6: Update Frontend (Vercel)

Di Vercel Dashboard → Project → Settings → Environment Variables:

```bash
NEXT_PUBLIC_API_URL=https://exitray-api.onrender.com
```

Redeploy frontend.

---

## Menangani Cold Start (Sleep 15 Menit)

Render free tier **tidak bisa disable sleep**. Solusi:

### Opsi 1: Keep-Warm Cron (GitHub Actions) — Gratis
```yaml
# .github/workflows/keep-warm-render.yml
name: Keep Warm Render

on:
  schedule:
    - cron: "*/10 * * * *"  # setiap 10 menit
  workflow_dispatch:

jobs:
  ping:
    runs-on: ubuntu-latest
    steps:
      - name: Ping API health
        run: |
          curl -fsS --max-time 120 https://exitray-api.onrender.com/health >/dev/null \
            && echo "backend awake" \
            || echo "backend still waking up"
```
**Gratis** (GitHub Actions public repo unlimited minutes).

### Opsi 2: Upgrade Render Plan ($7/bulan)
- Web service **tidak sleep**
- Custom domain, SSL, dll

### Opsi 3: Terima Saja (MVP)
- User pertama wait ~1 menit
- Frontend show loading state "Menghidupkan backend..."

---

## Monitoring & Maintenance

### Logs
```bash
# Di Render Dashboard → Service → Logs
# Atau via CLI (render.com/docs/cli)
render logs -s exitray-api -t web
render logs -s exitray-scheduler -t worker
render logs -s exitray-drift -t worker
```

### Health Checks
```bash
curl -sf https://exitray-api.onrender.com/health
```

### Database (kalau pakai Neon/Supabase)
- Neon: Dashboard → Monitoring → Query stats
- Supabase: Dashboard → Database → Logs

### Update Deploy
```bash
git push origin main  # Render auto-deploy (kalau autoDeploy: true di render.yaml)
```

---

## Biaya

| Service | Free Tier | Setelah Trial |
|---------|-----------|---------------|
| Web Service (API) | 750 jam/bulan, sleep 15 min | $7/bulan (Starter, no sleep) |
| Background Worker | 750 jam/bulan (shared quota) | $7/bulan per worker |
| PostgreSQL (Render) | **30 hari saja** | $7/bulan (Starter) |
| **Neon/Supabase DB** | **Gratis selamanya** | Tetap gratis (limit storage) |

**Estimasi Bulanan (MVP)**:
- Render Web + 2 Worker: **$0** (dalam quota 750 jam)
- Neon Database: **$0** (free tier persistent)
- **Total: $0/bulan**

---

## Troubleshooting

| Masalah | Solusi |
|---------|--------|
| Cold start lama (>2 menit) | Cek logs → pastikan tidak error startup; tambah keep-warm cron |
| Database connection failed | Cek `DATABASE_URL` format asyncpg; cek firewall Neon/Supabase allow Render IP |
| CORS error | Cek `CORS_ORIGINS` & `CORS_ORIGIN_REGEX` match Vercel URL persis |
| Quota device tidak jalan | `DEVICE_SECRET` harus sama di api, scheduler, drift |
| Worker tidak jalan | Cek logs worker; pastikan `DATABASE_URL` & `HELIUS_API_KEY` benar |
| Out of memory | Render free tier 512 MB RAM; kurangi `WATCH_MINTS` atau interval |

---

## Migrasi dari SnapDeploy/Oracle

1. Deploy ke Render (ikuti panduan ini)
2. Verifikasi API health + deep scan jalan
3. Update Vercel `NEXT_PUBLIC_API_URL=https://exitray-api.onrender.com`
4. Test frontend → API integration
5. **Hapus** SnapDeploy service & GitHub Actions `keep-warm.yml`
6. **Hapus** Oracle Cloud VM (kalau sudah buat)

**Rollback**: Biarkan SnapDeploy jalan 24 jam setelah cutover.

---

## File Konfigurasi Render

| File | Fungsi |
|------|--------|
| `render.yaml` | Blueprint Infrastructure as Code (4 service) |
| `apps/api/Dockerfile.render` | Dockerfile API untuk Render |
| `apps/api/Dockerfile.render.worker` | Dockerfile Worker (scheduler + drift) |
| `.env.example` | Template environment variables |
| `.github/workflows/keep-warm-render.yml` | (Opsional) Keep-warm cron via GitHub Actions |

---

## Next Steps untuk Kamu

1. **Daftar Render** (render.com) + **Neon** (neon.tech) — keduanya tanpa kartu kredit
2. **Push repo** ke GitHub
3. **New Blueprint** di Render → connect repo → Apply
4. **Set Environment Variables** di Dashboard (secret)
5. **Update Vercel** `NEXT_PUBLIC_API_URL`
6. **(Opsional) Tambah keep-warm cron** di GitHub Actions