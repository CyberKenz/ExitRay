# Strategi Testing — ExitRay

Ringkasan implementasi dari dokumen desain §11.

## Piramida & Target

| Lapisan | Alat | Target / gate |
|---|---|---|
| Domain unit | pytest | ≥90% line, ≥85% branch pada `domain/` |
| Application + pipeline | pytest + fake adapter | ≥80% |
| Adapter contract | fixture JSON langsung | 6 fixture (GeckoTerminal pools, GoPlus, Honeypot.is); target 100% endpoint terpakai punya fixture |
| Property-based | Hypothesis | Semua invariansi di bawah |
| Integration | Postgres service container (CI) | Skenario kritis di bawah; lokal skip tanpa `EXITRAY_TEST_DATABASE_URL` |
| Frontend unit | node:test via tsx | 15 test (i18n, guards, error mapping); target Vitest ≥70% komponen kritis belum tercapai |
| E2E | Playwright (a11y script) | axe audit ada; skenario E2E-01..07 belum terimplementasi |
| **Total backend** | — | **≥80%** (bukan 100%) |

## Unit Test Domain

- Setiap rumus di `docs/risk-engine.md` punya test tabel input→output.
- Worked example EXMPL adalah golden test (toleransi USD ±0,5%, persentase ±0,05pp).
- Fungsi skor piecewise diuji di setiap titik ambang dan titik tengah.
- Klasifikasi alamat dan `Decimal` (decimals 0/6/9, raw u64 maksimum).

## Property-Based Invariants (Hypothesis)

| # | Invariansi |
|---|---|
| P-01 | Gini ∈ [0,1]; =0 bila semua sama; invarian terhadap skala |
| P-02 | Transfer kaya→miskin (Pigou–Dalton) tidak menaikkan Gini |
| P-03 | TopN monoton terhadap N; 0 ≤ TopN ≤ 100 |
| P-04 | HHI sample ∈ [10000/n, 10000]; HHI supply LB ≤ HHI sample |
| P-05 | AMM: Δx>0 ⇒ 0<Δy<y; impact monoton terhadap Δx; Δx=0 ⇒ impact 0 |
| P-06 | Waterfall: drained ≤ y; k' ≥ k setelah trade berfee |
| P-07 | ECR pool-sama ≡ Σb_i/x dalam toleransi Decimal |
| P-08 | Risk Index ∈ [0,100]; bobot ternormalisasi = 1; unknown tidak pernah menjadi skor 0 |
| P-09 | Skor cluster ∈ [0,100]; CEX funder ≤ non-CEX untuk pola identik |
| P-10 | Snapshot identik ⇒ delta 0; window kosong ⇒ `null`, bukan 0 |

Counterexample Hypothesis disimpan sebagai regression test eksplisit.

## Contract Test

Fixture respons nyata tersanitasi per endpoint: GeckoTerminal (pools), GoPlus, Honeypot.is — 6 file di `tests/fixtures/` (Base/BSC), dimuat langsung oleh test parser. Belum ada: fixture DexScreener, RugCheck report, dan RPC (`getTokenLargestAccounts`, `getMultipleAccounts`, `getSignaturesForAddress`, `getTransaction`, `getAccountInfo`, `getTokenSupply`); tooling respx/vcrpy dan `scripts/record_fixtures.py` belum ada (target desain). Setiap fixture menguji: field wajib terpetakan; field hilang → `unknown` (bukan exception); tipe tak terduga → error terstruktur.

## Integration Test (Postgres service container)

1. Cold scan end-to-end (fake adapter) → snapshot tersimpan, payload sesuai skema.
2. Request kedua dalam TTL → 0 provider call.
3. 10 request konkuren CA sama → tepat 1 fetch (coalescing).
4. Kuota deep habis → light report + cohort `unknown`.
5. Provider timeout di tengah deep scan → laporan parsial.
6. SSE: urutan stage→module→done; reconnect `Last-Event-ID`.
7. Watchlist: >3 → 409; lintas device → 404.
8. Pruning: snapshot lewat retensi terhapus, yang belum utuh.

## E2E Playwright

| # | Skenario |
|---|---|
| E2E-01 | CA valid → hero verdict tampil (API mock deterministik) |
| E2E-02 | CA invalid/EVM → pesan spesifik, tanpa request scan |
| E2E-03 | Modul UNKNOWN dirender sebagai UNKNOWN, bukan 0 |
| E2E-04 | Streaming SSE: skeleton → modul terisi bertahap |
| E2E-05 | Mobile 390px tanpa horizontal scroll; akordeon keyboard |
| E2E-06 | Share link membuka laporan yang sama |
| E2E-07 | Smoke staging mingguan (struktur saja, bukan angka) |

