# ADR-0008 — Batasan Biaya Rp0 & Free-Only

- **Status**: aktif (owner, 2026-12-09)
- **Konteks**: ExitRay open source, prototype, anggaran Rp0. Semua dependensi data wajib gratis; sistem harus tetap jalan tanpa biaya dan tanpa API key berbayar.
- **Keputusan**:
  1. Hanya sumber data gratis (free tier / API publik tanpa key / RPC publik). API key opsional via `.env` (tidak pernah di-commit) hanya untuk menaikkan rate limit — fitur dasar wajib jalan tanpa key.
  2. Security adapter **berlapis**: sumber primer → fallback → analisis RPC langsung (`eth_call` simulasi). Field yang tidak tersedia dari sumber gratis mana pun = `null`/`unknown` + confidence turun; tidak pernah dihitung sebagai "aman".
  3. Chain/fitur tanpa sumber gratis yang andal ditandai **ditunda/parsial** dengan pesan jelas ("chain/fitur belum didukung: alasan"), bukan dipaksakan.
  4. Operasional hemat wajib: cache TTL per provider, backoff + retry saat rate limit (429), RPC publik dengan fallback endpoint, coalescing per alamat.
- **Alternatif ditolak**:
  - API security/holder berbayar (langganan/CU berbayar di atas free tier) — melanggar batas anggaran; free tier yang sama sering cukup untuk prototype.
  - Elysium Foundation & Avalanche subnet Elysium (`5782`) — bukan chain yang dimaksud owner (Kinetiq `99901`); di luar scope.
  - Memaksa cakupan penuh semua chain di Fase 1 — chain tanpa sumber gratis (security HyperEVM/Ink/Elysium saat ini) tetap `unknown`, bukan alasan membeli data.
- **Konsekuensi**:
  - False negative lebih berbahaya dari false positive: laporan wajib menampilkan confidence + daftar data yang hilang di setiap report.
  - Rate limit free tier adalah batas desain (GoPlus gratis 30 call/menit tanpa token per docs resmi; Honeypot.is API publik tanpa key; GeckoTerminal free tier — batas persis **perlu verifikasi** saat implementasi).
  - Menambah provider/chain baru wajib membuktikan jalur gratisnya dulu (fixture + catatan rate limit), sesuai `docs/chains.md`.
