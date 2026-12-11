# Deploy ExitRay ke Tencent EdgeOne Makers

## Prasyarat
- Akun Tencent Cloud (gratis)
- Repository GitHub: `CyberKenz/ExitRay`

## Langkah Deploy

### 1. Buka EdgeOne Makers
1. Buka https://makers.tencentcloud.com/
2. Login dengan akun Tencent Cloud

### 2. Buat Project Baru
```
Dashboard → New Project → Import Git Repository
├── Repository URL: https://github.com/CyberKenz/ExitRay
├── Branch: main
└── Create Project
```

### 3. Konfigurasi Environment Variables
Di project → Environment → Add Variable:

| Key | Value |
|-----|-------|
| DATABASE_URL | `postgresql+asyncpg://...` (Neon URL) |
| HELIUS_API_KEY | `...` |
| DEVICE_SECRET | `...` (32 byte hex) |
| APP_ENV | `production` |
| PYTHONUNBUFFERED | `1` |
| WATCH_MINTS | `...` (opsional) |
| CONFIG_VERSION | `...` (opsional) |

### 4. Deploy
```
Project → Deploy → Deploy Now
```

## Struktur File
```
edgeone.json      # Konfigurasi build & deploy
apps/api/         # Source code FastAPI
config/           # Konfigurasi risk.yaml, chains.yaml
```

## Health Check
```
GET /health
Response: 200 OK
```

## Catatan
- EdgeOne Makers mendukung Python 3.12
- Auto-deploy dari GitHub: `Settings → Deploy → Auto Deploy`
- Database: Gunakan Neon PostgreSQL (gratis)