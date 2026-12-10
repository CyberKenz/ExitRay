# Risk Engine & Rumus Inovasi — ExitRay

Sumber kebenaran rumus. Ambang/bobot hanya di [`config/risk.yaml`](../config/risk.yaml). Prinsip: deterministik, explainable, `UNKNOWN ≠ 0`, tanpa label absolut.

## Notasi

`S_nonLP` = supply − vault LP − burn. `b_i` saldo non-LP terurut menurun. `x,y` reserve base/quote pool kanonis. `p0 = y/x`. `f` fee pool (fraksi).

## Konsentrasi Holder

```
share_i  = b_i / S_nonLP
TopN_pct = 100 × Σ_{i=1..N} share_i
ECR_N    = (Σ_{i=1..N} b_i × p_usd) / Q_usd   ≡ (Σ b_i)/x bila p_usd dari pool sama
Gini_sample: y terurut menaik, n = sampel non-LP (≤20)
             G = (2·Σ i·y_i)/(n·Σ y_i) − (n+1)/n
HHI_sample = 10000 × Σ (b_i / Σ_sampel b_j)²
HHI_supply_lb = 10000 × Σ share_i²            (lower-bound; ekor tak diketahui)
Nakamoto = k terkecil dengan Σ_{i≤k} share_i ≥ 0,50; null bila Top-20 < 50%
```

Gini/HHI selalu berlabel basisnya (sample vs supply). Holder count tidak dihitung di MVP → `null`.

## AMM Dump Impact Simulator (CPMM Waterfall)

Per wallet, berurutan dari terbesar:

```
Δx_eff = Δx × (1 − f)
Δy     = y × Δx_eff / (x + Δx_eff)
x' = x + Δx ;  y' = y − Δy ;  p' = y'/x'
price_impact_pct         = 100 × (p'/p0 − 1)
avg_execution_impact_pct = 100 × ((Δy/Δx)/p0 − 1)
```

` saturated = true` bila `ΣΔx ≥ x` atau `y' < 0,05·y`. Kurva chart: 51 titik `sell% → impact%`.

| Tipe pool | Perlakuan |
|---|---|
| `cpmm` | Rumus penuh |
| `clmm`/`dlmm` | Hasil = batas bawah magnitude impact; label wajib; confidence ≤ 0,55 |
| `bonding_curve` | Simulator mati di MVP → `unknown` |
| `unknown` | Tidak ada simulasi |

## Launch-Cohort Fingerprint (Top-20)

Sinyal per wallet: `funder` (pengirim SOL pertama), `funded_at`, `first_buy_slot`. UNKNOWN bila wallet > 1.000 signature. Funding lookup cap 10 wallet teratas.

```
cluster_score = 40 × frac_same_funder × funder_strength
              + 25 × frac_time_close      (jendela 300 dtk dari median)
              + 35 × frac_slot_close      (±5 slot dari median / jendela pool)
funder_strength: non-CEX = 1,0 ; tak dikenal = 0,75 ; CEX hot wallet = 0,25
cluster_confidence = 0,4×coverage + 0,4×(heuristics_available/3) + 0,2×(exchange?0,5:1,0)
```

Cluster dilaporkan bila ≥ 3 wallet, supply ≥ 1%, dan terhubung via edge pairwise ≥ 60. Cluster CEX-funded tetap ditampilkan dengan catatan false-positive. Label selalu "indikasi klaster peluncuran".

## Risk Drift & Silent-Bleed

Himpunan wallet cohort dibekukan saat cluster pertama terdeteksi (anti-survivorship); wallet yang hilang dari satu ujung dikeluarkan dari kedua ujung dan coverage dilaporkan.

| Flag | Kondisi |
|---|---|
| `silent_distribution` | `price_change ≥ −2%` dan (`cohort_balance_change ≤ −10%` atau `top10_change ≤ −2,0pp`); high bila cohort ≤ −20% |
| `liquidity_erosion` | `lp_mc_ratio_change ≤ −15%` (24h) atau `≤ −10%` (6h); high bila ≤ −30% |
| `concentration_rising` | `top10_change ≥ +2,0pp` |
| `ecr_rising` | `ΔECR5 ≥ +0,20` |

Window tanpa pembanding → `unavailable` + alasan, bukan delta 0.

## Risk Index & Confidence

Komponen (bobot): `liquidity_fragility` 0,30; `concentration` 0,25; `launch_cohort` 0,20; `security` 0,15; `drift` 0,10. Skor komponen = interpolasi linear antar titik ambang di `risk.yaml`.

```
risk_index = Σ(w_i × score_i) / Σ w_i     (atas komponen tersedia)
band: 0–24 low | 25–49 moderate | 50–74 elevated | 75–100 critical
```

Confidence: mulai 1,0, penalti aditif (holders unknown −0,25; LP unknown −0,15; authority unknown −0,10; cohort unknown −0,10; drift unknown −0,05; model CLMM −0,10; reserve stale −0,10; funding coverage rendah −0,10), lantai 0,05. Grade: ≥0,75 high, 0,45–0,74 medium, <0,45 low. Setiap penalti menghasilkan string alasan di UI.

## Worked Example EXMPL (Golden Test)

Input: `S_nonLP` 800 jt; pool CPMM `x`=150 jt token, `y`=3.000 SOL, SOL $200, fee 25 bps; `p0` $0,004.
Distribusi %: W1 7,5; W2 4,5; W3 3,625; W4 1,7; W5 1,425; W6 0,5; W7 0,45; W8 0,4; W9 0,28; W10 0,245; W11–W20: 0,24…0,15 menurun.

- Top-1 7,50%; Top-3 15,625%; Top-5 18,75%; Top-10 20,625%; Top-20 22,575%
- ECR-5 = $600k/$600k = 1,00; Gini sample 0,67; HHI sample ≈1.880; HHI supply LB ≈96; Nakamoto `null/exceeds_sample`
- Top-1 jual 100%: Δy 855,6 SOL = $171.120; impact −48,9%; avg −28,7%; sisa quote $428.880
- Top-3: drained $272.360; impact −70,2%; sisa $327.640
- Top-5: drained $299.626; impact −74,9%; sisa $300.374
- Top-10: drained $313.912; impact −77,3%; `saturated: true`
- Risk Index: 0,25×78 + 0,30×84 + 0,20×62 + 0,15×20 + 0,10×55 = 65,6 → **66 (elevated)**, confidence ≈0,78

## Edge Cases Wajib

Tanpa pool; bonding curve; CLMM; sell ≥ reserve; sampel non-LP kosong; `S_nonLP=0`; decimals 0/9; wallet >1.000 signature; funder CEX; creator tak ditemukan; window drift kosong; wallet cohort hilang dari Top-20; dua pool mirip; harga provider vs reserve selisih >10%; supply berubah antar-snapshot. Perilaku masing-masing: modul terkait `unknown`/berlabel, tidak pernah angka karangan.
