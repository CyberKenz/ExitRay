# Desain API — ExitRay

Ringkasan implementasi dari dokumen desain §6. Spesifikasi OpenAPI 3.1 lengkap (`packages/contracts/openapi.yaml`) dibuat pada Minggu 2 dan menjadi sumber kebenaran tipe client.

## Endpoint

| Method & Path | Fungsi | Sukses |
|---|---|---|
| `GET /v1/tokens/{mint}/report?chain=<id>&depth=auto\|light\|deep&refresh=bool` | Laporan exit-risk terbaru. `chain` wajib untuk alamat EVM (`0x...`); tanpa `chain` default `solana`. Registry: `config/chains.yaml`, desain: [chains.md](chains.md) | 200 + `ETag` |
| `POST /v1/scans` `{mint, depth}` + `Idempotency-Key` opsional | Antrekan scan async | 202 `{scan_id, status}` |
| `GET /v1/scans/{scan_id}` | Status scan | 200 |
| `GET /v1/scans/{scan_id}/stream` | Progres SSE | 200 `text/event-stream` |
| `GET /v1/tokens/{mint}/history?window&granularity&limit&cursor` | Time series untuk drift (planned, belum tersedia) | 200 |
| `GET /v1/tokens/{mint}/holders?limit&cursor` | Holder snapshot terbaru (planned, belum tersedia; data holder tersedia di payload report) | 200 |
| `GET/POST /v1/watchlist` (header `X-Device-Id`) | Daftar/tambah watchlist | 200/201 |
| `DELETE /v1/watchlist/{mint}` | Hapus watchlist | 204 |
| `POST /v1/share` `{scan_id}` | Simpan hasil scan selesai, buat link publik | 200 |
| `GET /v1/share/{scan_id}` | Ambil hasil share publik | 200 |
| `GET /v1/share/mint/{mint}` | Ambil share publik berdasarkan mint (Solana-only) | 200 |
| `GET /v1/quota` (header `X-Device-Id`) | Status kuota deep scan device | 200 `{global, device}` |
| `GET /v1/health` | Status sistem | 200 |

Konvensi: timestamp UTC ISO 8601; `snake_case`; nominal token sebagai raw string; field tak tersedia = `null` + status modul terkait (`ok|partial|unknown|error`), tidak pernah hilang diam-diam.

## Bentuk Respons Report (Inti)

```json
{
  "meta": { "mint": "...", "generated_at": "...", "depth": "deep",
            "confidence": { "score": 0.78, "grade": "medium", "reasons": ["..."] } },
  "modules": { "pool": "ok", "security": "ok", "distribution": "ok",
               "amm_stress": "ok", "cohort": "partial", "drift": "partial" },
  "token": { "symbol": "EXMPL", "decimals": 6, "holder_count": null,
             "holder_count_status": "unknown" },
  "pool": { "address": "...", "dex": "raydium", "model_type": "cpmm",
            "price_usd": 0.004, "liquidity_usd": 1200000 },
  "distribution": { "top1_pct": 7.5, "top3_pct": 15.625, "top5_pct": 18.75,
                    "gini_sample": 0.67, "hhi_sample": 1880, "ecr5": 1.0 },
  "amm_stress": { "model": "cpmm_xyk_waterfall", "scenarios": ["..."] },
  "cohort": { "status": "partial", "clusters": ["..."] },
  "drift": { "status": "partial", "windows": ["..."] },
  "flags": ["..."],
  "risk": { "index": 66, "band": "elevated", "confidence": 0.78, "components": ["..."] }
}
```

Contoh payload lengkap (termasuk skenario AMM, cluster, drift, evidence) ada di dokumen desain §6.4 dengan koreksi §7.10.

## Error RFC 9457

Semua error: `Content-Type: application/problem+json` dengan member standar `type/title/status/detail/instance` + extension `code`, `retry_after_s`, `errors[]`.

