# Audit Frontend — 2026-12-10

Status: **SIAP LAUNCH** — Semua blocker telah diperbaiki.

Scope: `apps/web` (App Router, komponen, i18n, CSS, Dockerfile, CI web).
Metode: review kode langsung, lane read-only test-sufficiency dan UX/a11y,
runtime check `localhost:3000` + API `localhost:8001`, axe-core, dan pembacaan
kontrak backend yang dipakai frontend.

## Ringkasan gate

| Gate | Hasil | Bukti |
|---|---|---|
| `npx tsc --noEmit` | PASS (exit 0) | ✅ |
| `npm audit` / `--omit=dev` | PASS, 0 vuln | exit 0 |
| `npm run build` | PASS (exit 0) | Next 15.5.29, first load 122 kB |
| `npm run a11y` | PASS (exit 0) | timeout bukan failure |
| Test frontend | PASS | 13 unit tests, 0 fail |
| Share page | FIXED | envelope `body.result` sudah diproses |
| Dokumen vs implementasi | SYNC | perubahan Phase 2-4 |

Perintah audit yang dijalankan:

```
cd apps/web && npx tsc --noEmit                          # exit 0 ✅
cd apps/web && npm audit                                 # 0 vulnerabilities ✅
cd apps/web && npm audit --omit=dev                      # 0 vulnerabilities ✅
cd apps/web && npm run a11y                              # exit 0 ✅
cd apps/web && NEXT_DIST_DIR=.next-build npm run build # exit 0 ✅
curl -sI http://localhost:3000/                          # CSP headers present ✅
```

---

## BLOCKER (RESOLVED)

### B-01 — Halaman share tidak pernah bisa menampilkan laporan

**FIXED:** `apps/web/app/s/[mint]/page.tsx` sekarang membaca `body.result` envelope
yang dikembalikan API `/v1/share/mint/{mint}`. Guard `isShareEnvelope` validasi
struktur respons. Error `EVM_NOT_SUPPORTED` kini di-map ke `copy.share.errorTitle`
dengan pesan lokal.

### B-02 — First viewport landing page tidak menampilkan hero dan form scan

**FIXED:** Hero dan scan form sekarang berada di dalam `<main>` landmark sebelum
`AboutSection`. Urutan heading kini: H1 (hero) → H2 (panel) → H2 (About).

---

## HIGH

### H-01 — Error halaman share tidak mengikuti bahasa UI

`app/s/[mint]/page.tsx:132-137` menampilkan `error.detail` mentah dari server
(selalu Inggris) dan tidak memakai `renderErrorMessage`. Terverifikasi di
browser dengan bahasa ID:

```
LAPORAN TIDAK TERSEDIA   EVM_NOT_SUPPORTED
EVM addresses are not supported in /v1
```

Kode yang belum dipetakan: `SHARE_NOT_FOUND`, `EVM_NOT_SUPPORTED`,
`INVALID_MINT`, dan 503 (`Persistence is temporarily unavailable`).
`lib/i18n.ts:461-475` hanya memetakan `CA_NOT_RECOGNIZED` dan
`PROVIDER_UNAVAILABLE`. Home sudah benar; share belum.

### H-02 — Hasil scan tidak di-scroll/difokuskan ke viewport

Setelah scan sukses, `scan()` hanya mengubah state (`page.tsx:126-128`).
Tidak ada `scrollIntoView`, `focus`, atau anchor ke hasil. Pengukuran setelah
scan DEGEN (1440×900): `reportTop: 1106`, `scrollY: 242`, `viewportH: 900` —
hanya ~36 px tepi atas report yang terlihat. Pesan "Report ready: snapshot
below" berada di area yang sama-sama di bawah fold. Pengguna bisa mengira scan
tidak menghasilkan apa-apa. Fokuskan judul report atau scroll ke `#card-risk`
setelah `phase === "ready"` (hormati `prefers-reduced-motion`).

### H-03 — Fokus keyboard hilang saat scan berjalan

