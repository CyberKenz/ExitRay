# Audit Full-System — 2026-12-10

Status: **BELUM LAYAK LAUNCH** — 0 blocker eksploitasi, 5 high terverifikasi, 14 medium, 9 low. Perbaikan high di bawah adalah syarat launch.
Scope: seluruh repo — frontend (`apps/web`), backend/API (`apps/api`), database, infra/CI, config, tests, docs.
Metode: 4 lane audit paralel (frontend arbiter, backend arbiter, security langsung oleh orchestrator karena subagent model tidak tersedia, tests/docs langsung) + spot-check orchestrator pada klaim menentukan + gate kalibrasi oleh orchestrator. Repo bukan git, jadi review berbasis diff tidak mungkin; audit dilakukan whole-tree terhadap `AGENTS.md` (standar) dan `docs/` (spesifikasi).
Catatan gate: subagent oracle gagal dispatch 2 kali (free usage limit / model unavailable). Gate kalibrasi dilakukan orchestrator dengan spot-check kode; keterbatasan ini dicatat apa adanya.

## Ringkasan gate (bukti perintah hari ini)

| Gate | Hasil | Bukti |
|---|---|---|
| Frontend `npx tsc --noEmit` | PASS exit 0 | dijalankan berulang hari ini |
| Frontend `npm test` | PASS 13/13 | i18n + guards |
| Frontend `npm run build` | PASS exit 0 | terakhir setelah cleanup tap-highlight |
| Backend `pytest -q` | PASS 98 passed, 3 skipped | skip = postgres_store butuh `EXITRAY_TEST_DATABASE_URL` |
| Coverage domain | 62% line | `risk.py` 92%, `validation.py` 99%, `amm.py` 13%, `concentration.py` 23%, `cohort.py` 28% |
| CSP prod (nonce) | PASS | nonce header = nonce script dalam satu respons, tanpa `unsafe-eval` |
| Secret scan grep src | PASS | 0 literal secret di `apps/api/src` + `apps/web/app` |

## HIGH (terverifikasi di kode)

### H-01 — fee_bps dan pool_type hardcoded di deep scan
`apps/api/src/exitray/application/deep_scan.py:79` — `fee_bps = 25` dengan komentar "production reads from pool"; baris 86 `pool_type="cpmm"` juga hardcoded. Simulasi waterfall AMM salah untuk pool non-0.25% / non-CPMM. Fix: baca fee dari pool/config; tidak tersedia → `unknown`, bukan tebakan.

### H-02 — Drift baseline selalu 50, bukan unavailable
`apps/api/src/exitray/domain/risk.py:211` — `drift_score = Decimal(50)` untuk semua kasus tanpa histori, padahal komponen lain memakai pola `None` + alasan + penalty (security unknown, baris 206). Melanggar prinsip UNKNOWN di file yang sama dan `docs/risk-engine.md` (window tanpa pembanding → unavailable). Fix: skor `None` + penalty `drift_unknown` saja.

### H-03 — Registry klasifikasi alamat hardcoded, sebagian placeholder
`apps/api/src/exitray/adapters/classification.py:13-49` — set CEX/LP_VAULT/BURN hardcoded; komentar baris 11-12 mengakui versi MVP, padahal `docs/data-model.md` mensyaratkan load dari tabel `known_addresses`. Beberapa alamat tampak placeholder (mis. pola `8888...`, `CoinbaseWallet111...`) — risiko salah klasifikasi holder. Fix minimal: verifikasi/hapus alamat placeholder; load DB sebagai pekerjaan lanjutan terpisah.

### H-04 — Coverage domain 62% vs gate AGENTS.md 90%/85%
CI `.github/workflows/ci.yml:60` memasang `--cov-fail-under=60` line-only (tanpa branch), terukur 62%. Modul rumus yang paling wajib teruji justru terendah: `amm.py` 13%, `concentration.py` 23%, `cohort.py` 28%. Komentar CI mencatat baseline 62% secara jujur, tetapi gate tetap di bawah standar repo. Fix: tambah test untuk amm/concentration/cohort, naikkan fail-under bertahap, ukur branch.

### H-05 — Gate frontend CI tidak berjalan di root workflow
`.github/workflows/ci.yml:62-87` job web hanya audit+typecheck+build. Step `npm test` dan `npm run a11y` hanya ada di `apps/web/.github/workflows/ci.yml` yang inert (GitHub hanya membaca workflow di root repo). Fix: pindahkan step test+a11y ke job web root, hapus workflow bersarang.

## MEDIUM (terverifikasi)