## Backtest Akurasi AMM

≥30 eksekusi jual nyata dari staging: bandingkan prediksi simulator vs realisasi. Gate: median absolute error ≤2pp untuk sell ≤10% depth (CPMM). Hasil artefak CI mingguan; regresi membuka issue.

**Status 2026-12-09: LULUS lokal** — 32 sell nyata unik (Raydium CPMM POPCAT/BOME via Helius, key hasil rotasi), median error ~0pp, maks <0,000001pp. Artefak: `apps/api/artifacts/backtest-amm-2026-12-09.json`, harness: `apps/api/scripts/backtest_amm.py`. Catatan kejujuran: ekstraksi ketat hanya menerima sell tunggal bersih (multi-hop/agregator disaring), jadi angka ini mengukur akurasi matematika CPMM, bukan jalur routing kompleks. MEW pool menghasilkan 0 sampel (kemungkinan CLMM/multi-hop dominan).

## Bukti Hardening (9 Des 2026)

Semua perintah dijalankan dari repo yang sama; kutip hasil apa adanya.

| Gate | Perintah | Hasil |
|---|---|---|
| Suite backend | `cd apps/api && python -m pytest -q` | 124 passed, 3 skipped (2026-12-10; integration DB butuh env) |
| Coverage domain | `pytest -q --cov=src/exitray/domain --cov-branch` | 94% line+branch (2026-12-10), gate CI fail-under 90 |
| Watchlist/share contract | `python3 -m pytest tests/test_watchlist_api.py tests/test_share_api.py -q` | 13 passed: 401 DEVICE_REQUIRED, 409 limit, 204 hapus, 503 saat DB mati, share durable |
| Persistensi Postgres | `EXITRAY_TEST_DATABASE_URL=postgresql://exitray:exitray@localhost:55432/exitray python3 -m pytest tests/test_postgres_store.py -q` | 3 passed pada Postgres 16-alpine: batas 3, dua add paralel tidak melewati batas, share bertahan tanpa scan_state + expiry |
| Matriks mesin risiko | `python3 -m pytest tests/test_backtest.py -v` | 30 skenario lulus invariansi (bobot, band, confidence, monotonisitas) |
| Load ASGI | `python3 -m pytest tests/test_load.py -v` | 100 request konkuren ≤5 dtk, semua 200 |
| Audit keamanan statis | `python3 -m pytest tests/test_security_audit.py -v` | lulus |
| Typecheck web | `cd apps/web && npm run typecheck` | 0 error |
| Build web | `NEXT_DIST_DIR=.next-build npm run build` | sukses, first load JS 120 kB |
| WCAG | `npm run a11y` (Playwright + axe, dev server 3000) | idle 0 violation (43 rules), laporan penuh 0 violation (46 rules); bukti `apps/web/artifacts/report-mobile.png` |
| Compose prod | `docker compose -f infra/docker-compose.prod.yml config --quiet` | valid |
| Image build + smoke | `docker build -f apps/api/Dockerfile .` + `docker build apps/web` | exit 0; container API `/v1/health` 200 dengan 5 header keamanan dan `risk-2026.12.1` terbaca; container web HTTP 200 |

Catatan kejujuran:

- `test_backtest.py` adalah matriks skenario sintetis yang menjalankan mesin risiko produksi. **Bukan** backtest akurasi pasar. Gate "≥30 eksekusi jual nyata" di atas masih terbuka dan butuh staging + key Helius produksi.
- `test_postgres_store.py` memakai service Postgres 16 di CI. Bukti lokal di tabel dijalankan terhadap container Postgres 16 sementara; tanpa `EXITRAY_TEST_DATABASE_URL` ketiga test ini di-skip.
- `test_load.py` mengukur jalur ASGI (FastAPI, middleware, event loop), bukan latensi provider/RPC. Kapasitas scan nyata belum diklaim.
- Audit WCAG memakai `prefers-reduced-motion: reduce` agar kontras diukur pada state akhir animasi, bukan saat fade-in.

## CI Gates

```
PR → ruff + mypy(strict domain+application) → pytest + coverage gate (domain, fail-under 90) → contract fixtures → web: typecheck + unit test + build + a11y (axe) → gitleaks + pip-audit + npm audit
Merge → build image → staging → smoke → promosi manual ke prod
```