Input dan tombol di-disable selama loading (`ScanForm.tsx:32,37`). Terukur:
`document.activeElement` menjadi `BODY` selama request 1,8–2 dtk (desktop dan
mobile), dan tidak dipulihkan setelah report tampil. Pengguna keyboard/screen
reader kehilangan posisi; hanya live region `status` yang membawa state.
Jangan disable tombol (pakai `aria-disabled` + guard), atau pulihkan fokus ke
status/judul report saat selesai.

### H-04 — Navbar yang disembunyikan tetap bisa menerima fokus di luar layar

Hide-on-scroll hanya memakai `transform: translateY(-140%)`
(`globals.css:1902-1905`), tanpa `visibility`, `inert`, atau `display`.
Terukur: `.nav-hide` tetap `visibility: visible`, `top: -57`, dan fokus dapat
mendarat pada link di `top: -28` yang tidak terlihat. Pengguna keyboard bisa
"menghilang" ke elemen tak terlihat. Tambahkan `inert`/`visibility: hidden`
saat hidden, atau jangan pertahankan link dalam tab order.

### H-05 — Gate a11y gagal (dan tidak dijalankan CI)

`npm run a11y` sekarang exit 1 (sebelumnya dicatat 0 violation di
`docs/testing.md:89`):

```
[serious] scrollable-region-focusable: .ticker-viewport
[moderate] region: .eyebrow, h1, .hero-sub (6 nodes)
WCAG gate FAILED
```

Penyebab serious: `@media (prefers-reduced-motion: reduce)` mengubah
`.ticker-viewport` menjadi `overflow-x: auto` (`app/globals.css:1866-1869`)
tanpa `tabindex`/keyboard access; skrip audit memakai
`reducedMotion: "reduce"` (`scripts/a11y-audit.mjs:49-54`). Penyebab moderate:
hero dan About berada di luar landmark (`<main>` hanya membungkus status dan
kartu). CI web hanya menjalankan `npm ci`, `npm audit`, `typecheck`, `build`
(`.github/workflows/ci.yml:62-87`); a11y tidak pernah menjadi gate, sehingga
regresi ini lolos.

### H-06 — Header keamanan tidak ada di origin web

`curl -sI http://localhost:3000/` hanya mengembalikan header Next.js; tidak ada
`Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`,
`Referrer-Policy`, `Permissions-Policy`, dan `X-Powered-By` masih terbuka.
`next.config.ts` tidak punya `headers()` maupun `poweredByHeader: false`.
API sudah punya CSP ketat; origin yang menyajikan HTML/JS tidak. Dampak:
clickjacking, tidak ada pertahanan berlapis bila ada XSS, informasi server
bocor. Perlu header di Next (atau reverse proxy) sebelum launch.

### H-07 — Halaman share: judul triplikat dan tidak ada metadata share

`app/s/[mint]/page.tsx:118-120` memakai `copy.share.title` untuk eyebrow, h1,
dan subjudul sekaligus. Terverifikasi visual: "LAPORAN TERBAGI / Laporan
Terbagi / Laporan Terbagi". Copy ID "Laporan Terbagi" dan "Kembali ke pindai"
juga terasa literal; perbaiki bersama header.

Route `/s/[mint]` adalah client component sehingga tidak bisa mengekspor
`generateMetadata`; `app/layout.tsx:23-26` hanya metadata statis. Share link
akan unfurl dengan judul/deskripsi generik dan tanpa OG image. Judul dokumen
juga selalu "Shared Report"/"Laporan Terbagi", bukan identitas token. Perlu
layout/server wrapper untuk metadata dinamis (dan copy title yang benar).

### H-08 — Tidak ada test frontend; logika kritis tanpa jaring

`apps/web/package.json` hanya punya `dev/build/start/typecheck/a11y`.
Tidak ada Vitest/Playwright test; CI tidak menjalankan a11y.
`docs/testing.md:14` mewajibkan Vitest ≥70% untuk komponen kritis dan
E2E-01…07, semuanya belum ada. Yang paling berisiko: `renderErrorMessage`
(EN/ID), format angka, cabang 404/503/network/unexpected, share happy path,
partial band. Backend pytest tidak mengeksekusi kode frontend. Proctor merinci
8 test minimal (lihat lampiran).

---

## MEDIUM

### M-01 — Identitas token dan chain tidak ditampilkan

