# Multi-Chain — Desain Chain Registry, Adapter, dan Risk Engine

Dokumen desain untuk ADR-0007 (`docs/adr/0007-multi-chain-evm.md`). Status: **Fase 1 (Base + BSC) terimplementasi** (2026-12-09, lihat `config/chains.yaml` support=live); gelombang berikut menyusul per chain. Semua ID chain/network diverifikasi dari API/dokumentasi resmi pada 2026-12-09; yang belum terkonfirmasi ditandai eksplisit.

## 1. Chain Registry (`config/chains.yaml`)

Satu sumber kebenaran. Kode tidak boleh hardcode chain ID/network ID; adapter membaca registry.

| Field | Arti |
|---|---|
| `name`, `type` | Nama tampil + `SVM`/`EVM` |
| `chain_id` | EIP-155 chain ID (`null` untuk SVM) |
| `geckoterminal_network` | Slug path `/networks/{id}/...` |
| `goplus_chain_id` | String chain ID GoPlus (`null` = belum terverifikasi/tidak didukung) |
| `explorer` | Base URL explorer resmi (deep link bukti) |
| `support.pool/security/holders` | `live` / `planned` / `deferred` / `blocked` per fitur |

Registry (`config/chains.yaml`): `solana`, `bsc`, `base` = **live**; `ethereum`, `robinhood`, `arc`, `hyperevm`, `ink`, `elysium` (Kinetiq `99901`) = planned/blocked per fitur — cek kolom `support` di file tersebut sebagai sumber kebenaran.

### Panduan menambah chain baru

1. Verifikasi dari sumber resmi: network ID GeckoTerminal (`GET /api/v2/networks`), chain ID GoPlus (`GET /api/v1/supported_chains?name=token_security`), chain ID + explorer dari docs chain resmi. Tulis `null` + `blocked` bila belum ada — jangan mengarang.
2. Tambah entri di `config/chains.yaml`, naikkan `version`.
3. Tambah contract fixture provider untuk chain tersebut (wajib per `AGENTS.md`).
4. Test: validasi alamat chain itu + report light (pool ditemukan & tidak ditemukan).
5. Update tabel dukungan di dokumen ini + `docs/decisions.md` bila scope berubah.

## 2. Validasi Alamat dan Parameter `chain`

Endpoint: `GET /v1/tokens/{address}/report?chain=<id>` (dan `POST /v1/scans` body `{address, chain}`).

**Auto-detect (keputusan owner)**: frontend tidak punya chain picker. Tanpa `chain`, backend mendeteksi dari format alamat:

| Input | Perilaku |
|---|---|
| Base58 32 byte, tanpa `chain` | Solana (kompatibel mundur) |
| Base58, `chain=solana` | Solana |
| `0x` + 40 hex, tanpa `chain` | **Auto-detect**: backend mem-probe chain EVM live (`support.pool == "live"`, urutan prioritas Base → BSC → …) via GeckoTerminal; chain pertama dengan pool menang. Tidak ada pool di chain manapun → `404 CA_NOT_RECOGNIZED` |
| `0x` + 40 hex, `chain=<evm-id>` | EVM chain tersebut (override eksplisit, untuk API/testing); checksum EIP-55 divalidasi bila huruf campuran (all-lower/all-upper diterima, checksum salah → `INVALID_EVM_ADDRESS`) |
| `chain` tidak ada di registry | `400 CHAIN_UNSUPPORTED` |
| `chain` ada, fitur belum didukung (mis. security HyperEVM) | Report tetap 200; modul terkait `unknown` (graceful degradation, bukan error) |
| Base58 dengan `chain=<evm>` (atau sebaliknya) | `400 INVALID_ADDRESS` — format tidak cocok dengan chain |
| Alamat tidak dikenal (format valid, tidak ada pool) | `404 CA_NOT_RECOGNIZED` dengan pesan jelas — bukan report kosong |

Catatan: `EVM_NOT_SUPPORTED` lama digantikan `CHAIN_REQUIRED`/`CHAIN_UNSUPPORTED`. Alamat Solana tidak pernah ambigu (hanya ada di SVM), jadi default aman.

## 3. Adapter Pool (GeckoTerminal per-chain)

Perubahan minimal: path `/networks/solana/tokens/{mint}/pools` → `/networks/{registry.geckoterminal_network}/tokens/{address}/pools`. Bentuk respons sama (JSON:API `data[].attributes`) — **perlu verifikasi per chain** lewat fixture sebelum live (field `reserve_in_usd`, `base_token`/`quote_token` konsisten antar-network di GeckoTerminal, tetapi wajib contract test per chain).

Fallback bila GeckoTerminal tidak mencakup chain/pool:

1. DexScreener (sudah disebut di `architecture.md` sebagai fallback) — cakupan per chain **perlu verifikasi**.
2. Bila keduanya kosong: `pool: null`, modul `unknown`, report tetap 200 (perilaku saat ini).

