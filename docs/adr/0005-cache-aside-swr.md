# ADR-0005 — Cache-Aside + Stale-While-Revalidate

- **Status**: aktif (2026-12-07)
- **Konteks**: 10 user dapat memeriksa CA yang sama dalam hitungan detik; provider lambat/gagal tidak boleh membuat halaman kosong; data harga boleh sedikit basi (≤60 dtk) untuk DD.
- **Keputusan**: Cache-aside di Redis dengan TTL per tipe data (lihat `docs/architecture.md`); respons report memakai stale-while-revalidate + ETag; request konkuren per mint digabung dengan lock (single-flight).
- **Alternatif ditolak**: Write-through — memaksa setiap fetch menulis cache dan memperlambat jalur kritis; tanpa SWR, provider lambat langsung menjadi error user.
- **Konsekuensi**: Penghematan provider call 90–99% pada token viral; risiko data basi dibatasi TTL pendek untuk harga dan badge stale di UI; invalidasi eksplisit hanya untuk data yang berubah makna (config version).