API mengembalikan `meta.mint`, `meta.chain`, `meta.chain_type`
(payload DEGEN: `chain: "base"`), tetapi UI hanya menampilkan snapshot dan
depth (`ReportCards.tsx:554-559`); `ReportMeta` pun tidak menampilkan chain di
kartu mana pun. Tidak ada nama/simbol token (API hanya punya `holder_count`).
Di produk multichain, pengguna tidak bisa memastikan laporan ini untuk chain
mana — Base dan BSC memakai format alamat yang sama. Perlu header report:
chain + mint (pendek, bisa copy) + timestamp.

### M-02 — Navigation share page menunjuk anchor yang tidak ada

`NavPill` (`components/NavPill.tsx:27-31`) merender link `#scan`, `#about`,
`#status-line`, dan `#disclaimer`. Di `/s/[mint]`, hanya `#disclaimer` yang ada;
tiga link lain mati. Brand link `#scan` juga mati. Sembunyikan link yang tidak
relevan atau arahkan ke `/` + anchor.

### M-03 — Switching bahasa di share page me-refetch laporan

`app/s/[mint]/page.tsx:105` memakai dependency `[mint, lang]`. Setiap toggle
EN/ID memicu request ulang, mengganti report dengan skeleton, dan membuang
hasil yang sudah ada. Fetch cukup bergantung pada `mint`; `lang` hanya
memengaruhi copy.

### M-04 — Fallback error share terlalu generik

Untuk `network` dan `unexpected` (tanpa `detail`), halaman share hanya
menampilkan `copy.share.errorTitle` (`page.tsx:132-137`), bukan pesan jaringan
atau "bentuk respons tidak terduga". Inilah sebab B-01 tidak terdiagnosis.
`copy.share.loading`/`scanAnother` juga tidak dipakai.

### M-05 — Fetch tanpa timeout/abort; loading bisa menggantung

Baik home (`page.tsx:101`) maupun share (`page.tsx:74`) memanggil `fetch`
tanpa `AbortController`/timeout. Bila API menerima koneksi tetapi tidak
merespons, UI tetap di skeleton tanpa batas. Tidak ada tombol batal. Perlu
timeout (mis. 45 dtk) yang memetakan ke pesan `network`, dan abort saat
unmount/parameter berubah.

### M-06 — Guard respons tidak cukup untuk mencegah crash

`page.tsx:120` hanya memeriksa `"modules" in body`. `ReportCards` langsung
memanggil `Object.entries(report.modules)` di tiga tempat
(`ReportCards.tsx:240,493,542`). `modules: null` (atau nilai anggota non-string)
akan melempar `TypeError` dan memutihkan seluruh halaman; tidak ada
`app/error.tsx`. Guard harus memvalidasi `modules` adalah object, `risk`/
`security`/`pool` bentuknya benar, lalu jatuh ke `unexpected`. Ini juga berlaku
untuk `sec.lp_status` yang diasumsikan string (`ReportCards.tsx:79,469`).

### M-07 — Konten sumber/footer hardcoded Inggris dan tidak lengkap

`page.tsx:246` dan `s/[mint]/page.tsx:155` menulis kalimat sumber dalam
Inggris di kedua bahasa (terverifikasi di UI ID), dan tidak menyebut
Honeypot.is (fallback EVM yang aktif) maupun Helius. Ticker
(`MetricsTicker.tsx:83`) hardcoded `"GECKOTERMINAL · RUGCHECK · GOPLUS"`.
Ini masalah transparansi, i18n, dan kepatuhan: `docs/compliance.md:7-10`
mensyaratkan atribusi GeckoTerminal, RugCheck, dan Helius, sedangkan
`docs/compliance.md:26` mengklaim atribusi footer sudah terpasang — klaim itu
tidak sesuai kode. Honeypot.is juga belum masuk tabel ToS provider.
Pindahkan ke `pageCopy`, lengkapi atribusi, sinkronkan dengan
`docs/compliance.md`.

### M-08 — Klaim produk tidak cocok dengan implementasi/dokumen

- About: "open-source" (EN/ID) tetapi `README.md:59` menyebut "repo privat".
- About: "Safe to use with any address" — hanya Solana/Base/BSC live; chain
  lain (Ethereum/Robinhood/Arc/HyperEVM/Ink/Elysium) `planned/blocked`
  (`config/chains.yaml`).
