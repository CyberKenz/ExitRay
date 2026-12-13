// Page-level copy dictionary: type-safe EN/ID strings for the landing page,
// scan form, metrics ticker and footer. Risk values (UNKNOWN, ok, partial)
// stay raw tokens and are never translated into safe/scam wording.
import type { Lang } from "@/lib/lang";

/** Language-independent status for the live status line. */
export type StatusState =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "scanning"; mint: string }
  | { kind: "deep_scanning"; mint: string; stage: string; progress: number }
  | { kind: "ready" }
  | { kind: "partial"; code?: string; warning?: string }
  | { kind: "failed"; code?: string }
  | { kind: "unexpected" }
  | { kind: "waking" }
  | { kind: "network" };

/**
 * Scan error view model. `detail` is the server RFC 9457 message (English,
 * shown as-is); `fallback` names a local string that is translated.
 */
export type ScanError = {
  code?: string;
  detail?: string;
  fallback: "requestFailed" | "unexpected" | "network" | "waking" | "invalidMint" | "evmNotSupported";
  httpStatus?: number;
};

export type PageCopy = {
  docTitle: string;
  nav: {
    ariaLabel: string;
    links: { scan: string; about: string; status: string; disclaimer: string };
    langGroupLabel: string;
    langOptionEn: string;
    langOptionId: string;
    menuOpenLabel: string;
    menuCloseLabel: string;
  };
  hero: {
    eyebrow: string;
    titleLead: string;
    titleShimmer: string;
    sub: string;
  };
  form: {
    label: string;
    placeholder: string;
    hint: string;
    /** Shown while the input is empty and explains why Scan is inert. */
    emptyHint: string;
    submit: string;
    submitting: string;
    wakingHint: string;
    deepScanHint: (args: { stage: string; progress: number }) => string;
  };
  ticker: {
    ariaLabel: string;
    labels: {
      status: string;
      mode: string;
      chain: string;
      chains: string;
      riskConfig: string;
      sources: string;
      lastScan: string;
      cacheTtl: string;
      api: string;
      unknown: string;
      disclaimer: string;
      target: string;
      source: string;
      code: string;
      mint: string;
      dex: string;
      reserve: string;
      price: string;
      lpStatus: string;
      lpLocked: string;
      mintAuth: string;
      freezeAuth: string;
      honeypot: string;
      buyTax: string;
      sellTax: string;
      security: string;
      modules: string;
      snapshot: string;
    };
    values: {
      idle: string;
      readOnly: string;
      notVerified: string;
      notFinancialAdvice: string;
      present: string;
      notPresent: string;
      scanning: string;
      failed: string;
      networkError: string;
      none: string;
      localApi: string;
      noData: string;
      unavailable: string;
      modulesAllOk: (total: number) => string;
      modulesUnverified: (unknown: number, total: number) => string;
    };
  };
  status: {
    idle: string;
    starting: string;
    scanning: (mint: string) => string;
    deep_scanning: (mint: string, stage: string, progress: number) => string;
    ready: string;
    partial: (code?: string, warning?: string) => string;
    failed: (code?: string) => string;
    unexpected: string;
    waking: string;
    network: string;
  };
  panel: {
    idleTitle: string;
    idleLead: string;
    poolName: string;
    poolDesc: string;
    securityName: string;
    securityDesc: string;
    modulesName: string;
    modulesDesc: string;
    note: string;
  };
  about: {
    title: string;
    lead: string;
    items: Array<{ title: string; desc: string }>;
  };
  error: {
    title: string;
    retry: string;
    requestFailed: (status: number) => string;
    unexpected: string;
    network: string;
    waking: string;
    caNotRecognized: string;
    providerUnavailable: string;
    evmNotSupported: string;
    chainRequired: string;
    chainUnsupported: string;
    rateLimited: string;
    deviceRequired: string;
    rpcUnavailable: string;
    quotaExceeded: string;
    deepScanError: string;
    timeout: string;
    internal: string;
  };
  footer: {
    disclaimerLabel: string;
    disclaimerLead: string;
    disclaimerBody: string;
    sourcesLabel: string;
    sourcesText: string;
  };
  /** Public share page (/s/{mint}); additive, the home page ignores it. */
  share: {
    title: string;
    loading: string;
    invalidMint: string;
    errorTitle: string;
    unexpected: string;
    backHome: string;
    scanAnother: string;
  };
};

