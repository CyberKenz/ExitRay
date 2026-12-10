# ADR-0003 — Launch-Cohort Dibatasi Top-20 Token Account

- **Status**: aktif (2026-12-07)
- **Konteks**: `getTokenLargestAccounts` mengembalikan maksimum 20 token account. Full holder graph (semua holder + relasi wallet) membutuhkan ribuan RPC call dan tidak muat free tier. Nilai exit-risk terkonsentrasi pada holder terbesar.
- **Keputusan**: Analisis cohort dan konsentrasi dibatasi pada Top-20 token account (setelah klasifikasi non-LP). Funding lookup dibatasi 10 wallet teratas. Wallet dengan >1.000 signature → sinyal `unknown`, bukan dipaginasi mahal.
- **Alternatif ditolak**: Full-chain graph ala Bubblemaps — biaya RPC tidak berkelanjutan di Rp0; DAS API berbayar mengubah asumsi biaya.
- **Konsekuensi**: Metrik selalu berlabel sampel (Gini/HHI sample); holder count tidak tersedia; coverage dilaporkan apa adanya. Batasan ini adalah batas produk yang disengaja, bukan kekurangan implementasi.
