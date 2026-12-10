# Keputusan Terkunci — ExitRay (Q1–Q14)

Diputuskan 2026-12-07: user menyetujui semua rekomendasi dokumen desain §14. Mengubah keputusan di bawah wajib mencatat supersesi di file ini + `01-Memory/Decisions.md` (AI-Brain).

## Produk (Q1–Q5)

| ID | Keputusan | Konsekuensi |
|---|---|---|
| Q1 | UI Inggris dan Indonesia (EN/ID), default EN | Supersesi 2026-12-10 (remediasi frontend): copy lewat `lib/i18n.ts` type-safe, `<html lang>` mengikuti locale cookie, dokumen internal tetap Indonesia |
| Q2 | Watchlist anonim maks 3 token/device, tanpa akun | Device token hash; tanpa email/auth; hapus token browser = watchlist hilang |
| Q3 | Cap deep scan Mode B: 15/hari global + 10/hari/device | Quota counter wajib; light report tidak terpengaruh |
| Q4 | Band risiko (`low/moderate/elevated/critical`) + confidence | Tidak ada label absolut; band selalu disertai confidence |
| Q5 | Holder count/growth = `UNKNOWN` di MVP | `holder_count: null` + status eksplisit; tidak ada sumber gratis |

## Data & Teknis (Q6–Q10)

| ID | Keputusan | Konsekuensi |
|---|---|---|
| Q6 | Pool kanonis = likuiditas terbesar; tampilkan `pool_count` + total likuiditas | Tidak ada pemilih pool manual di MVP |
| Q7 | CLMM/DLMM: simulasi sebagai lower-bound berlabel, confidence ≤0,55 | Bonding curve: simulasi mati → `unknown` |
| Q8 | API key Helius staging+prod dibuat Minggu 1 | Blocker Minggu 3 bila belum ada |
| Q9 | Repo privat | CI minutes terbatas; kode tidak terbuka |
| Q10 | Koreksi payload §6.4: Top20 22,575%, Gini sample 0,67, HHI sample ≈1.880 | Angka §6.4 lama tidak dipakai; golden test mengikuti `docs/risk-engine.md` |

## Operasional (Q11–Q14)

| ID | Keputusan | Konsekuensi |
|---|---|---|
| Q11 | Hosting: Oracle Always Free VM primer (Docker Compose), Render+Neon+Upstash fallback | Tim urus patching OS/backup di VM; config hanya env |
| Q12 | Checklist ToS disusun agent, disetujui user sebelum prod | Gate launch Minggu 6; lihat `compliance.md` |
| Q13 | Tanpa analitik di MVP | Tidak ada tracker; metrik internal dari log server saja |
| Q14 | Launch quality-gate (Definition of Done), bukan tanggal mati | Tanggal mundur bila backtest/audit belum hijau |

## Multi-Chain (Q15)

| ID | Keputusan | Konsekuensi |
|---|---|---|
| Q15 | EVM + multi-chain masuk scope bertahap (ADR-0007, diterima owner 2026-12-09): Fase 1 report light mulai Base + BSC, chain lain menyusul; Elysium = Kinetiq `99901` (bukan Elysium Foundation / Avalanche subnet `5782` — ditolak); produksi mainnet saja, testnet opt-in berlabel `TESTNET` | Supersesi larangan EVM di `AGENTS.md`; registry `config/chains.yaml` jadi sumber kebenaran; `config/risk.yaml` naik versi untuk komponen security EVM; Solana tidak berubah |
| Q16 | Batasan biaya Rp0 & free-only (ADR-0008): hanya sumber data gratis; API key opsional via `.env` untuk rate limit, fitur dasar jalan tanpa key; tanpa sumber gratis → `unknown`/ditunda dengan pesan jelas | API berbayar ditolak; security adapter berlapis (primer → fallback → RPC); confidence wajib tampil; false negative dianggap lebih berbahaya dari false positive |

| Q17 | Band `partial` bila bobot tersedia <50% (ADR-0009): index ditampilkan sebagai rentang min–maks, bukan angka tunggal; LP UniV3 tanpa `locked_detail` = `unknown`; satu penyebab satu penalty. `risk.yaml` → `risk-2026.12.3` | Report light umumnya `partial` — disengaja demi kejujuran data; report lama tetap valid (field aditif) |
| Q18 | Share publik hanya untuk mint Solana; halaman `/s/{mint}` membaca envelope `{scan_id, mint, result, created_at, expires_at, share_url}` dan memvalidasi `result` dengan guard bersama. Tidak ada tombol/UI pembuat share link di frontend sampai keputusan produk berikutnya | Link EVM/share creation ditunda; kode `EVM_NOT_SUPPORTED` dan `SHARE_NOT_FOUND` diterjemahkan di UI, detail server tidak ditampilkan mentah |

## Gate Tersisa (Bukan Keputusan)

1. Provisioning API key Helius staging + prod — sebelum Minggu 3.
2. Persetujuan ToS provider — sebelum deploy prod.
