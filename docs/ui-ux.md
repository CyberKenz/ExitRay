# UI/UX — One-Page Forensics

Status implementasi per 2026-12-10. Dokumen ini menggambarkan UI yang benar-benar
dikirim di `apps/web`, bukan desain target lama. Bahasa UI: Inggris dan Indonesia
(EN/ID), dipilih lewat toggle di navbar. Target: laporan terbaca kurang dari 30
detik, mayoritas mobile.

## Information Architecture (satu halaman per token)

Urutan render aktual di landing page:

1. **Navbar pill** (fixed): logo, tautan Scan/About/Status/Disclaimer (desktop),
   toggle bahasa EN/ID, menu hamburger (mobile <=768px).
2. **Hero + form scan** (first viewport): eyebrow, H1, subjudul, input CA, tombol
   Scan. Chain dideteksi otomatis (Solana, Base, BNB Chain live; chain lain
   planned/blocked di `config/chains.yaml`).
3. **Metrics ticker**: chain live, sumber data, disclaimer berjalan; berhenti
   saat hover/focus dan menjadi statis saat `prefers-reduced-motion`.
4. **Status line** (`role="status"`): idle, scanning, ready, error.
5. **Hasil scan**: empat kartu (Risk Index, Pool & Price, Security Authority,
   Module Status), banner partial bila ada modul UNKNOWN, lalu reading guide
   "Reading the report".
6. **About ExitRay**: penjelasan produk dan batasannya.
7. **Footer**: atribusi sumber, penafian.

Halaman share `/s/{mint}` memakai navbar, header identitas mint, ticker, kartu
laporan, dan footer yang sama. Tidak ada input scan di halaman share.

Tidak dirender di UI saat ini: hero verdict terpisah, exit stress-test, chart
ECharts, distribution/cohort/drift, SSE, badge stale, dan quota counter. Modul
domain yang belum punya UI tetap tidak boleh diklaim sebagai fitur UI.

## State

| State | Perilaku aktual |
|---|---|
| Loading | Skeleton per kartu, bukan spinner global; input tetap fokus, tombol memakai `aria-disabled` dan guard satu request |
| Ready | Fokus dan scroll ke judul Risk Index; perilaku `smooth` dimatikan saat reduced motion |
| Empty (tanpa pool) | Empty state spesifik di kartu Pool; data lain tetap tampil |
| Error | Alert dengan kode problem + pesan terlokalisasi EN/ID, tombol retry |
| UNKNOWN | Placeholder berlabel "UNKNOWN", bergaris putus-putus; bukan 0, bukan hijau |
| Partial | Banner "N module statuses unknown; the report is incomplete" |
| Jaringan/timeout | Request dibatalkan setelah 45 detik dan dipetakan ke pesan jaringan |
| Share tidak ditemukan | Halaman share menampilkan pesan EN/ID, bukan detail Inggris mentah |

## Responsif

- `<=768px`: tautan navbar masuk menu hamburger; toggle bahasa tetap terlihat.
- `<=640px`: input dan tombol Scan vertikal, lebar penuh, tinggi minimal 48px,
  font input minimal 16px untuk mencegah auto-zoom iOS.
- Kartu: 1 kolom di mobile, 2 kolom `>=768px`, 3 kolom `>=1024px`; Risk Index
  selalu selebar grid.
- Konten maksimum 1200px; tidak ada horizontal scroll pada 320, 360, 390, 412,
  768, 1024, dan 1440px.
- `viewport-fit=cover` dan `safe-area-inset-bottom` dipertahankan.

## Checklist WCAG 2.2 AA

- [x] Kontras teks utama terukur AA (hero-sub 8.05:1, nav-link 7.82:1, input 19.80:1)
- [x] `:focus-visible` 2px `#67e8f9` terlihat di semua stop
- [x] Target sentuh minimal 44x44px (navbar, toggle bahasa, tombol)
- [x] `prefers-reduced-motion` mematikan animasi dan membuat ticker dapat digeser
- [x] Status tidak hanya warna: selalu ada teks dan glyph
- [x] Landmark `main`, `nav`, dan `footer`; heading H1 -> H2 -> H3
- [x] `npm run a11y` (axe, idle + report, reduced motion) menjadi gate CI
- [x] Menu mobile memakai `aria-expanded`, `aria-controls`, Escape, klik luar,
      dan panel tertutup tidak dapat difokus

Chart tidak ada, sehingga tabel data alternatif untuk chart belum relevan. Bila
chart ditambahkan kelak, tabel alternatif wajib disertakan.

## Copywriting

Aturan yang dipertahankan:

- `UNKNOWN` tidak pernah diterjemahkan menjadi "aman" atau "scam".
- Angka uang/token tetap string dari API; UI hanya memformat untuk tampilan.
- Tidak memakai em dash di source.
- Pesan error UI mengikuti bahasa terpilih; detail teknis server tidak
  ditampilkan mentah.
- Istilah teknis (UNKNOWN, OK, LP, AMM, MEV, DEX, mint authority, freeze
  authority, Solana, Base, BNB Chain) tidak diterjemahkan.

Disclaimer tetap:

> Not financial advice. ExitRay presents on-chain data and deterministic
> models. Estimates assume a constant-product AMM and do not account for other
> holders' reactions, MEV, or LP withdrawals. "UNKNOWN" means data was not
> available or not verified: it does not mean the token is free of risk. Always
> verify on the block explorer before acting.

Dilarang: "safe", "scam", "guaranteed", sinyal beli/jual.
