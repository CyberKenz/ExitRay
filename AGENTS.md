# AGENTS.md — Instruksi Agent untuk Repo ExitRay

Baca sebelum mengubah kode apa pun. Dokumen acuan: `docs/` (indeks di `README.md`).

## Prinsip yang Tidak Boleh Dilanggar

1. **`UNKNOWN ≠ aman`.** Komponen data hilang → status `unknown`, confidence turun. Dilarang default 0, dilarang label "AMAN"/"SCAM".
2. **Read-only.** Tanpa wallet connect, tanpa private key, tanpa eksekusi transaksi, tanpa URL dari user.
3. **Budget-aware.** RPC adalah sumber daya paling langka. Hormati quota counter, TTL cache, cap Top-20, dan coalescing. Jangan menambah panggilan provider tanpa memperbarui perhitungan budget di `docs/architecture.md`.
4. **Tanpa secret di client/log/repo.** API key hanya di env backend. Jangan pernah menulis secret ke file yang ter-commit atau ke log.
5. **Uang/token memakai `Decimal`/raw string**, bukan `float`. Float hanya untuk persentase turunan di lapisan presentasi.

## Arsitektur (Ports & Adapters)

| Lapisan | Boleh import | Dilarang |
|---|---|---|
| `domain/` | stdlib, `decimal` | `httpx`, `sqlalchemy`, `fastapi`, `redis`, adapter apa pun |
| `ports/` | `domain` | Adapter konkret |
| `application/` | `domain`, `ports` | Adapter konkret, FastAPI |
| `adapters/` | `domain`, `ports`, library eksternal | `api/` |
| `api/` | `application`, `domain` | Adapter langsung |
| `worker/` | `application`, `ports` | Logika rumus (pakai `domain`) |

Swap provider (mis. GeckoTerminal → DexScreener) hanya menyentuh satu file adapter. Rumus domain harus dapat diuji tanpa network/DB.

## Konvensi

- Python 3.12: `ruff` + `mypy --strict` pada `domain/` dan `application/`; type hints wajib.
- TypeScript: `strict`, tanpa `any` tanpa komentar alasan; tipe API digenerate dari OpenAPI.
- API JSON `snake_case`; field nullable eksplisit (`null` ≠ hilang).
- Error keluar selalu RFC 9457 (`application/problem+json`); stack trace tidak pernah ke client.
- Commit Conventional Commits; satu PR = satu concern.
- Migrasi DB via Alembic; migrasi destruktif wajib PR terpisah + catatan rollback.

## Konfigurasi

- Semua ambang/bobot/TTL risiko hanya di `config/risk.yaml`. Perubahan wajib menaikkan `version`.
- Jangan hardcode ambang risiko di kode. Jangan hardcode endpoint/field/limit provider dari ingatan — verifikasi di dokumentasi resmi; tulis `perlu verifikasi` bila ragu.

## Testing (Gate Merge)

1. Rumus baru wajib unit test + property test (Hypothesis) untuk invariansi di `docs/testing.md`.
2. Endpoint provider baru wajib contract fixture.
3. Coverage domain ≥ 90% line / ≥ 85% branch; backend total ≥ 80%.
4. Worked example EXMPL di `docs/risk-engine.md` adalah golden test — jangan ubah angka tanpa memperbarui dokumen dan test bersamaan.

## Keamanan

- Validasi CA Solana sebelum provider call apa pun (Base58, 32 byte, mint account).
- Egress hanya ke allowlist host provider; tidak ada fetch ke URL dari user.
- SQL berparameter penuh; `dangerouslySetInnerHTML` dilarang.
- Device token watchlist: server hanya menyimpan SHA-256 hash.

## Alur Kerja

1. Kerjakan sesuai milestone di `docs/roadmap.md`; snapshot writer adalah critical path dan tidak boleh digeser.
2. Item di luar scope MVP (screener, EVM, akun, holder count) ditolak kecuali keputusan diubah tertulis di `docs/decisions.md`.
3. Selesai = test hijau + bukti (output test/screenshot), bukan klaim lisan.
