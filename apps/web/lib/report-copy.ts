// Localized copy for ReportCards and the Reading Guide.
// One record per Lang; every template renders values that are already
// formatted by the layer above (formatUsd / formatPrice / formatCount /
// formatPercent / formatUtc / shortMint). Technical tokens (UNKNOWN, OK,
// LP, AMM, MEV, Solscan, Solana, ExitRay, DEX, mint authority, freeze
// authority) are never translated.
import type { Lang } from "@/lib/lang";

export type ReportCopy = {
  card: {
    pool: string;
    security: string;
    modules: string;
    risk: string;
  };
  row: {
    address: string;
    dex: string;
    reserve: string;
    price: string;
    poolsFound: string;
    mintAuthority: string;
    freezeAuthority: string;
    lpStatus: string;
    lpLocked: string;
    honeypot: string;
    buyTax: string;
    sellTax: string;
    mintable: string;
    owner: string;
    proxy: string;
    transferPausable: string;
    blacklisted: string;
    cannotSellAll: string;
    slippageModifiable: string;
  };
  state: {
    present: string;
    notPresent: string;
  };
  unknown: {
    tag: string;
    dexNotReported: string;
    lockPctUnavailable: string;
    noModuleStatus: string;
    authorityUnverified: string;
  };
  empty: {
    pool: { title: string; note: string };
    security: { title: string; note: string };
  };
  moduleFoot: (unverified: number, total: number) => string;
  risk: {
    indexLabel: string;
    confidenceLabel: string;
    bandLow: string;
    bandModerate: string;
    bandElevated: string;
    bandCritical: string;
    bandUnknown: string;
    bandPartial: string;
    partialRange: string;
    partialNote: (pct: number, missing: string) => string;
    confHigh: string;
    confMedium: string;
    confLow: string;
    penaltiesTitle: string;
    componentsTitle: string;
    weightLabel: string;
    noPenalties: string;
    notReturned: string;
    unavailable: (reason: string) => string;
    componentLabels: Record<string, string>;
    reasonLabels: Record<string, string>;
    penaltyLabels: Record<string, string>;
  };
  meta: {
    snapshot: (date: string) => string;
    snapshotUnavailable: string;
    depth: (depth: string) => string;
    partial: (count: number) => string;
    share: string;
    shareLabel: string;
  };
  reading: {
    eyebrow: string;
    title: string;
    whatToDo: string;
    pool: {
      noData: { text: string; advice: string };
      withData: {
        where: (dex: string) => string;
        whereNoDex: string;
        figuresBoth: (reserve: string, price: string) => string;
        figuresReserve: (reserve: string) => string;
        figuresPrice: (price: string) => string;
        figuresNone: string;
        snapshot: string;
      };
      advice: string;
    };
    security: {
      noData: { text: string; advice: string };
      withData: {
        mint: (state: "unknown" | "present" | "absent") => string;
        freeze: (state: "unknown" | "present" | "absent") => string;
        lp: (status: "burned" | "locked" | "unlocked" | "unknown", raw?: string) => string;
        lockPct: (pct: string | null) => string;
        snapshot: string;
      };
      advice: string;
    };
    modules: {
      none: { text: string; advice: string };
      allOk: (total: number) => { text: string; advice: string };
      noneOk: (total: number) => { text: string; advice: string };
      mixed: (ok: number, unknown: number, total: number) => { text: string; advice: string };
    };
  };
};