Frontend:
- M-01 Guard home lemah: `app/page.tsx:130` hanya cek `"modules" in body`, tidak memakai `isReport` dari `lib/guards.ts` (halaman share memakai `isShareEnvelope`). `modules: null` lolos dan dapat crash saat render.
- M-02 Tidak ada scroll ke `#card-risk` setelah scan; fokus hanya ke `#status-line` (`app/page.tsx:150`). Report di bawah fold pada mobile.
- M-03 `components/ReportCards.tsx:321` — `aria-labelledby="card-risk"` menunjuk section itu sendiri; judul ber-id `card-risk-title` (baris 323). Seharusnya menunjuk judul.
- M-04 Estimasi `reserve_base` asumsi CPMM 50/50 (`deep_scan.py:65-70`) — salah untuk pool tidak simetris/CLMM.

Backend/API:
- M-05 Slot window cohort hardcoded 100 (`domain/cohort.py:49-53`) mengabaikan config `slot_window`/`time_window_s` di `config/risk.yaml`.
- M-06 Prioritas auto-detect EVM hardcoded (`api/main.py:414`), bukan dari registry `config/chains.yaml` seperti disyaratkan `docs/chains.md`.
- M-07 State scan/quota/rate-limit in-memory (`api/main.py:174`, `application/quota.py:1`): benar untuk single-instance MVP, rusak pada multi-worker. Sudah diakui komentar kode ("Redis in production") — syarat sebelum scale-out, bukan sebelum launch single-instance.

Security/DB/infra:
- M-08 Helius API key di URL query (`adapters/helius.py:25`): exception httpx dapat membawa URL berisi key ke log. Fix: header auth bila didukung, atau redaksi URL pada error path.
- M-09 Dev compose api build context salah (`infra/docker-compose.yml:33` `build: ../apps/api`) vs Dockerfile yang butuh root context. Prod compose benar. `compose up` dev untuk api akan gagal build.
- M-10 Alembic tidak ada: skema dari `SCHEMA_SQL` bootstrap (`worker/snapshot_writer.py:17`) + SQL manual `worker/migrations/002,003`. File `001_initial_schema.sql` yang dirujuk 002 tidak ada. Semua aditif `IF NOT EXISTS`, tidak ada operasi destruktif — risiko operasional rendah, drift standar tetap dicatat.
- M-11 Web Dockerfile tanpa `.dockerignore` (tidak ada di repo): `COPY . .` ikutkan `.env.local`/`.next`/`node_modules` ke build context; run stage copy ganda (`.next` penuh + standalone menimpa) belum teruji sejak edit standalone.

Tests/docs:
- M-12 `docs/api.md:13-14` mendokumentasikan `GET /v1/tokens/{mint}/history` dan `/holders` yang tidak ada route-nya di kode (holders hanya di dalam payload report, `main.py:815`).
- M-13 `docs/api.md` tidak mendokumentasikan `GET /v1/quota` (`main.py:912`) dan `GET /v1/share/mint/{mint}` (`main.py:1157`, dipakai frontend).
- M-14 `docs/testing.md:44` klaim respx/vcrpy + `scripts/record_fixtures.py` + fixture DexScreener/RugCheck/RPC: tidak ada dependency, script tidak ada (hanya `backtest_amm.py`), fixture hanya 6 file (GeckoTerminal pools, GoPlus, Honeypot.is untuk Base/BSC).

## LOW

- `.hero-sub` masih Blue Screen untuk body text (`globals.css:627`) — glyph fallback campur font.
- CORS `allow_methods` hanya GET/POST (`main.py:160`) padahal ada `DELETE /v1/watchlist/{mint}`; preflight DELETE lintas origin akan gagal (frontend belum memakai watchlist).
- CORS `allow_headers=["*"]` (`main.py:161`) — origin sudah dibatasi env, dampak kecil.
- `DEVICE_SECRET` dimuat tapi tidak dipakai (`config.py:29,45`); `hash_device_id` SHA-256 polos (`application/drift.py:12`) tanpa pepper seperti diklaim `.env.example:13`.
- Dead config: `BIRDEYE_API_KEY` dan `REDIS_URL` dimuat (`config.py:20,28`) tanpa pemakaian di src.
- Default `DATABASE_URL` berisi password dev di kode (`config.py:19`) — hanya untuk dev, prod override via env.
- `risk_index` disimpan INTEGER di `snapshots`/`drift_snapshots` padahal domain memakai Decimal — kehilangan presisi saat persistensi.
- `docs/testing.md:13,46` menyebut testcontainers; realita CI memakai postgres service container. Fungsional setara, klaim alat meleset.
- `docs/testing.md:81` bukti "56 passed" basi (sekarang 98 passed/3 skipped); `docs/api.md:9` nama param `{address}` vs kode `{mint}`.