`PoolInfo` port ditambah field `chain: str` agar hilir tidak menebak asal data.

## 4. Adapter Security (RugCheck vs GoPlus) — Berlapis & Gratis (ADR-0008)

Interface dipisah per ekosistem, normalisasi ke satu skema internal di port:

- Solana → `RugCheckSecurityProvider` (tetap).
- EVM → rantai berlapis, berhenti di lapisan pertama yang menjawab:
  1. **GoPlus** (primer, gratis 30 call/menit tanpa token per docs resmi; access token gratis via `.env` opsional untuk limit lebih tinggi — field tertentu hanya keluar dengan token). Hanya chain dengan `goplus_chain_id` terisi.
  2. **Honeypot.is API v2** (fallback, API publik gratis tanpa key; simulasi buy/sell → honeypot + pajak). Cakupan chain **perlu verifikasi** per chain saat implementasi.
  3. **Analisis RPC langsung** (fallback terakhir): `eth_call` simulasi jual/beli + baca fungsi owner/mint/blacklist bila ABI tersedia dari explorer. Tanpa ABI → field terkait `unknown`.
- Field yang tidak tertutup sumber gratis mana pun = `null`/`unknown` + penalty confidence. Tidak pernah dihitung aman.

### Matriks biaya provider

| Provider | Gratis? | Butuh API key | Rate limit |
|---|---|---|---|
| GeckoTerminal | Ya (free tier) | Opsional (key gratis menaikkan limit) — **perlu verifikasi** batas persis | Perlu verifikasi |
| GoPlus Token Security | Ya | Tidak wajib; token gratis via `.env` opsional | 30 call/menit tanpa token (docs resmi) |
| Honeypot.is v2 | Ya | Tidak | Perlu verifikasi |
| RPC publik per chain | Ya | Tidak | Perlu verifikasi per endpoint; wajib fallback |
| RugCheck (Solana) | Ya (dipakai saat ini) | Sesuai konfigurasi existing | Sesuai existing |

### Pemetaan field GoPlus → skema internal (usulan)

Sumber: GoPlus Token Security API response detail (docs.gopluslabs.io). Field yang tidak dikembalikan GoPlus = `null`/`unknown`, tidak pernah diisi tebakan.

| Skema internal (usulan) | GoPlus | Solana (RugCheck) |
|---|---|---|
| `owner_address` | `owner_address` (kosong = tidak ada owner) | — (mint authority ≠ owner) |
| `owner_renounced` | diturunkan: `owner_address` kosong/blackhole | `mint_authority_present == false` (ekuivalen parsial) |
| `is_proxy` | `is_proxy` | n/a → `null` |
| `hidden_owner` | `hidden_owner` | n/a → `null` |
| `can_take_back_ownership` | `can_take_back_ownership` | n/a → `null` |
| `owner_change_balance` | `owner_change_balance` | n/a → `null` |
| `is_mintable` | `is_mintable` | `mint_authority_present` |
| `transfer_pausable` | `transfer_pausable` | `freeze_authority_present` (ekuivalen parsial) |
| `is_blacklisted` | `is_blacklisted` | n/a → `null` |
| `is_honeypot` | `is_honeypot` | n/a → `null` (Solana tidak punya konsep ini) |
| `buy_tax` / `sell_tax` | `buy_tax` / `sell_tax` (0–1; `""` = unknown) | n/a → `null` |
| `cannot_sell_all` | `cannot_sell_all` | n/a → `null` |
| `slippage_modifiable` | `slippage_modifiable` | n/a → `null` |
| `lp_status` / `lp_pct_locked` | dari `lp_holders` (`is_locked`, `locked_detail`) — **perlu verifikasi** cukup untuk status agregat | `lp_status`, `lp_pct_locked` (tetap) |
| `holder_count` | `holder_count` | `null`/`unknown` (Q5) |

`SecurityInfo` port diperluas dengan field EVM di atas (semua opsional/`None` default) agar report Solana tidak berubah bentuk secara destruktif. Field baru hanya terisi untuk chain EVM.

## 5. Risk Engine — Komponen Security EVM

Prinsip tetap (ADR-0006): rule-based, explainable, `UNKNOWN ≠ aman`, confidence turun saat data hilang.

Usulan perubahan `config/risk.yaml` (**belum diterapkan**; wajib naik versi `risk-2026.12.1` → `risk-2026.12.2` saat implementasi):

- Komponen `security` bercabang per tipe chain:
  - **SVM** (tetap): mint authority 40 + freeze authority 30 + LP unlocked 30.
  - **EVM** (baru): honeypot = skor 100 langsung (band minimal `elevated`); pajak beli/jual interpolasi (0%→0, 5%→30, 15%→60, ≥30%→100 — **usulan, wajib backtest sebelum aktif**); mintable 25; hidden owner / can-take-back / owner-change-balance masing-masing 15; pausable/blacklist masing-masing 10; proxy tanpa owner jelas 10; LP tidak terkunci 30 (selaras Solana). Total di-cap 100.
