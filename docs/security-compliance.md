# Keamanan & Kepatuhan — ExitRay

Ringkasan implementasi dari dokumen desain §10. Checklist ToS terpisah: [compliance.md](compliance.md).

## Model Ancaman

| Aset | Ancaman | Kontrol |
|---|---|---|
| API key provider | Bocor ke client/log/repo | Server-side only, rotasi, scan CI |
| Kuota gratis | Dihabiskan penyerang | Quota gating global + per-device + rate limit |
| Integritas laporan | Pool palsu / data dimanipulasi | Validasi skema, cross-check harga vs reserve, tampilkan provider+timestamp |
| Watchlist | Akses milik device lain (IDOR) | Filter `device_hash` di setiap query; 404 untuk milik orang lain |
| Infrastruktur | SSRF, injection, misconfig | Allowlist egress, SQL berparameter, security headers |

## API Key Server-Side

1. Key hanya di env backend (API + worker); frontend tidak pernah memanggil provider langsung.
2. CI: `gitleaks` pada repo + grep bundle frontend untuk pola `*_API_KEY`/`*_SECRET`; temuan = build gagal.
3. Key staging dan production terpisah. Rotasi per kuartal / saat terindikasi bocor (runbook).
4. Key ditempel sebagai header, bukan query string (query string masuk log proxy). Log tidak pernah mencetak header Authorization.

## Validasi Alamat Token

**Solana (MVP):**

```
1. Trim; kosong → tolak. Diawali "0x" → EVM_NOT_SUPPORTED (pesan khusus).
2. Regex ^[1-9A-HJ-NP-Za-km-z]{32,44}$
3. Base58-decode wajib tepat 32 byte.
4. getAccountInfo: ada, owner = Token Program, punya supply → mint valid.
   (cache 24 jam termasuk negative cache)
```

Tidak ada provider call sebelum langkah 1–3 lolos.

**EVM (Fase 2):** `0x`+40 hex; mixed-case wajib lolos checksum EIP-55; all-lower/all-upper dinormalisasi; checksum salah → tolak.

Input lain: enum tertutup untuk `depth/window/granularity`; `limit` 1–100; `cursor` divalidasi skema; body JSON Pydantic `extra="forbid"`.

## Device Token Watchlist

Client menghasilkan 32 byte acak, dikirim sebagai `X-Device-Id`. Server hanya menyimpan SHA-256 hash. Maks 3 token/device, TTL 30 hari tanpa aktivitas.

## Rate Limiting & Kuota

| Lapis | Mekanisme |
|---|---|
| Per IP | Token bucket Redis + in-process → 429 + `Retry-After` |
| Per device (deep) | 3/jam, 10/hari |
| Global (deep) | 15/hari (Mode B); turun ke Mode C di 80% budget |
| Per provider | Token bucket internal (antrean, bukan error user) |
| Eskalasi | Turnstile (free tier †) hanya saat pola abuse terdeteksi |

IP di-hash (HMAC salt harian) sebelum disimpan; retensi 30 hari.

## SSRF / Injection / XSS / CORS / Headers

| Risiko | Kontrol |
|---|---|
| SSRF | Tidak ada URL dari user; egress hanya allowlist host provider; timeout ketat; tolak IP privat pada resolusi DNS |
| SQL injection | SQLAlchemy berparameter penuh; dilarang string SQL dari input |
| XSS | Escaping React default; `dangerouslySetInnerHTML` dilarang (lint) |
| CORS | Allowlist origin eksplisit; tanpa wildcard; tanpa credentials |
| Headers | CSP `default-src 'self'`, HSTS, `nosniff`, `Referrer-Policy`, `Permissions-Policy` minimal |

## Audit Dependensi

Lockfile wajib ter-commit; `pip-audit` + audit npm di CI (severity ≥ high terjangkau = blokir merge); Dependabot/Renovate mingguan; base image Docker dipin digest dan direbuild mingguan.

## OWASP Top 10 (2021)

| ID | Status | Kontrol utama |
|---|---|---|
| A01 Broken Access Control | Relevan | Filter device_hash; 404 lintas-device |
| A02 Cryptographic Failures | Relevan | TLS; device token di-hash; secret tidak di log |
| A03 Injection | Relevan | SQL berparameter; validasi skema; tanpa URL user |
| A04 Insecure Design | Relevan | Quota gating; UNKNOWN ≠ aman; threat model |
| A05 Misconfiguration | Relevan | Headers; debug mati di prod; error tanpa stack trace |
| A06 Vulnerable Components | Relevan | Audit dependensi CI |
| A07 Auth Failures | Terbatas | Tanpa akun; token 256-bit acak |
| A08 Integrity Failures | Relevan | Lockfile+digest; validasi skema provider; config_version |
| A09 Logging Failures | Relevan | Log terstruktur + alert kuota/error |
| A10 SSRF | Relevan | Allowlist egress |

## Privasi

Tanpa akun/email/wallet/fingerprinting/tracker pihak ketiga di MVP. Yang disimpan: hash device token, hash IP (salt harian), mint yang discan, snapshot publik on-chain.

## Status Hardening (9 Des 2026)

- Header keamanan API: middleware menambahkan `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, dan CSP `default-src 'none'; frame-ancestors 'none'`.
- Rate limit per IP: token bucket in-process, default 600 req/menit (`EXITRAY_RATE_LIMIT_PER_MIN`), balasan RFC 9457 + `Retry-After`. Belum Redis, jadi tidak membatasi lintas worker/instance.
- CORS: allowlist dari `EXITRAY_ALLOWED_ORIGINS` (default localhost:3000), tanpa wildcard.
- CI: job web (npm ci + typecheck + build) dan secret scan gitleaks ditambahkan ke `.github/workflows/ci.yml`.
- WCAG otomatis: `apps/web/scripts/a11y-audit.mjs` (idle + laporan) lulus 0 critical/serious; belum dijalankan di CI (butuh browser + dev server).
- Belum: rate limit Redis/multi-instance, HSTS di proxy, CSP untuk aplikasi web Next, pip-audit di CI, dan persistensi watchlist (endpoint masih stub in-memory).