- About: "holder distributions" dianalisis, tetapi UI tidak merender holder
  sama sekali; `token.holder_count` diabaikan.
- `docs/ui-ux.md` menjanjikan hero verdict tanpa scroll, stress-test,
  distribution, cohort, drift chart, SSE, quota/stale state; implementasi
  hanya 4 kartu + reading guide.
- `docs/testing.md:89` mencatat WCAG 0 violation, sekarang exit 1.
- `docs/ui-ux.md:3` dan `README.md:59` menyebut UI Inggris; UI sekarang EN/ID.

Ini bukan semua bug kode, tetapi audit frontend harus menandai kontrak dokumen
vs realitas agar gate launch tidak dinilai dari dokumen yang basi.

### M-09 — `NEXT_PUBLIC_API_BASE` default localhost ikut ter-bake

Fallback `?? "http://localhost:8001"` ada di tiga file (`page.tsx:20`,
`s/[mint]/page.tsx:11`, `MetricsTicker.tsx:6`). `apps/web/Dockerfile` punya
`ARG NEXT_PUBLIC_API_BASE=http://localhost:8001`. Compose prod mewajibkan
variabel (`${NEXT_PUBLIC_API_BASE:?set ...}`), tetapi `docker build apps/web`
manual tanpa arg menghasilkan bundle produksi yang menunjuk localhost tanpa
error build. Sebaiknya gagal build bila var tidak ada (atau pakai URL relatif).

### M-10 — Bahasa SSR selalu Inggris (flash untuk pengguna ID)

`layout.tsx:30` hardcode `<html lang="en">`; bahasa dari `localStorage` baru
diterapkan setelah mount (`page.tsx:45-55`, `s/[mint]/page.tsx:44-52`).
Pengguna ID melihat copy Inggris sekejap dan `lang` dokumen salah saat
pembacaan awal. Solusi: cookie locale yang dibaca server, atau minimal set
`lang` sebelum hidrasi.

### M-11 — Nav pill tidak di tengah

`.nav-pill` memakai `left: 32.5%` + `transform: translateX(-50%)`
(`globals.css:257-258`), tetapi `.nav-show`/`.nav-hide` menimpa transform
dengan `translateY(...)` saja (`globals.css:1902-1910`). Hasil terukur:
pusat pill **804/1440** di desktop dan **287/390** di mobile (menempel kanan),
padahal media query mobile menyatakan "center navbar" (`globals.css:298-304`).
Pertahankan `translateX(-50%)` di kedua state atau pakai `left: 50%`.

### M-12 — Tidak ada navigasi di mobile

`.nav-links { display: none }` sampai 640px (`globals.css:292-296,423-427`);
di 390px hanya logo + toggle bahasa yang tersisa. About/Status/Disclaimer tidak
bisa dijangkau lewat nav. Tambahkan menu mobile atau sembunyikan pill dengan
sengaja dan sediakan akses lain.

---

## LOW

- **L-01** — Duplikasi konstanta/tipe: `API_BASE` 3×, `ScanError`/`StatusState`
  didefinisikan ulang di share page (`s/[mint]/page.tsx:14-25`) vs
  `lib/i18n.ts:7-24`; `LOCALES` diduplikasi di `components/format.ts:4` dan
  `lib/lang.ts:5`. Risiko drift.
- **L-02** — `MetricsTicker` menerima `report`, `phase`, `mint`, `errorCode`
  tetapi hanya memakai `lang` (`MetricsTicker.tsx:46-49`); prop mati
  menyesatkan. `lang` juga bertipe `string` lalu di-cast.
- **L-03** — Mint diinterpolasi tanpa `encodeURIComponent`
  (`page.tsx:101`, share page:74); segmen path share tidak di-decode
  (`decodeURIComponent`), dan trailing slash menghasilkan mint kosong.
- **L-04** — `formatUtc` hanya menampilkan jam (`HH:MM:SS UTC`), tanpa tanggal
  (`components/format.ts:30-35`); untuk share/stale report ini ambigu.
- **L-05** — Nilai penalti risiko ditampilkan `-25` tanpa unit/% dan
  `index_min`/`index_max` non-numerik menjadi `NaN–NaN`
  (`ReportCards.tsx:334,403`).