| Code | HTTP | Kapan |
|---|---|---|
| `INVALID_MINT` | 400 | Base58/panjang salah atau bukan mint |
| `INVALID_EVM_ADDRESS` | 400 | Alamat EVM salah format/checksum EIP-55 (ADR-0007, belum diimplementasikan) |
| `CHAIN_REQUIRED` | 400 | Alamat EVM tanpa parameter `chain` (jalur eksplisit lama; jalur utama sekarang auto-detect) |
| `CA_NOT_RECOGNIZED` | 404 | Alamat valid formatnya tetapi tidak ada pool di chain manapun yang didukung (auto-detect gagal) |
| `CHAIN_UNSUPPORTED` | 400 | Chain tidak ada di registry / fitur chain belum didukung |
| `MINT_NOT_FOUND` | 404 | Mint tidak ada di chain |
| `SCAN_IN_PROGRESS` | 409 | Deep scan sama berjalan; sertakan `scan_id` |
| `DEEP_QUOTA_EXCEEDED` | 429 | Kuota device/global habis |
| `RATE_LIMITED` | 429 | Rate limit endpoint |
| `DEVICE_REQUIRED` | 401 | Watchlist tanpa `X-Device-Id` valid |
| `WATCHLIST_LIMIT_REACHED` | 409 | > 3 token per device |
| `WATCHLIST_NOT_FOUND` | 404 | Hapus token yang bukan milik device |
| `SHARE_NOT_FOUND` | 404 | Scan share tidak ada atau kedaluwarsa |
| `SHARE_UNAVAILABLE` | 409 | Scan selesai tanpa hasil tersimpan |
| `PROVIDER_UNAVAILABLE` | 503 | Tidak ada data segar maupun cache |
| `INTERNAL_ERROR` | 500 | Bug; tanpa stack trace ke client |

Token valid tanpa pool bukan error: 200 dengan `pool: null` dan modul terkait `unknown`.

## Kontrak Watchlist & Share

`X-Device-Id` wajib berisi identifier acak milik device (maks 256 karakter). Server hanya menyimpan SHA-256 hash-nya dan tidak pernah mengembalikan hash maupun nilai mentah.

- `GET /v1/watchlist` → `{items: [{mint, alias, added_at}], count, limit: 3}`, header `Cache-Control: private, no-store`.
- `POST /v1/watchlist` `{mint, alias?}` → 201 `{item, created: true}` untuk entri baru, 200 `{item, created: false}` bila mint sudah ada (alias diperbarui). Alias maks 60 karakter. Batas 3 token ditegakkan dalam transaksi Postgres dengan advisory lock, jadi dua request paralel tidak bisa melewati batas.
- `DELETE /v1/watchlist/{mint}` → 204 tanpa body; 404 `WATCHLIST_NOT_FOUND` bila tidak ada.
- `POST /v1/share` `{scan_id}` → 200 `{scan_id, mint, created_at, expires_at, share_url}`. Hasil scan disimpan (`share_links.result`) sehingga link tetap hidup setelah API restart. `share_url` menunjuk halaman web `/s/{mint}`.
- `GET /v1/share/{scan_id}` → 200 `{scan_id, mint, result, created_at, expires_at, share_url}` dengan `Cache-Control: public, max-age=60`; 404 bila tidak ada atau kedaluwarsa.
- `GET /v1/share/mint/{mint}` → envelope yang sama (report di `result`), dicari berdasarkan mint Solana; alamat EVM → 400 `EVM_NOT_SUPPORTED`, tidak ada share → 404 `SHARE_NOT_FOUND`.
- `GET /v1/quota` → 200 `{global: {used, limit, remaining}, device: {used_daily, limit_daily, remaining_daily, ...}}`; header `X-Device-ID` wajib.
- Bila database tidak dapat dihubungi, endpoint mengembalikan 503 `PROVIDER_UNAVAILABLE`; tidak ada respons sukses palsu.

## Paginasi & Versioning

- Cursor opaque base64url `{t, i}`; ordering `(captured_at DESC, id DESC)`; `limit` default 50, maks 100; response selalu `next_cursor` + `has_more`. Tidak ada offset pagination (data append-only).
- Versioning: tambah field opsional = minor di `/v1`; hapus/rename/ubah makna = `/v2`. Deprecation minimal 90 hari dengan header `Deprecation`/`Sunset`.
- `model_version` dan `config_version` selalu ada di `meta` agar laporan lama dapat direproduksi.

## Rate Limit & Cache

| Endpoint | Limit | Cache |
|---|---|---|
| `GET /report` | 60/mnt, 600/jam per IP | `max-age=30, SWR=60`, `ETag` → 304 |
| `POST /scans` | 20/jam per IP; 3/jam + 10/hari per device; global 15/hari | — |
| `GET /history`, `/holders` (planned) | 60/mnt per IP | `max-age=60` |
| `GET /watchlist` | 20/mnt per IP | `private, no-store` |
| `GET /health` | 120/mnt | `no-store` |

Header: `RateLimit-*` dan `Retry-After` pada 429.

## Kontrak SSE

Event: `stage` (progres), `module` (status per modul), `done` (berisi `report_url`), `error` (berisi `code` + `retry_after_s`). Heartbeat `: ping` tiap 15 dtk; koneksi maks 120 dtk; `Last-Event-ID` untuk replay 50 event terakhir; gagal 2× → client polling dengan backoff.