## Laporan lane belum terverifikasi orchestrator

Item berikut berasal dari lane frontend/backend dan belum di-spot-check satu per satu; perlakukan sebagai dugaan berdasar, bukan fakta terverifikasi:
- Frontend: fokus hilang saat loading scan (input readOnly), refetch share saat ganti bahasa, fetch tanpa AbortController/timeout, footer sources hardcoded Inggris, SSR locale selalu "en" (flash ID), subset error-code mapping di `lib/i18n.ts` (kode seperti `CHAIN_REQUIRED`, `RATE_LIMITED`, `DEVICE_REQUIRED` jatuh ke detail mentah), field EVM security hilang dari tipe frontend (`transfer_pausable`, `is_blacklisted`, `cannot_sell_all`, `slippage_modifiable`).
- Backend: heuristic cohort menyimpang dari rumus `docs/risk-engine.md` §3; prefix network GeckoTerminal per chain belum terverifikasi; LP lock V2 GoPlus butuh fixture tambahan; rate limit per-endpoint `docs/api.md` belum ditegakkan (hanya bucket global per-IP).
- Klaim lane frontend yang DITOLAK setelah verifikasi: error share mentah (aktual memakai `renderErrorMessage`, `app/s/[mint]/page.tsx:131`), inert hilang (ada di `NavPill.tsx:91`), ticker tanpa tabindex (ada di `MetricsTicker.tsx:147`), hero share title 3x (aktual mint terpotong), hamburger mobile hilang (tampil ≤768px, terverifikasi screenshot).

## Yang sudah benar (terverifikasi)

- Layering ports/adapters disiplin; domain hanya stdlib+Decimal; tidak ada import adapter dari `api/`.
- UNKNOWN konsisten di risk engine (kecuali drift H-02): data hilang → `None`/`unknown` + penalty confidence, tidak ada label aman/scam, tidak ada default 0 untuk skor komponen.
- Uang/token Decimal di domain; float hanya turunan presentasi.
- Semua error API RFC 9457 `application/problem+json` tanpa stack trace ke client.
- Validasi CA Solana (Base58, 32 byte, mint) sebelum provider call; validasi EVM EIP-55.
- Budget-aware: quota counter, circuit breaker, coalescing, TTL cache, cap Top-20 terimplementasi.
- SQL terparameterisasi (tidak ditemukan f-string SQL); egress hanya ke host provider konstanta; tidak ada fetch URL user.
- Device token watchlist disimpan SHA-256 hash (`device_hash`), bukan token mentah.
- Secret hygiene: `repr=False` untuk field secret, `.env.example` placeholder kosong, gitleaks di CI, pre-commit hook menolak env file, tidak ada literal secret di src.
- Container non-root (api `appuser`, web `node`); prod compose mewajibkan secret via env `:?` dan tidak mengekspos port postgres/redis.
- Frontend: share envelope `body.result` + guards, CSP nonce middleware (prod tanpa `unsafe-eval`), hero sebelum About, tap-highlight cleanup — semua terverifikasi sesi ini.

## Verdict launch

Belum layak launch sampai H-01 sampai H-05 selesai. Urutan perbaikan minimum:
1. H-02 drift → unavailable (perubahan kecil, dampak data correctness langsung).
2. H-01 fee/pool_type dari pool atau config, fallback unknown.
3. H-05 pindahkan test+a11y ke job web CI root.
4. H-03 bersihkan alamat placeholder klasifikasi; load DB menyusul.
5. H-04 tambah test amm/concentration/cohort, naikkan gate bertahap (ratchet yang sudah ada di komentar CI dipertahankan).

Boleh menyusul setelah launch: Alembic (M-10), Vitest/E2E suite, implementasi atau penghapusan endpoint history/holders dari docs (M-12), dokumentasi quota/share-mint (M-13), Helius header auth (M-08), perbaikan dev compose (M-09, cepat), CORS DELETE (low), fixture provider per chain baru.

## Unverified

- Integration Postgres (3 test skip lokal; berjalan di CI dengan service container).
- Fixture kontrak untuk chain registry non-live (ethereum, robinhood, arc, hyperevm, ink, elysium) dan klaim "perlu verifikasi" di `docs/chains.md`.
- Angka budget provider di `docs/architecture.md` vs limit aktual provider (Helius free tier, GeckoTerminal).
- Retention pruning snapshot (7d/30d/90d/1y di `docs/data-model.md`) dan drift windowed flags — lane backend melaporkan belum terimplementasi; belum diverifikasi orchestrator.
- Docker build aktual dari dev compose dan web Dockerfile standalone (analisis statis saja).
- Item lane belum terverifikasi pada bagian di atas.