export const reportCopy: Record<Lang, ReportCopy> = {
  en: {
    card: {
      pool: "Pool & Price",
      security: "Security Authority",
      modules: "Module Status",
      risk: "Risk Index",
    },
    row: {
      address: "Pool address",
      dex: "DEX",
      reserve: "Reserve",
      price: "Price",
      poolsFound: "Pools found",
      mintAuthority: "Mint authority",
      freezeAuthority: "Freeze authority",
      lpStatus: "LP status",
      lpLocked: "LP locked",
      honeypot: "Honeypot",
      buyTax: "Buy tax",
      sellTax: "Sell tax",
      mintable: "Mintable",
      owner: "Owner",
      proxy: "Proxy contract",
      transferPausable: "Transfer pausable",
      blacklisted: "Blacklisted",
      cannotSellAll: "Cannot sell all",
      slippageModifiable: "Slippage modifiable",
    },
    state: {
      present: "Present",
      notPresent: "Not present",
    },
    unknown: {
      tag: "UNKNOWN",
      dexNotReported: "DEX not reported",
      lockPctUnavailable: "locked share not verified",
      noModuleStatus: "no module status returned",
      authorityUnverified: "status not verified",
    },
    empty: {
      pool: {
        title: "Pool data unavailable",
        note: "No verified pool was returned for this mint. Treat depth and price as unknown.",
      },
      security: {
        title: "Security data unavailable",
        note: "Authorities and LP status were not verified. Do not read this as safe.",
      },
    },
    moduleFoot: (unverified, total) =>
      `${unverified} of ${total} module statuses are not verified.`,
    risk: {
      indexLabel: "Risk score (0 to 100)",
      confidenceLabel: "Confidence",
      bandLow: "Low",
      bandModerate: "Moderate",
      bandElevated: "Elevated",
      bandCritical: "Critical",
      bandUnknown: "Unknown",
      bandPartial: "Partial",
      partialRange: "range (unknown components assumed 0–100)",
      partialNote: (pct, missing) =>
        `Partial assessment: only ${pct}% of the weight is scored. Missing: ${missing}. The range assumes missing components score anywhere from 0 to 100; a deep scan narrows it.`,
      confHigh: "High",
      confMedium: "Medium",
      confLow: "Low",
      penaltiesTitle: "Confidence penalties",
      componentsTitle: "Components",
      weightLabel: "Weight",
      noPenalties: "No confidence penalties applied.",
      notReturned: "risk assessment not returned by the API",
      unavailable: (reason) => `Unavailable (${reason})`,
      componentLabels: {
        concentration: "Holder concentration",
        liquidity_fragility: "Liquidity fragility",
        launch_cohort: "Launch cohort",
        security: "Security & authorities",
        drift: "Drift",
      },
      reasonLabels: {
        "holders unknown": "holder data unavailable",
        "pool or liquidity unknown": "pool or liquidity unverified",
        "cohort unknown": "launch cohort unverified",
        "security unknown": "security data unavailable",
        "no history (baseline)": "no drift history yet, neutral baseline",
      },
      penaltyLabels: {
        "holders unknown": "Holder data unavailable",
        "lp liquidity unknown": "Liquidity data unavailable",
        "cohort unknown": "Launch cohort unavailable",
        "lp status unknown": "LP status unverified",
        "authority status unknown": "Authority status unverified",
        "security unknown": "Security data unavailable",
        "drift history unknown": "No drift history yet",
        "clmm model lower bound": "CLMM modeled conservatively",
      },
    },
    meta: {
      snapshot: (date) => `Snapshot at ${date}`,
      snapshotUnavailable: "Snapshot time unavailable",
      depth: (depth) => `Depth: ${depth}`,
      partial: (count) =>
        `${count} module ${count === 1 ? "status" : "statuses"} unknown; the report is incomplete`,
      share: "Share",
      shareLabel: "Copy share link",
    },
    reading: {
      eyebrow: "How to read this",
      title: "Reading the report",
      whatToDo: "What to do",
      pool: {
        noData: {
          text: "Pool data unavailable: no verified pool for this mint.",
          advice:
            "Treat pool depth as unknown. Check the pool on the block explorer yourself before trading.",
        },
        withData: {
          where: (dex) => `Trading on ${dex}.`,
          whereNoDex: "DEX not reported.",
          figuresBoth: (reserve, price) =>
            `Reported reserves ${reserve}; spot price ${price}.`,
          figuresReserve: (reserve) => `Reported reserves ${reserve}.`,
          figuresPrice: (price) => `Reported spot price ${price}.`,
          figuresNone: "No reserve or price figure was verified.",
          snapshot: "Values are a point-in-time snapshot.",
        },
        advice:
          "Check pool reserves and price yourself. A thin pool plus concentrated holders means a large exit can gap the price.",
      },
      security: {
        noData: {
          text: "Security data unavailable: authorities were not verified.",
          advice:
            "Do not assume the token is safe. Verify authority and LP status on the block explorer.",
        },
        withData: {
          mint: (state) =>
            state === "unknown"
              ? "Mint authority not verified."
              : state === "present"
                ? "Mint authority is still present."
                : "Mint authority is revoked.",
          freeze: (state) =>
            state === "unknown"
              ? "Freeze authority not verified."
              : state === "present"
                ? "Freeze authority is still present."
                : "Freeze authority is revoked.",
          lp: (status) =>
            status === "burned"
              ? "LP tokens are burned."
              : status === "locked"
                ? "LP tokens are locked."
                : status === "unlocked"
                  ? "LP tokens are unlocked."
                  : "LP status not verified.",
          lockPct: (pct) =>
            pct === null
              ? "Locked share of LP not verified."
              : `About ${pct} of LP is locked.`,
          snapshot: "Authority state reflects the latest snapshot.",
        },
        advice:
          "An active mint or freeze authority can change supply or block transfers. Unlocked LP can be pulled at any moment.",
      },
      modules: {
        none: {
          text: "No module status was returned.",
          advice: "Treat every check as unverified. Do not rely on an empty report.",
        },
        allOk: (total) => ({
          text: `All ${total} modules reported OK.`,
          advice: "Module OK means the check ran; it is not a guarantee of safety.",
        }),
        noneOk: (total) => ({
          text: `None of the ${total} modules reported OK.`,
          advice:
            "Several checks did not run or did not pass. Treat the report as incomplete.",
        }),
        mixed: (ok, unknown, total) => ({
          text: `${ok} of ${total} modules OK; ${unknown} unverified.`,
          advice:
            "Partial coverage: check the unverified modules before drawing conclusions.",
        }),
      },
    },
  },
  id: {
    card: {
      pool: "Pool & Harga",
      security: "Otoritas Keamanan",
      modules: "Status Modul",
      risk: "Indeks Risiko",
    },
    row: {
      address: "Alamat pool",
      dex: "DEX",
      reserve: "Cadangan",
      price: "Harga",
      poolsFound: "Pool ditemukan",
      mintAuthority: "Otoritas mint",
      freezeAuthority: "Otoritas freeze",
      lpStatus: "Status LP",
      lpLocked: "LP terkunci",
      honeypot: "Honeypot",
      buyTax: "Pajak beli",
      sellTax: "Pajak jual",
      mintable: "Bisa mint",
      owner: "Owner",
      proxy: "Kontrak proxy",
      transferPausable: "Transfer bisa dijeda",
      blacklisted: "Daftar hitam",
      cannotSellAll: "Tidak bisa jual semua",
      slippageModifiable: "Slippage bisa diubah",
    },
    state: {
      present: "Ada",
      notPresent: "Tidak ada",
    },
    unknown: {
      tag: "UNKNOWN",
      dexNotReported: "DEX tidak dilaporkan",
      lockPctUnavailable: "porsi terkunci belum terverifikasi",
      noModuleStatus: "status modul tidak tersedia",
      authorityUnverified: "status belum terverifikasi",
    },
    empty: {
      pool: {
        title: "Data pool tidak tersedia",
        note: "Tidak ada pool terverifikasi untuk mint ini. Anggap kedalaman dan harga belum diketahui.",
      },
      security: {
        title: "Data keamanan tidak tersedia",
        note: "Otoritas dan status LP belum terverifikasi. Jangan anggap ini aman.",
      },
    },
    moduleFoot: (unverified, total) =>
      `${unverified} dari ${total} status modul belum terverifikasi.`,
    risk: {
      indexLabel: "Skor risiko (0 sampai 100)",
      confidenceLabel: "Kepercayaan",
      bandLow: "Rendah",
      bandModerate: "Sedang",
      bandElevated: "Tinggi",
      bandCritical: "Kritis",
      bandUnknown: "Tidak diketahui",
      bandPartial: "Parsial",
      partialRange: "rentang (komponen tak diketahui diasumsikan 0–100)",
      partialNote: (pct, missing) =>
        `Penilaian parsial: hanya ${pct}% bobot yang terisi. Belum terisi: ${missing}. Rentang ini mengasumsikan komponen yang hilang bernilai 0 sampai 100; deep scan akan menyempitkannya.`,
      confHigh: "Tinggi",
      confMedium: "Sedang",
      confLow: "Rendah",
      penaltiesTitle: "Penalti kepercayaan",
      componentsTitle: "Komponen",
      weightLabel: "Bobot",
      noPenalties: "Tidak ada penalti kepercayaan.",
      notReturned: "penilaian risiko tidak dikembalikan API",
      unavailable: (reason) => `Tidak tersedia (${reason})`,
      componentLabels: {
        concentration: "Konsentrasi pemegang",
        liquidity_fragility: "Kerapuhan likuiditas",
        launch_cohort: "Kohort peluncuran",
        security: "Keamanan & otoritas",
        drift: "Drift",
      },
      reasonLabels: {
        "holders unknown": "data pemegang tidak tersedia",
        "pool or liquidity unknown": "pool atau likuiditas belum terverifikasi",
        "cohort unknown": "kohort peluncuran belum terverifikasi",
        "security unknown": "data keamanan tidak tersedia",
        "no history (baseline)": "belum ada riwayat drift, baseline netral",
      },
      penaltyLabels: {
        "holders unknown": "Data pemegang tidak tersedia",
        "lp liquidity unknown": "Data likuiditas tidak tersedia",
        "cohort unknown": "Kohort peluncuran tidak tersedia",
        "lp status unknown": "Status LP belum terverifikasi",
        "authority status unknown": "Status otoritas belum terverifikasi",
        "security unknown": "Data keamanan tidak tersedia",
        "drift history unknown": "Belum ada riwayat drift",
        "clmm model lower bound": "CLMM dimodelkan konservatif",
      },
    },
    meta: {
      snapshot: (date) => `Snapshot pada ${date}`,
      snapshotUnavailable: "Waktu snapshot tidak tersedia",
      depth: (depth) => `Kedalaman: ${depth}`,
      partial: (count) => `${count} status modul tidak diketahui; laporan tidak lengkap`,
      share: "Bagikan",
      shareLabel: "Salin tautan berbagi",
    },
    reading: {
      eyebrow: "Cara membaca",
      title: "Membaca laporan",
      whatToDo: "Yang perlu dilakukan",
      pool: {
        noData: {
          text: "Data pool tidak tersedia: tidak ada pool terverifikasi untuk mint ini.",
          advice:
            "Anggap kedalaman pool belum diketahui. Periksa pool di block explorer sendiri sebelum bertransaksi.",
        },
        withData: {
          where: (dex) => `Diperdagangkan di ${dex}.`,
          whereNoDex: "DEX tidak dilaporkan.",
          figuresBoth: (reserve, price) =>
            `Cadangan dilaporkan ${reserve}; harga spot ${price}.`,
          figuresReserve: (reserve) => `Cadangan dilaporkan ${reserve}.`,
          figuresPrice: (price) => `Harga spot dilaporkan ${price}.`,
          figuresNone: "Tidak ada angka cadangan atau harga yang terverifikasi.",
          snapshot: "Nilai adalah snapshot pada satu waktu.",
        },
        advice:
          "Periksa cadangan dan harga pool sendiri. Pool tipis plus pemegang terkonsentrasi berarti exit besar dapat menjatuhkan harga.",
      },
      security: {
        noData: {
          text: "Data keamanan tidak tersedia: otoritas belum diverifikasi.",
          advice:
            "Jangan anggap token aman. Verifikasi otoritas dan status LP di block explorer.",
        },
        withData: {
          mint: (state) =>
            state === "unknown"
              ? "Otoritas mint belum terverifikasi."
              : state === "present"
                ? "Otoritas mint masih ada."
                : "Otoritas mint sudah dicabut.",
          freeze: (state) =>
            state === "unknown"
              ? "Otoritas freeze belum terverifikasi."
              : state === "present"
                ? "Otoritas freeze masih ada."
                : "Otoritas freeze sudah dicabut.",
          lp: (status) =>
            status === "burned"
              ? "Token LP sudah dibakar."
              : status === "locked"
                ? "Token LP terkunci."
                : status === "unlocked"
                  ? "LP tidak terkunci."
                  : "Status LP belum terverifikasi.",
          lockPct: (pct) =>
            pct === null
              ? "Porsi LP terkunci belum terverifikasi."
              : `Sekitar ${pct} LP terkunci.`,
          snapshot: "Status otoritas mencerminkan snapshot terbaru.",
        },
        advice:
          "Otoritas mint atau freeze yang aktif dapat mengubah supply atau memblokir transfer. LP yang tidak terkunci dapat ditarik kapan saja.",
      },
      modules: {
        none: {
          text: "Tidak ada status modul yang dikembalikan.",
          advice:
            "Anggap semua pemeriksaan belum terverifikasi. Jangan mengandalkan laporan kosong.",
        },
        allOk: (total) => ({
          text: `Semua ${total} modul melaporkan OK.`,
          advice: "Modul OK berarti pemeriksaan berjalan, bukan jaminan aman.",
        }),
        noneOk: (total) => ({
          text: `Tidak ada dari ${total} modul yang melaporkan OK.`,
          advice:
            "Beberapa pemeriksaan tidak berjalan atau tidak lolos. Anggap laporan tidak lengkap.",
        }),
        mixed: (ok, unknown, total) => ({
          text: `${ok} dari ${total} modul OK; ${unknown} belum terverifikasi.`,
          advice:
            "Cakupan sebagian: periksa modul yang belum terverifikasi sebelum menarik kesimpulan.",
        }),
      },
    },
  },
};
