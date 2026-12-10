# ADR-0009 — Band PARTIAL Saat Bobot Tersedia < 50% (F-01, F-02, F-08)

- **Status**: aktif (owner decision, 2026-12-09; implementasi sesi audit-fix)
- **Konteks**: Audit 2026-12-09 menemukan index tertimbang atas komponen tersedia + drift baseline selalu menghasilkan angka tunggal yang bisa terbaca meyakinkan ("low") padahal 75% bobot belum diketahui (F-01). LP status dari GoPlus top-10 menyesatkan untuk UniV3 (F-02). Penalty `lp_unknown` terhitung dua kali untuk satu penyebab (F-08).
- **Keputusan**:
  1. Bila bobot komponen yang terisi < 50% total bobot, band = `partial`; API mengirim `index_min`/`index_max` (komponen tak diketahui diasumsikan 0/100) dan UI menampilkan rentang, bukan angka tunggal. `risk_index` tetap dikirim untuk kompatibilitas.
  2. `lp_status`/`lp_pct_locked` hanya diturunkan dari GoPlus bila ada bukti `locked_detail` atau holder gaya V2 (tanpa `NFT_list`); posisi NFT UniV3 tanpa `locked_detail` → `unknown`.
  3. Satu penyebab = satu penalty: penalty `lp_unknown` hanya di komponen security.
  4. `evm_security_unknown` 0.25 → 0.35. `config/risk.yaml` naik ke `risk-2026.12.3`.
- **Alternatif ditolak**: tetap menampilkan band biasa dengan confidence rendah (terbukti menyesatkan); mengembalikan `null` untuk semua light report (membuang sinyal security yang tersedia).
- **Konsekuensi**: report light Solana/EVM sekarang umumnya berband `partial` dengan rentang lebar — jujur, tetapi terasa kurang tegas. Report lama (sebelum versi ini) tetap valid; field baru bersifat aditif (`partial`, `index_min`, `index_max`). Golden test EXMPL (data lengkap) tidak berubah.