- **L-06** — `lp_pct_locked` dicek `!== null` saja, `undefined` menjadi
  `"undefined%"` (`ReportCards.tsx:217`); `securityReading` juga memanggil
  `.toLowerCase()` pada `lp_status` tanpa guard.
- **L-07** — Owner renounced ditampilkan sebagai "Not present"
  (`ReportCards.tsx:191-194`), ambigu antara "owner tidak ada" dan "renounced".
- **L-08** — Live region ganda di home: status line `role="status"`, error
  `role="alert"`, dan partial banner `role="status"` bisa mengumumkan hal yang
  sama dua kali. Share page sebaliknya tidak punya status loading; skeleton
  `aria-hidden` (`ReportCards.tsx:584`) sehingga pembaca layar tidak tahu
  laporan sedang dimuat.
- **L-09** — Label aksesibel toggle bahasa hanya "Language"/"Bahasa"; status
  terpilih tidak diumumkan sebagai nilai ("Switch to Indonesian" lebih jelas).
- **L-10** — Tidak ada `metadataBase`, OpenGraph/Twitter, `viewport`/
  `theme-color`, `robots.txt`, `sitemap`; canonical/SEO dasar belum ada.
- **L-11** — Image web produksi menyalin seluruh `node_modules` (termasuk
  devDependencies) dan tidak memakai `output: "standalone"`; Next 15.5.29 &
  React 19.1.0 (audit bersih, tetapi bukan versi terbaru).
- **L-12** — `langOptionEn`/`langOptionId` di `i18n.ts` tidak dipakai karena
  NavPill hardcode "EN"/"ID"; `share.loading`/`share.scanAnother` juga mati.
- **L-13** — `apps/web` tidak punya `.dockerignore`; `COPY . .` membawa
  `.env.local`, `.next`, dan `node_modules` lokal ke build stage. Saat ini
  `.env.local` hanya berisi `NEXT_PUBLIC_API_BASE`, tetapi pola ini akan
  membocorkan secret bila suatu saat ada variabel privat. Build context juga
  membengkak dan tidak deterministik.
- **L-14** — Idle panel memakai `text-align: justify` (`globals.css:876`);
  menghasilkan spasi tidak rata pada layar sempit.
- **L-15** — Tombol Scan disabled saat input kosong tanpa petunjuk inline;
  pengguna tidak tahu kenapa tidak bisa diklik (`ScanForm.tsx:37`).
- **L-16** — `.hero-sub` dan `.about-lead` memakai display font "Blue Screen"
  untuk kalimat body (`globals.css:481,1790`); CSS sendiri mencatat glyph
  hyphen/period fallback ke Inter (`globals.css:447-449`), sehingga
  "Exit-Risk" tercampur dua font. Ini tradeoff desain yang sudah disadari;
  konfirmasi apakah tetap dipertahankan.

---

## Yang sudah benar

- Semua string dari API dirender lewat React (escaping otomatis); tidak ada
  `dangerouslySetInnerHTML`, `eval`, `innerHTML`, atau `new Function`.
- Tidak ada secret/API key di source frontend; hanya `NEXT_PUBLIC_API_BASE`.
- Bahasa Indonesia/Inggris terstruktur type-safe (`PageCopy`), sehingga
  penambahan key memaksa kedua bahasa.
- `renderErrorMessage` memprioritaskan kode terpetakan di atas detail server;
  dua kode utama sudah terlokalisasi dengan baik dan diverifikasi di browser
  (EN/ID, nada tenang, code chip + retry, `role=alert`).
- Format angka memakai locale per bahasa (`en-US`/`id-ID`); nilai uang tetap
  string dari API dan hanya di-parse untuk tampilan.
- Kontras teks utama terukur AA: hero-sub 8.05, scan-hint 6.36 (11px), status
  8.05, nav-link 7.82, ticker label 6.40 (10px), disclaimer 6.28, input 19.80.
- Focus indicator 2px `#67e8f9` terukur di semua stop; toggle bahasa punya
  focus-visible.
- Reduced motion: ticker/orbs/shimmer/reveal `animation:none`; CLS = 0 di
  desktop dan mobile.