- Penalty baru: `evm_security_unknown` (chain tanpa GoPlus) 0.25 — setara `holders_unknown`.
- Bobot komponen utama tidak berubah (liquidity 0.30, concentration 0.25, cohort 0.20, security 0.15, drift 0.10) agar band Solana dan EVM sebanding.

Migrasi & kompatibilitas:

- Report lama tetap terbaca: field `risk` lama tidak berubah; report baru menambah `meta.chain` + `meta.config_version`.
- Golden test EXMPL di `docs/risk-engine.md` tidak berubah (Solana).
- Backtest matrix (`test_backtest.py`) ditambah skenario EVM (honeypot, pajak tinggi, proxy+hidden owner, owner renounced bersih) sebelum versi config baru aktif.

## 6. Batasan Diketahui

- GoPlus belum mendukung HyperEVM, Ink, Elysium → security `unknown` (atau Honeypot.is/RPC bila terverifikasi), confidence rendah. Jangan tampilkan sebagai aman.
- Elysium = Kinetiq (`99901`, terverifikasi `eth_chainId` RPC publik; mainnet live; token di Axiom Trade). Elysium Foundation & Avalanche subnet `5782` di luar scope (ADR-0007).
- Testnet: produksi mainnet saja. Testnet (Robinhood `46630`, Arc `5042002`) hanya opt-in eksplisit untuk staging/fixture, berlabel `TESTNET`, dan hanya bila sumber gratis. Chain tanpa mainnet = status "pra-mainnet / eksperimental".

## 6b. Operasional Hemat (ADR-0008)

- Cache TTL per provider (pool 5 mnt, security 6 jam — selaras `architecture.md`); coalescing per alamat.
- Backoff + retry dengan jitter saat 429/rate limit; circuit breaker per provider (sudah jadi prinsip pipeline).
- RPC publik: daftar endpoint per chain di registry saat implementasi, selalu ada fallback endpoint kedua; kegagalan RPC = modul `unknown`, bukan 500.
- API key opsional via `.env` (`GO_PLUS_ACCESS_TOKEN`, `GECKOTERMINAL_API_KEY`, dst.) — tidak pernah di-commit; tanpa key sistem tetap jalan dengan limit free tier.
- Setiap laporan menampilkan confidence + daftar field yang hilang. False negative (lolos padahal berbahaya) dianggap lebih berbahaya dari false positive.
- Robinhood/Arc mainnet baru (2026): data pool/holder tipis, false negative mungkin.
- GoPlus butuh access token; rate limit/CU **perlu verifikasi** sebelum prod. GeckoTerminal free tier ada rate limit — budget di `docs/architecture.md` wajib diperbarui saat implementasi (per `AGENTS.md`).
- Holder EVM Fase 2: GoPlus menyediakan top-10 holders; concentration penuh (Top-20 + Gini/HHI) butuh sumber lain — **perlu verifikasi** (Moralis/Birdeye/dll).

## 7. Rencana Implementasi

| Langkah | Isi | Estimasi (AI-assisted) | Dependensi |
|---|---|---|---|
| 1 | ADR-0007 disetujui + `decisions.md` supersesi | 0.5 hari (review user) | Keputusan user |
| 2 | `config/chains.yaml` final + loader + test registry | 0.5 hari | Langkah 1 |
| 3 | Validasi EVM + `?chain=` + error baru + test | 1 hari | Langkah 2 |
| 4 | GeckoTerminal adapter per-chain + fixture Base/BSC | 1 hari | Langkah 2 |
| 5 | GoPlus adapter + normalisasi `SecurityInfo` + fixture | 1–2 hari | Langkah 3; GoPlus access token |
| 6 | Risk engine cabang EVM + `risk.yaml` v2 + backtest EVM | 1–2 hari | Langkah 5 |
| 7 | Frontend: chain picker + badge chain + copy EN/ID | 1 hari | Langkah 3–6 |
| 8 | Gelombang 1b (Ethereum, Robinhood, Arc) | 0.5–1 hari/chain | Langkah 4–6 |
| 9 | Fase 2: holder EVM (sumber terverifikasi) + concentration/cohort | 1–2 minggu | Verifikasi sumber holder |

Definisi selesai Fase 1: scan Base + BSC end-to-end (pool, security, risk parsial) dengan fixture + test hijau; chain lain menyusul per gelombang tanpa ubah kode adapter.

Strategi test: unit validasi (checksum EIP-55 valid/invalid, alamat ambigu), contract fixture per chain per provider, kasus honeypot/proxy/pajak tinggi di backtest, integrasi report EVM (200 + modul `unknown` saat provider kosong), regresi penuh Solana.
