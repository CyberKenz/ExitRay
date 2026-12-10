# ADR-0002 — AMM Simulator: CPMM Waterfall, CLMM/DLMM Lower-Bound

- **Status**: aktif (2026-12-07)
- **Konteks**: Fitur pembeda utama adalah simulasi dampak dump whale. Mayoritas pool meme coin baru adalah CPMM (Raydium CPMM, PumpSwap, Meteora DAMM), tetapi CLMM (Raydium CLMM) dan DLMM (Meteora DLMM) memakai likuiditas terkonsentrasi sehingga rumus `x·y=k` atas total reserve tidak akurat. Pool bonding curve (Pump.fun pra-graduasi) memakai kurva berbeda.
- **Keputusan**: Model utama CPMM waterfall per wallet (fee di-retain pool). Untuk CLMM/DLMM, hasil CPMM ditampilkan sebagai **batas bawah** magnitude impact dengan label eksplisit dan confidence ≤0,55. Untuk bonding curve, simulasi dimatikan (`unknown`).
- **Alternatif ditolak**: (a) Memakai CPMM untuk semua pool tanpa label — menyesatkan. (b) Memodelkan tick CLMM/DLMM secara penuh di MVP — kompleksitas dan kebutuhan data posisi likuiditas di luar budget RPC.
- **Konsekuensi**: Akurasi CPMM dapat di-backtest (gate ≤2pp median error); CLMM/DLMM jujur sebagai estimasi bawah; revisi model CLMM hanya dengan data dan backtest baru.
