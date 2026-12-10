# ADR-0004 — PostgreSQL + Redis + ARQ

- **Status**: aktif (2026-12-07)
- **Konteks**: Snapshot time-series membutuhkan query relasional dan retensi durable; cache/rate-limit/coalescing membutuhkan store in-memory cepat; job async (deep scan, scheduler, pruning) membutuhkan antrean.
- **Keputusan**: PostgreSQL sebagai source of truth (SQLAlchemy 2 + Alembic), Redis untuk cache + distributed rate limit + lock coalescing + antrean, ARQ sebagai job queue di atas Redis.
- **Alternatif ditolak**: (a) TimescaleDB di MVP — hypertable memberi manfaat pada skala besar, tetapi menambah kompleksitas operasional dan risiko batas free tier; retensi+rollup manual cukup untuk volume MVP. (b) Celery — operasional lebih berat daripada ARQ untuk kebutuhan ini. (c) Hanya Redis — bukan penyimpanan durable untuk snapshot.
- **Konsekuensi**: Satu Postgres + satu Redis dapat berjalan dalam satu VM free tier; migrasi ke TimescaleDB tetap terbuka bila volume snapshot tumbuh (skema sudah time-indexed).