export const pageCopy: Record<Lang, PageCopy> = {
  en: {
    docTitle: "ExitRay | ExitRisk - Forensics",
    nav: {
      ariaLabel: "Primary",
      links: { scan: "Scan", status: "Status", about: "About", disclaimer: "Disclaimer" },
      langGroupLabel: "Language",
      langOptionEn: "Switch to English",
      langOptionId: "Switch to Indonesian",
      menuOpenLabel: "Open navigation menu",
      menuCloseLabel: "Close navigation menu",
    },
    hero: {
      eyebrow: "Every number has a source.",
      titleLead: "Exit-Risk",
      titleShimmer: "Forensics.",
      sub: "Paste a contract address for a pool and security report.",
    },
    form: {
      label: "Contract address (CA)",
      placeholder: "Paste contract address",
      hint: "Solana mint (Base58) or EVM address (0x…). Chain is detected automatically. Read-only lookup: nothing is signed or sent.",
      emptyHint: "Paste a contract address to enable Scan.",
      submit: "Scan",
      submitting: "Scanning…",
      wakingHint: "First visit after a pause can take about a minute while the free backend wakes. This page retries automatically.",
      deepScanHint: ({ stage, progress }) => `Deep scan: ${stage} (${progress}%)`,
    },
    ticker: {
      ariaLabel: "Metrics ticker",
      labels: {
        status: "Status",
        mode: "Mode",
        chain: "Chain",
        chains: "Chains",
        riskConfig: "Risk config",
        sources: "Sources",
        lastScan: "Last scan",
        cacheTtl: "Cache TTL",
        api: "API",
        unknown: "Unknown",
        disclaimer: "Disclaimer",
        target: "Target",
        source: "Source",
        code: "Code",
        mint: "Mint",
        dex: "DEX",
        reserve: "Reserve",
        price: "Price",
        lpStatus: "LP status",
        lpLocked: "LP locked",
        mintAuth: "Mint auth",
        freezeAuth: "Freeze auth",
        honeypot: "Honeypot",
        buyTax: "Buy tax",
        sellTax: "Sell tax",
        security: "Security",
        modules: "Modules",
        snapshot: "Snapshot",
      },
      values: {
        idle: "IDLE",
        readOnly: "READ-ONLY",
        notVerified: "NOT VERIFIED",
        notFinancialAdvice: "NOT FINANCIAL ADVICE",
        present: "PRESENT",
        notPresent: "NOT PRESENT",
        scanning: "SCANNING",
        failed: "FAILED",
        networkError: "NETWORK ERROR",
        none: "NONE",
        localApi: "LOCAL API",
        noData: "NO DATA",
        unavailable: "UNAVAILABLE",
        modulesAllOk: (total) => `${total}/${total} OK`,
        modulesUnverified: (unknown, total) => `${unknown} OF ${total} UNVERIFIED`,
      },
    },
    status: {
      idle: "Idle: paste a contract address to scan.",
      starting: "Waking the free backend. This usually takes under a minute on the first visit.",
      scanning: (mint) =>
        `Scanning ${mint.slice(0, 8)}…: fetching pool and security modules.`,
      deep_scanning: (mint, stage, progress) =>
        `Deep scanning ${mint.slice(0, 8)}…: ${stage} (${progress}%)`,
      ready: "Report ready: snapshot below. Verify on the block explorer before acting.",
      partial: (code, warning) =>
        warning
          ? `Partial report: ${warning}`
          : `Partial report${code ? `: ${code}` : ""}`,
      failed: (code) => (code ? `Scan failed: ${code}` : "Scan failed."),
      unexpected: "Scan failed: unexpected response.",
      network: "Scan failed: network error.",
      waking: "The backend did not become ready in time. Wait about a minute, then retry.",
    },
    panel: {
      idleTitle: "No report yet",
      idleLead:
        "Paste a contract address (CA) above (Solana, Base, or BNB Chain) and press Scan. ExitRay returns a point-in-time report with per-module provenance, so you always know which sections were confirmed and which were not.",
      poolName: "Pool",
      poolDesc: "Address, DEX, reserve and price of the top pool.",
      securityName: "Security",
      securityDesc: "Mint/freeze authority, LP status and lock percentage.",
      modulesName: "Modules",
      modulesDesc:
        "Status of each data module: OK or UNKNOWN, never silently defaulted.",
      note: "Read-only lookups. No wallet connection, no signing, no transactions.",
    },
    about: {
      title: "About ExitRay",
      lead:
        "ExitRay is an open-source forensic tool for analyzing exit risk in Solana, Base, and BNB Chain token pools. It provides transparent, per-module provenance so you can verify what data was confirmed and what was not.",
      items: [
        {
          title: "Forensic Analysis",
          desc:
            "Analyzes pool reserves, liquidity lock status, mint/freeze authorities, and holder distributions to identify exit risk signals.",
        },
        {
          title: "Deterministic Models",
          desc:
            "Calculates risk indices using constant-product AMM assumptions, with confidence grades for each data module.",
        },
        {
          title: "Data Transparency",
          desc:
            "Sources data from GeckoTerminal, RugCheck (Solana), GoPlus (EVM), and Helius RPC. UNKNOWN means data was not available or not verified.",
        },
        {
          title: "Read-Only",
          desc:
            "No wallet connection required. No transactions are signed or sent. Safe to use with any address.",
        },
      ],
    },
    error: {
      title: "Scan failed",
      retry: "Retry scan",
      requestFailed: (status) => `Request failed (HTTP ${status}).`,
      unexpected: "Unexpected response shape from the API.",
      network: "Network error: the API did not respond. Try again shortly.",
      waking: "The backend did not become ready in time. Wait about a minute, then retry.",
      caNotRecognized:
        "Address not recognized or not supported yet. Check the address, or try a Solana, Base, or BNB Chain token.",
      providerUnavailable: "Data source is busy right now. Try again in a moment.",
      evmNotSupported:
        "EVM addresses are not supported yet. Share links are Solana-only.",
      chainRequired: "Select a chain for this EVM address, or use a Solana address.",
      chainUnsupported: "This chain is not supported yet. Try Solana, Base, or BNB Chain.",
      rateLimited: "Too many requests. Wait a moment and try again.",
      deviceRequired: "Device identifier required. Reload the page and try again.",
      rpcUnavailable: "Holder data unavailable: all RPC endpoints failed. Pool and security data shown; holder analysis skipped.",
      quotaExceeded: "Deep scan quota exceeded. Wait for reset or try a light report.",
      deepScanError: "Deep scan failed. Pool and security data shown; holder analysis skipped.",
      timeout: "Deep scan timed out. Partial data shown.",
      internal: "Internal server error. Try again shortly.",
    },
    footer: {
      sourcesLabel: "Data sources",
      sourcesText:
        "Market data by GeckoTerminal · Security by RugCheck (Solana), GoPlus (EVM), and Honeypot.is · Deep scan by Helius",
      disclaimerLabel: "Disclaimer",
      disclaimerLead: "Not financial advice.",
      disclaimerBody:
        "ExitRay presents on-chain data and deterministic models. Estimates assume a constant-product AMM and do not account for other holders’ reactions, MEV, or LP withdrawals. “UNKNOWN” means data was not available or not verified: it does not mean the token is free of risk. Always verify on the block explorer before acting.",
    },
 
    share: {
      title: "Shared Report",
      loading: "Loading report…",
      invalidMint: "Invalid contract address",
      errorTitle: "Report not available",
      unexpected:
        "The shared report could not be read: the API returned an unexpected response.",
      backHome: "Back to scan",
      scanAnother: "Scan another",
    },
 },
  id: {
    docTitle: "ExitRay: Forensik Risiko Exit",
    nav: {
      ariaLabel: "Navigasi utama",
      links: { scan: "Pindai", status: "Status", about: "Tentang", disclaimer: "Penafian" },
      langGroupLabel: "Bahasa",
      langOptionEn: "Ganti ke bahasa Inggris",
      langOptionId: "Ganti ke bahasa Indonesia",
      menuOpenLabel: "Buka menu navigasi",
      menuCloseLabel: "Tutup menu navigasi",
    },
    hero: {
      eyebrow: "Setiap angka punya sumber.",
      titleLead: "Forensik Risiko",
      titleShimmer: "Exit.",
      sub: "Tempel alamat kontrak untuk laporan pool dan keamanan.",
    },
    form: {
      label: "Alamat kontrak (CA)",
      placeholder: "Tempel alamat kontrak",
      hint: "Mint Solana (Base58) atau alamat EVM (0x…). Chain terdeteksi otomatis. Pemeriksaan hanya baca: tidak ada yang ditandatangani atau dikirim.",
      emptyHint: "Tempel alamat kontrak agar tombol Pindai bisa dipakai.",
      submit: "Pindai",
      submitting: "Memindai…",
      wakingHint: "Kunjungan pertama setelah jeda bisa menunggu sekitar satu menit saat backend gratis bangun. Halaman ini mencoba ulang otomatis.",
      deepScanHint: ({ stage, progress }) => `Deep scan: ${stage} (${progress}%)`,
    },
    ticker: {
      ariaLabel: "Ticker metrik",
      labels: {
        status: "Status",
        mode: "Mode",
        chain: "Jaringan",
        chains: "Jaringan",
        riskConfig: "Config risiko",
        sources: "Sumber",
        lastScan: "Pindai terakhir",
        cacheTtl: "TTL cache",
        api: "API",
        unknown: "Tidak diketahui",
        disclaimer: "Penafian",
        target: "Target",
        source: "Sumber",
        code: "Kode",
        mint: "Mint",
        dex: "DEX",
        reserve: "Cadangan",
        price: "Harga",
        lpStatus: "Status LP",
        lpLocked: "LP terkunci",
        mintAuth: "Mint auth",
        freezeAuth: "Freeze auth",
        honeypot: "Honeypot",
        buyTax: "Pajak beli",
        sellTax: "Pajak jual",
        security: "Keamanan",
        modules: "Modul",
        snapshot: "Cuplikan",
      },
      values: {
        idle: "MENUNGGU",
        readOnly: "HANYA BACA",
        notVerified: "BELUM DIVERIFIKASI",
        notFinancialAdvice: "BUKAN NASIHAT KEUANGAN",
        present: "ADA",
        notPresent: "TIDAK ADA",
        scanning: "MEMINDAI",
        failed: "GAGAL",
        networkError: "KESALAHAN JARINGAN",
        none: "TIDAK ADA",
        localApi: "API LOKAL",
        noData: "TIDAK ADA DATA",
        unavailable: "TIDAK TERSEDIA",
        modulesAllOk: (total) => `${total}/${total} OK`,
        modulesUnverified: (unknown, total) =>
          `${unknown} DARI ${total} BELUM DIVERIFIKASI`,
      },
    },
    status: {
      idle: "Menunggu: tempel alamat kontrak untuk memindai.",
      starting: "Membangunkan backend gratis. Biasanya kurang dari satu menit pada kunjungan pertama.",
      scanning: (mint) =>
        `Memindai ${mint.slice(0, 8)}…: mengambil modul pool dan keamanan.`,
      deep_scanning: (mint, stage, progress) =>
        `Deep scan ${mint.slice(0, 8)}…: ${stage} (${progress}%)`,
      ready: "Laporan siap: cuplikan di bawah. Verifikasi di block explorer sebelum bertindak.",
      partial: (code, warning) =>
        warning
          ? `Laporan parsial: ${warning}`
          : `Laporan parsial${code ? `: ${code}` : ""}`,
      failed: (code) => (code ? `Pemindaian gagal: ${code}` : "Pemindaian gagal."),
      unexpected: "Pemindaian gagal: respons tidak terduga.",
      network: "Pemindaian gagal: kesalahan jaringan.",
      waking: "Backend belum siap tepat waktu. Tunggu sekitar satu menit, lalu coba lagi.",
    },
    panel: {
      idleTitle: "Belum ada laporan",
      idleLead:
        "Tempel alamat kontrak (CA) di atas (Solana, Base, atau BNB Chain) lalu tekan Pindai. ExitRay mengembalikan laporan pada satu titik waktu dengan jejak asal data per modul, sehingga Anda selalu tahu bagian mana yang terkonfirmasi dan mana yang tidak.",
      poolName: "Pool",
      poolDesc: "Alamat, DEX, cadangan, dan harga pool teratas.",
      securityName: "Keamanan",
      securityDesc: "Mint/freeze authority, status LP, dan persentase penguncian.",
      modulesName: "Modul",
      modulesDesc:
        "Status tiap modul data: OK atau UNKNOWN, tidak pernah diberi nilai default secara diam-diam.",
      note: "Pemeriksaan hanya baca. Tanpa koneksi dompet, tanpa tanda tangan, tanpa transaksi.",
    },
    about: {
      title: "Tentang ExitRay",
      lead:
        "ExitRay adalah alat forensik open-source untuk menganalisis risiko keluar pada pool token Solana, Base, dan BNB Chain. Menyediakan proyeksi per-modul yang transparan sehingga Anda dapat memverifikasi data mana yang dikonfirmasi dan data mana yang tidak.",
      items: [
        {
          title: "Analisis Forensik",
          desc:
            "Menganalisis cadangan pool, status kunci LP, otoritas mint/freeze, dan distribusi pemegang untuk mengidentifikasi sinyal risiko keluar.",
        },
        {
          title: "Model Deterministik",
          desc:
            "Menghitung indeks risiko menggunakan asumsi AMM constant-product, dengan nilai kepercayaan untuk setiap modul data.",
        },
        {
          title: "Transparansi Data",
          desc:
            "Mengambil data dari GeckoTerminal, RugCheck (Solana), GoPlus (EVM), dan Helius RPC. UNKNOWN berarti data tidak tersedia atau tidak diverifikasi.",
        },
        {
          title: "Hanya Baca",
          desc:
            "Tidak memerlukan koneksi dompet. Tidak ada transaksi yang ditandatangani atau dikirim. Aman untuk digunakan dengan alamat mana pun.",
        },
      ],
    },
    error: {
      title: "Pemindaian gagal",
      retry: "Coba pindai lagi",
      requestFailed: (status) => `Permintaan gagal (HTTP ${status}).`,
      unexpected: "Bentuk respons API tidak terduga.",
      network: "Kesalahan jaringan: API tidak merespons. Coba lagi sebentar.",
      waking: "Backend belum siap tepat waktu. Tunggu sekitar satu menit, lalu coba lagi.",
      caNotRecognized:
        "Alamat tidak dikenali atau belum didukung. Periksa alamat, atau coba token Solana, Base, atau BNB Chain.",
      providerUnavailable: "Sumber data sedang sibuk. Coba lagi sebentar.",
      evmNotSupported:
        "Alamat EVM belum didukung. Tautan berbagi hanya untuk Solana.",
      chainRequired: "Pilih chain untuk alamat EVM ini, atau gunakan alamat Solana.",
      chainUnsupported: "Chain ini belum didukung. Coba Solana, Base, atau BNB Chain.",
      rateLimited: "Terlalu banyak permintaan. Tunggu sebentar lalu coba lagi.",
      deviceRequired: "Identitas perangkat diperlukan. Muat ulang halaman lalu coba lagi.",
      rpcUnavailable: "Data pemegang tidak tersedia: semua endpoint RPC gagal. Data pool dan keamanan ditampilkan; analisis pemegang dilewati.",
      quotaExceeded: "Kuota deep scan habis. Tunggu reset atau coba laporan ringan.",
      deepScanError: "Deep scan gagal. Data pool dan keamanan ditampilkan; analisis pemegang dilewati.",
      timeout: "Deep scan timeout. Data parsial ditampilkan.",
      internal: "Kesalahan server internal. Coba lagi sebentar.",
    },
    footer: {
      sourcesLabel: "Sumber data",
      sourcesText:
        "Data pasar oleh GeckoTerminal · Keamanan oleh RugCheck (Solana), GoPlus (EVM), dan Honeypot.is · Deep scan oleh Helius",
      disclaimerLabel: "Penafian",
      disclaimerLead: "Bukan nasihat keuangan.",
      disclaimerBody:
        "ExitRay menampilkan data on-chain dan model deterministik. Estimasi mengasumsikan AMM constant-product dan tidak memperhitungkan reaksi pemegang lain, MEV, atau penarikan LP. “UNKNOWN” berarti data tidak tersedia atau tidak diverifikasi: itu tidak berarti token bebas risiko. Selalu verifikasi di block explorer sebelum bertindak.",
    },
 
    share: {
      title: "Laporan Terbagi",
      loading: "Memuat laporan…",
      invalidMint: "Alamat kontrak tidak valid",
      errorTitle: "Laporan tidak tersedia",
      unexpected:
        "Laporan yang dibagikan tidak dapat dibaca: API mengembalikan respons yang tidak terduga.",
      backHome: "Kembali ke pindai",
      scanAnother: "Pindai lagi",
    },
 },
};

