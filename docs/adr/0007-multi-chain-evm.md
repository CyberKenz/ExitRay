# ADR-0007 — Multi-Chain: EVM Masuk Scope (Fase 1 Light, Fase 2 Deep)

- **Status**: diterima (owner, 2026-12-09)
- **Keputusan owner yang mengikat**: (1) Elysium = Kinetiq (chain ID `99901`, terverifikasi via `eth_chainId` RPC publik Kinetiq; token diperdagangkan di Axiom Trade) — Elysium Foundation & Avalanche subnet `5782` ditolak; (2) Fase 1 mulai **Base + BSC**; (3) security API **gratis saja** (GoPlus gratis 30 call/menit tanpa token per docs resmi; Honeypot.is API publik gratis tanpa key) — lihat ADR-0008; (4) holder EVM Fase 2 gratis saja, tanpa sumber andal = ditunda; (5) produksi mainnet saja, testnet opt-in berlabel `TESTNET`
- **Supersesi**: scope MVP di `AGENTS.md` ("Item di luar scope MVP (screener, EVM, akun, holder count) ditolak kecuali keputusan diubah tertulis di `docs/decisions.md`"). ADR ini adalah keputusan tertulis tersebut. Keputusan produk Q1–Q14 di `docs/decisions.md` tidak berubah kecuali disebut di bawah.

## Konteks

Sistem saat ini hanya mendukung Solana (SVM):

- Validasi alamat: Base58, 32 byte; prefix `0x` ditolak eksplisit dengan `EVM_NOT_SUPPORTED` (`apps/api/src/exitray/domain/validation.py`).
- Pool: GeckoTerminal dengan path hardcoded `/networks/solana/tokens/{mint}/pools` (`adapters/geckoterminal.py`).
- Security: RugCheck (khusus Solana) — mint authority, freeze authority, LP lock (`ports/security.py`: `SecurityInfo` berbentuk Solana).
- Risk engine: komponen `security` = mint authority (40) + freeze authority (30) + LP unlocked (30) dari `config/risk.yaml` (`risk-2026.12.1`).

Permintaan: scan CA dari chain lain — Robinhood Chain, Elysium, BNB Chain, Base, Ethereum, HyperEVM, Arc, Ink — di samping Solana.

Verifikasi dukungan provider (live API, 2026-12-09):

- **GeckoTerminal** (`GET /api/v2/networks`, 222 network): semua chain target terdaftar — `solana`, `eth`, `bsc`, `base`, `robinhood`, `arc`, `hyperevm`, `ink`, `elysium`.
- **GoPlus Token Security** (`GET /api/v1/supported_chains?name=token_security`, 44 chain): `1` Ethereum, `56` BSC, `8453` Base, `4663` Robinhood, `5042` Arc terdaftar. HyperEVM, Ink, Elysium **tidak** terdaftar.
- Chain ID terverifikasi dari dokumentasi resmi: HyperEVM `999` (Hyperliquid docs), Ink `57073` (docs.inkonchain.com), Robinhood mainnet `4663` / testnet `46630` (docs.robinhood.com), Arc mainnet `5042` / testnet `5042002` (docs.arc.io, Circle).

## Keputusan

1. **Multi-chain masuk scope**, bertahap dua fase. Solana tetap chain utama; tidak ada perubahan perilaku report Solana.
2. **Satu sumber kebenaran chain**: `config/chains.yaml` (registry) — id, nama, tipe (SVM/EVM), chain ID, network ID GeckoTerminal, chain ID GoPlus, explorer, status dukungan per fitur. Kode membaca registry; tidak ada chain ID hardcoded di adapter.
3. **Parameter chain eksplisit**: `GET /v1/tokens/{address}/report?chain=<id>`. Alamat EVM tanpa `chain` → error jelas (alamat EVM ambigu antar-chain). Alamat Solana tanpa `chain` → default `solana` (kompatibel mundur).
4. **Fase 1 — report light** (pool + security dasar + risk parsial): mulai dari 2 chain dengan dukungan provider lengkap, lalu menyusul.
5. **Fase 2 — deep scan** (holder concentration, cohort, AMM waterfall): per chain, hanya setelah sumber data holder terverifikasi per chain.

## Opsi yang Dipertimbangkan

| Opsi | Isi | Penilaian |
|---|---|---|
| A. Tetap Solana saja | Tolak semua CA non-Solana | Ditolak: permintaan user eksplisit; GeckoTerminal sudah multi-chain sehingga biaya pool rendah |
| B. Multi-chain light dulu (dipilih) | Pool per-chain via GeckoTerminal + security GoPlus (EVM) / RugCheck (Solana), risk parsial | Biaya kecil, nilai langsung terasa; komponen tak dikenal tetap `UNKNOWN` |
| C. Multi-chain penuh langsung | Light + deep scan semua chain sekaligus | Ditolak: sumber holder EVM belum terverifikasi; risiko false confidence |

