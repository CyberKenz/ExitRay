# ADR-0006 — Risk Engine Rule-Based yang Explainable

- **Status**: aktif (2026-12-07)
- **Konteks**: Produk tidak boleh memberi label absolut "AMAN"/"SCAM"; setiap flag harus dapat diaudit (rumus, ambang, evidence, confidence). Tidak ada data historis berlabel untuk melatih model pada MVP.
- **Keputusan**: Risk Index rule-based: 5 komponen berbobot dengan skor piecewise-linear dari ambang di `config/risk.yaml`; komponen `unknown` direnormalisasi bobotnya + confidence di-cap; setiap flag membawa evidence (wallet/tx/angka + link Solscan).
- **Alternatif ditolak**: ML scoring — tidak explainable, tidak ada data latih, dan tidak dapat diaudit per flag; label biner aman/scam — melanggar prinsip produk dan berisiko hukum.
- **Konsekuensi**: Skor dapat direproduksi dari input + `config_version`; kalibrasi ambang dilakukan lewat backtest/audit manual dengan menaikkan versi config; ML hanya dapat dipertimbangkan setelah histori snapshot berlabel terkumpul.
