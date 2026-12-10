// Response types for GET /v1/tokens/{mint}/report (fields mirror the API contract).

// Decimal values cross the API as strings (AGENTS.md: money/token values use
// Decimal or raw strings, never floats). The UI parses only for display.
export type RiskAssessment = {
  risk_index: string | null;
  band: string;
  partial?: boolean;
  index_min?: string | null;
  index_max?: string | null;
  confidence_grade: string;
  confidence: string;
  components: Array<{
    name: string;
    score: string | null;
    weight: string;
    weighted_score: string | null;
    reason: string | null;
  }>;
  penalties: Array<{
    reason: string;
    penalty: string;
  }>;
};

export type Pool = {
  address: string;
  dex: string | null;
  reserve_usd: string | null;
  price_usd: string | null;
  chain?: string;
} | null;

export type Security = {
  mint_authority_present: boolean | null;
  freeze_authority_present: boolean | null;
  lp_status: string;
  lp_pct_locked: string | null;
  // EVM fields (ADR-0007); absent/null = not verified, never "safe".
  chain?: string;
  owner_address?: string | null;
  owner_renounced?: boolean | null;
  is_proxy?: boolean | null;
  hidden_owner?: boolean | null;
  can_take_back_ownership?: boolean | null;
  owner_change_balance?: boolean | null;
  is_mintable?: boolean | null;
  transfer_pausable?: boolean | null;
  is_blacklisted?: boolean | null;
  is_honeypot?: boolean | null;
  buy_tax?: string | null;
  sell_tax?: string | null;
  cannot_sell_all?: boolean | null;
  slippage_modifiable?: boolean | null;
} | null;

export type ReportMeta = {
  mint?: string;
  generated_at?: string;
  depth?: string;
  chain?: string;
  chain_type?: string;
};

export type Report = {
  modules: Record<string, string>;
  pool: Pool;
  security: Security;
  /** Optional envelope fields returned by the API; rendered only when present. */
  meta?: ReportMeta;
  pool_count?: number;
  /** Optional risk assessment envelope; rendered only when present. */
  risk?: RiskAssessment;
};

/** RFC 9457 problem details (application/problem+json) with the `code` extension. */
export type ProblemDetails = {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  code?: string;
};

/** Envelope returned by GET /v1/share/mint/{mint}. The report lives in `result`. */
export type ShareEnvelope = {
  scan_id: string;
  mint: string;
  result: Report;
  created_at?: string;
  expires_at?: string;
  share_url?: string;
};