## Fase dan Kriteria per Chain

### Fase 1 — Report Light

Urutan usulan (berdasarkan kelengkapan GoPlus + GeckoTerminal + kematangan chain):

| Gelombang | Chain | Pool (GT) | Security | Catatan |
|---|---|---|---|---|
| 1a | Base (`8453`), BNB Chain (`56`) | ✅ `base`, `bsc` | ✅ GoPlus | Meme coin volume besar; explorer API matang |
| 1b | Ethereum (`1`), Robinhood (`4663`), Arc (`5042`) | ✅ `eth`, `robinhood`, `arc` | ✅ GoPlus | Robinhood/Arc mainnet baru (2026) — data lebih tipis |
| 1c | HyperEVM (`999`), Ink (`57073`) | ✅ `hyperevm`, `ink` | ❌ GoPlus belum dukung → modul security `unknown` sampai sumber terverifikasi | Pool-only; risk confidence rendah |
| 1d | Elysium (Kinetiq, `99901`) | ✅ `elysium` (GT) | ❌ GoPlus/Honeypot.is belum terverifikasi untuk chain ini | Identitas terverifikasi: L2 Kinetiq di atas HyperEVM, mainnet publik live, token di Axiom Trade. Security menunggu sumber gratis terverifikasi; bila tidak ada → pool-only/backlog |

Kriteria masuk Fase 1 per chain: network ID GeckoTerminal terverifikasi **dan** (security terverifikasi **atau** keputusan sadar pool-only dengan modul `unknown`).

### Fase 2 — Deep Scan

Holder concentration + cohort per chain hanya bila sumber holder terverifikasi (kandidat: GoPlus top-10 holders, Moralis, Birdeye — semua **perlu verifikasi** cakupan per chain + kebutuhan API key). AMM waterfall EVM: model CPMM Uniswap V2 setara; V3/V4 concentrated liquidity diperlakukan sebagai lower-bound berlabel seperti CLMM Solana (Q7).

## Konsekuensi

- `config/chains.yaml` menjadi kontrak baru; menambah chain = tambah entri + fixture test, tanpa ubah kode adapter (selama provider sama).
- `config/risk.yaml` wajib naik versi (`risk-2026.12.1` → `risk-2026.12.2`, **usulan — belum diterapkan**) untuk komponen security EVM. Lihat `docs/chains.md` §Risk Engine.
- Report mendapat field `chain` di `meta`; report Solana lama tetap valid (default `solana`).
- Error baru: `CHAIN_REQUIRED` (alamat EVM tanpa `chain`), `CHAIN_UNSUPPORTED` (chain tidak ada di registry / fitur belum didukung), `INVALID_EVM_ADDRESS` (format/checksum salah). `EVM_NOT_SUPPORTED` lama digantikan.
- Budget provider bertambah: GoPlus per chain (rate limit/CU **perlu verifikasi** sebelum prod).

## Trade-off dan Risiko

- **False confidence di chain baru**: data tipis (Robinhood/Arc baru) → confidence penalty wajib, komponen kosong tetap `UNKNOWN`, tidak pernah skor dibuat-buat.
- **GoPlus tidak mencakup semua chain**: HyperEVM/Ink/Elysium security = `unknown` di Fase 1; jangan pakai sumber tidak terverifikasi.
- **Biaya API key**: GoPlus access token; Helius tetap Solana. Perlu keputusan budget.
- **Ambiguitas alamat EVM**: alamat `0x...` sama valid di semua EVM chain → `chain` wajib, tidak ada deteksi otomatis dari alamat.
- **Elysium ambigu**: tiga chain berbeda bernama sama; salah pilih = data salah total. **Teratasi**: owner menetapkan Kinetiq (`99901`); dua Elysium lain ditolak eksplisit (lihat Konsekuensi).
- **Biaya Rp0**: semua provider Fase 1 wajib punya jalur gratis yang berfungsi (ADR-0008). Fitur tanpa sumber gratis = `unknown`/ditunda, bukan alasan memakai API berbayar.

## Alternatif Ditolak

- Deteksi chain otomatis dari alamat: mustahil untuk EVM (format identik), menyesatkan untuk Solana.
- Satu adapter security untuk semua chain: RugCheck (Solana) dan GoPlus (EVM) bentuk datanya berbeda total; normalisasi di level port, bukan memaksa satu provider.
- Menunggu semua chain terverifikasi dulu: menunda nilai; Fase 1 gelombang 1a sudah bisa jalan.
