# ADR-0001 — Modular Monolith + Worker Terpisah

- **Status**: aktif (2026-12-07)
- **Konteks**: Tim 1–2 developer, MVP 6 minggu, hosting Rp0. Kebutuhan: API publik + job async (deep scan, scheduler snapshot, pruning) dengan batas modul yang jelas.
- **Keputusan**: Satu codebase modular monolith (domain/ports/adapters/application/api) + worker ARQ sebagai entrypoint kedua dari image yang sama.
- **Alternatif ditolak**: Microservices — biaya deploy, observability, dan koordinasi antar-service terlalu besar untuk tim sekecil ini; manfaat scaling independen tidak dibutuhkan pada volume MVP.
- **Konsekuensi**: Deploy sederhana (satu image, dua proses); batas modul ditegakkan import-linter di CI; pemisahan service hanya bila ada bukti kebutuhan (mis. worker menghabiskan RAM terpisah).