/** Render the status line from language-independent state. */
export function renderStatus(copy: PageCopy, state: StatusState): string {
  switch (state.kind) {
    case "scanning":
      return copy.status.scanning(state.mint);
    case "deep_scanning":
      return copy.status.deep_scanning(state.mint, state.stage, state.progress);
    case "failed":
      return copy.status.failed(state.code);
    case "partial":
      return copy.status.partial(state.code, state.warning);
    default:
      return copy.status[state.kind];
  }
}

/** Server `detail` wins (English, shown as-is); otherwise use our fallback. */
export function renderErrorMessage(copy: PageCopy, error: ScanError): string {
  // Known codes get localized copy; the server detail stays a technical
  // fallback for API consumers and unmapped codes.
  if (error.code === "CA_NOT_RECOGNIZED") return copy.error.caNotRecognized;
  if (error.code === "PROVIDER_UNAVAILABLE") return copy.error.providerUnavailable;
  if (error.code === "EVM_NOT_SUPPORTED") return copy.error.evmNotSupported;
  if (error.code === "CHAIN_REQUIRED") return copy.error.chainRequired;
  if (error.code === "CHAIN_UNSUPPORTED") return copy.error.chainUnsupported;
  if (error.code === "RATE_LIMITED") return copy.error.rateLimited;
  if (error.code === "DEVICE_REQUIRED") return copy.error.deviceRequired;
  if (error.code === "RPC_UNAVAILABLE") return copy.error.rpcUnavailable;
  if (error.code === "QUOTA_EXCEEDED") return copy.error.quotaExceeded;
  if (error.code === "DEEP_SCAN_ERROR") return copy.error.deepScanError;
  if (error.code === "TIMEOUT") return copy.error.timeout;
  if (error.code === "INTERNAL") return copy.error.internal;
  if (error.code === "SHARE_NOT_FOUND") return copy.share.unexpected;
  if (error.code === "INVALID_MINT") return copy.share.invalidMint;
  if (error.code === "SCAN_NOT_COMPLETED") return copy.share.unexpected;
  if (error.code === "SHARE_UNAVAILABLE") return copy.share.unexpected;
  if (error.detail) return error.detail;
  switch (error.fallback) {
    case "requestFailed":
      return copy.error.requestFailed(error.httpStatus ?? 0);
    case "unexpected":
      return copy.error.unexpected;
    case "waking":
      return copy.error.waking;
    case "evmNotSupported":
      return copy.error.evmNotSupported;
    default:
      return copy.error.network;
  }
}