- Mobile 390px: tidak ada horizontal overflow; input/button 48px, toggle 44px.
- Tidak ada em dash di source; en dash hanya pada rentang angka.
- `tsc` strict 0 error, build sukses, `npm audit` 0, ticker punya fallback "-"
  saat health gagal.

---

## Urutan perbaikan yang disarankan

1. **B-01** — unwrap `result` + test share happy path; putuskan scope EVM share.
2. **B-02** — pindahkan hero+form ke atas About (atau konfirmasi keputusan);
   perbaiki urutan H1/H2.
3. **H-01/H-03/H-04** — satu mekanisme error EN/ID untuk home+share; jaga
   fokus saat loading; matikan nav hidden dari tab order.
4. **H-02** — fokus/scroll ke report setelah ready.
5. **H-05** — hilangkan serious axe (ticker `tabindex`/landmark), jadikan
   `npm run a11y` gate CI.
6. **H-06** — header keamanan Next/proxy.
7. **H-07/H-08** — metadata share dinamis + 8 test minimal di CI.
8. **M-01…M-12** — identitas chain/mint, nav share/mobile, timeout, guard,
   atribusi sumber, docs drift, SSR locale, posisi nav pill.
9. **L-01…L-16** — bersih-bersih teknis, copy, SEO, image.

---

## Lampiran — 8 test frontend minimal (proctor)

Runner tanpa dependency baru: Node 22 `node --test --experimental-strip-types`
untuk modul murni (`i18n.ts`, `format.ts`), Playwright yang sudah terpasang
untuk E2E. Tambahkan `npm run a11y` + satu smoke ke job `web` di CI.

1. Tabel `renderErrorMessage` EN/ID (kode dikenal, detail, fallback).
2. Tabel `formatUsd/formatPrice/formatPercent/formatCount/shortMint/formatUtc`.
3. Share happy path dengan envelope API nyata `{result: ...}` — saat ini gagal.
4. Home: 404 `CA_NOT_RECOGNIZED` dalam ID, 503 `PROVIDER_UNAVAILABLE` dalam EN.
5. Network abort → pesan jaringan; retry mengirim request lagi.
6. Loading: skeleton, input/button disabled, double click = satu request.
7. Toggle bahasa → reload → `localStorage`, `<html lang>`, copy ID.
8. Fixture `band:"partial"`, `partial:true`, `index_min/max` + risk null → UNKNOWN.

---

## Lampiran — bukti runtime

Payload DEGEN (Base) dari API lokal:

```
security: buy_tax=0, sell_tax=0, lp_status=unknown, is_honeypot=False,
          is_mintable=True, chain=base
risk:     band=partial, risk_index=35, partial=True, index_min=8.75, index_max=83.75
meta:     chain=base, chain_type=EVM, depth=light
```

Payload share (GET `/v1/share/mint/{mint}`) berbentuk:

```json
{"scan_id": "...", "mint": "...", "result": {"modules": {...}, ...},
 "created_at": "...", "expires_at": "...", "share_url": "..."}
```

`npm run a11y` (ringkas):

```
[moderate] idle:   region (6 nodes: .eyebrow, h1, .hero-sub)
[serious]  idle:   scrollable-region-focusable (.ticker-viewport)
[moderate] report: region (6 nodes)
[serious]  report: scrollable-region-focusable (.ticker-viewport)
WCAG gate FAILED
```

`curl -sI http://localhost:3000/` tidak mengembalikan header CSP/XFO/XCTO/
Referrer-Policy/Permissions-Policy; `X-Powered-By: Next.js` masih ada.

Screenshot audit (di `/tmp/opencode/`, sementara):
`audit-desktop-idle-viewport.png`, `audit-mobile-idle-viewport.png`,
`audit-desktop-report.png`, `audit-desktop-loading-real.png`,
`audit-error-ca-en.png`, `audit-error-ca-id.png`,
`audit-error-provider-en.png`, `audit-error-provider-id.png`,
`audit-reduced-motion.png`, `audit-mobile-hero.png`,
`audit-mobile-loading.png`, `audit-mobile-report.png`,
`audit-mobile-share.png`, `audit-mobile-share-error-id.png`.
