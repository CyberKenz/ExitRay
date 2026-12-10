# Roadmap Implementasi ≤ 6 Minggu — ExitRay

Ringkasan implementasi dari dokumen desain §13. Launch ditentukan quality gate, bukan tanggal mati (Q14).

## Milestone

| Minggu | Tema | Deliverable demo | Acceptance evidence |
|---|---|---|---|
| 1 | Fondasi + snapshot writer | Monorepo, compose dev, skema DB+migrasi, seed `known_addresses`, scheduler snapshot, CI | CA discan → snapshot tersimpan; CI hijau |
| 2 | Light report E2E | Pool kanonis, harga/reserve, authority/LP, `GET /report?depth=light`, cache+coalescing, hero frontend | Cold light p95 ≤4 dtk (10 token); cache hit = 0 provider call |
| 3 | Deep scan + AMM | Holders Top-20, klasifikasi, konsentrasi, simulator waterfall, scan async + SSE, quota counter | Golden test EXMPL cocok; deep p95 ≤25 dtk |
| 4 | Cohort + risk engine | Funding/slot, skor cluster, Risk Index+confidence, evidence, contract+property tests | Audit manual 10 token; Hypothesis hijau |
| 5 | Drift + watchlist + UI | Scheduler hot/watch, delta 1h/6h/24h, flag silent-bleed, watchlist anonim, share link, mobile | Drift nyata setelah ≥24 jam; E2E-01…06 hijau |
| 6 | Hardening & launch | Backtest ≥30 tx, load test, audit WCAG, checklist keamanan, ToS, deploy prod | NFR terverifikasi; rollback teruji; `/health` hijau |

### Status M6 (9 Des 2026)

- [x] Audit WCAG: `npm run a11y` 0 critical/serious pada idle dan laporan penuh (390px, reduced motion). Bukti `apps/web/artifacts/report-mobile.png`.
- [x] Load test ASGI 100 konkuren; matriks 30 skenario mesin risiko; header keamanan + rate limit per IP in-process; CI web build + gitleaks.
- [x] Persistensi watchlist/share: Postgres `watchlist` + `share_links.result`, batas 3 token lewat advisory lock, link share bertahan setelah restart; bootstrap `python -m exitray.worker.bootstrap`. Bukti: 13 contract test + 3 integration test Postgres nyata.
- [x] Backtest AMM ≥30 tx nyata (gate `docs/testing.md`): **lulus lokal 2026-12-09** — 32 sell unik Raydium CPMM via Helius (key hasil rotasi), median error ~0pp ≤2pp. Artefak `apps/api/artifacts/backtest-amm-2026-12-09.json`. Ekstraksi ketat (sell tunggal bersih); routing kompleks di luar cakupan gate ini.
- [ ] Deploy staging→prod + rollback teruji: artefak siap (`apps/api/Dockerfile`, `apps/web/Dockerfile`, `infra/docker-compose.prod.yml`); menunggu kredensial registry/host.
- [ ] Verifikasi ToS provider (lihat `docs/compliance.md`).

**Critical path:** snapshot writer (M1) → drift (M5). API key Helius selesai sebelum M3. Review ToS adalah gate M6.

## Estimasi

1 developer: 5 dev-days/milestone, total 30 dev-days, buffer 0 — item Should turun ke backlog bila meleset, milestone berikutnya tidak digeser. 2 developer: A backend/data, B frontend/testing/ops mulai M2.

## Backlog

**Must:** validasi CA; pool/authority/LP/Top-20/klasifikasi/konsentrasi; AMM stress-test + ECR; Risk Index + evidence + confidence + YAML; cohort 3 heuristik; snapshot writer + flag drift; one-page UI + state UNKNOWN; REST `/v1` + rate limit.

**Should:** fresh-wallet ratio; creator/deployer; cohort timeline chart; grafik drift; watchlist; OG image.

**Won't (MVP):** holder count/growth, EVM, full wallet graph, akun, alert, public API, screener/feed, eksekusi transaksi.

## Risk Register (Ringkas)

| ID | Risiko | Mitigasi | Trigger |
|---|---|---|---|
| R-01 | ToS provider melarang | Review gate M6; fallback provider | ToS berubah |
| R-02 | Kredit Helius habis | Quota counter; Mode B→C otomatis | 80% budget |
| R-03 | False positive cohort | Registry CEX; strength 0,25; confidence | Presisi audit <0,6 |
| R-04 | Snapshot writer terlambat | Ship M1; label "history building" | Demo M1 gagal |
| R-05 | RPC publik dibatasi | Helius primer; UNKNOWN jujur | 403/429 berulang |
| R-06 | CPMM meleset di CLMM | Label lower-bound; backtest | Error >5pp |
| R-07 | Hosting free sleep/kapasitas | Oracle VM primer; Render fallback | Cold start >10 dtk |
| R-08 | Salah pool kanonis | Ranking likuiditas; tampilkan pool_count | Laporan user |
| R-09 | Scope creep | Non-goals; review tiap milestone | Item Won't masuk sprint |
| R-10 | 1 dev overload | Potong Should, bukan critical path | Slip >2 hari |

## Definition of Done

**Per PR:** test perilaku baru hijau; lint/typecheck bersih; tanpa secret; perubahan ambang menaikkan `config_version`; perubahan API memperbarui OpenAPI; tidak ada silent-zero.

**Per milestone:** demo dapat dijalankan orang lain dari README ≤10 menit; evidence tercatat (log/screenshot/hasil test).

**Release:** NFR latensi terverifikasi; backtest AMM tercatat; WCAG 0 critical/serious; checklist keamanan + ToS selesai; deploy staging→prod satu tag image; rollback teruji; alert kuota 80%/95% aktif; disclaimer + atribusi tampil.
