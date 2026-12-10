# Kepatuhan ToS Provider — Checklist Launch

Gate sebelum deploy prod (Q12). Isi kolom verifikasi dari halaman ToS resmi masing-masing provider; jangan mengandalkan ringkasan di dokumen desain.

| Provider | Dipakai untuk | Hal wajib diverifikasi | Atribusi di UI | Tanggal diverifikasi | Status |
|---|---|---|---|---|---|
| GeckoTerminal | Pool, harga, likuiditas, OHLCV (primer) | Batas komersial; atribusi; larangan redistribusi massal; batas cache/retensi | "Market data by GeckoTerminal" | | ☐ |
| DexScreener | Fallback pool/token | Larangan produk kompetitor (screener/feed); penggunaan komersial; batas cache | "Data by DexScreener" (saat dipakai) | | ☐ |
| RugCheck | Authority, LP lock, creator | Izin API; atribusi; rate limit | "Security data by RugCheck" | | ☐ |
| GoPlus | Security token EVM (Base, BSC) | Izin API; atribusi; rate limit; cakupan chain | "Security data by GoPlus" | | ☐ |
| Honeypot.is | Fallback security EVM (Base, BSC) | Izin API; atribusi; rate limit; skala pajak | "Security data by Honeypot.is" | | ☐ |
| Helius | RPC holder/tx/account | Larangan resale/redistribusi data mentah; bobot kredit per method; batas free tier | "RPC by Helius" (methodology) | | ☐ |
| Solana Public RPC | Fallback darurat | Bukan untuk beban produksi | — | | ☐ |
| Birdeye | Hanya bila fitur gratis terverifikasi | Fitur terkunci paywall tidak boleh diakses | Sesuai syarat tier | | ☐ |
| Solscan | Deep link bukti saja | Link keluar | "View on Solscan" | | ☐ |

## Checklist

- [ ] Setiap baris di atas diverifikasi di ToS resmi dan tanggalnya dicatat.
- [ ] Tidak ada fitur screener/feed/explorer yang bersaing langsung (non-goal NG-01).
- [ ] TTL cache tidak melanggar batas retensi provider mana pun.
- [ ] Atribusi tampil hanya untuk provider yang benar-benar dipakai pada respons tersebut.
- [ ] Bila produk kelak dimonetisasi dan ToS melarang komersial: ganti provider atau izin tertulis sebelum monetisasi.
- [ ] Persetujuan user tercatat (nama + tanggal) sebelum promosi ke prod.

## Status Implementasi (10 Des 2026)

- Audit frontend 10 Des menemukan klaim atribusi di dokumen ini tidak cocok dengan kode: footer hanya menampilkan "Market data by GeckoTerminal · Security by RugCheck (Solana) / GoPlus (EVM)" dalam bahasa Inggris; Helius hanya disebut di About; Honeypot.is belum diatribusikan. Remediasi fase 5 memindahkan atribusi ke `lib/i18n.ts` (EN/ID) dan melengkapi daftar provider.
- DexScreener, Birdeye, Solscan: tidak ada panggilan runtime atau tautan aktif saat ini. Atribusi baru diperlukan bila adapter/link diaktifkan.
- Verifikasi ToS resmi tiap provider **belum dilakukan**; kolom tanggal/status di atas tetap ☐ dan wajib diselesaikan pemilik produk sebelum promosi prod.
- TTL cache provider belum diaudit terhadap batas retensi masing-masing ToS (lihat checklist di atas).
- Honeypot.is terverifikasi gratis dan tanpa key untuk Base/BSC pada 9 Des 2026; skala field pajak belum dikonfirmasi di dokumentasi resmi dan tetap perlu verifikasi ToS.
