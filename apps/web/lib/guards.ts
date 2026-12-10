// Type guards for validating API responses. Never mutate; reject invalid shapes.
import type { Report } from "@/components/report-types";

/** Minimum safe structure for any record-like value. */
export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Validate a module status record: keys are strings, values are "ok"|"unknown"|"partial". */
function isModuleStatus(value: unknown): value is Record<string, string> {
  if (!isRecord(value)) return false;
  return Object.values(value).every((v) => typeof v === "string");
}

/** Validate pool object (optional chain field). */
function isPool(value: unknown): value is NonNullable<Report["pool"]> {
  if (!isRecord(value)) return false;
  if (typeof value.address !== "string") return false;
  if (value.dex !== undefined && value.dex !== null && typeof value.dex !== "string") return false;
  if (value.reserve_usd !== undefined && value.reserve_usd !== null && typeof value.reserve_usd !== "string") return false;
  if (value.price_usd !== undefined && value.price_usd !== null && typeof value.price_usd !== "string") return false;
  return true;
}

/** Validate security object. */
function isSecurity(value: unknown): value is NonNullable<Report["security"]> {
  if (!isRecord(value)) return false;
  if (typeof value.lp_status !== "string") return false;
  if (value.lp_pct_locked !== undefined && value.lp_pct_locked !== null && typeof value.lp_pct_locked !== "string") return false;
  if (value.mint_authority_present !== undefined && value.mint_authority_present !== null && typeof value.mint_authority_present !== "boolean") return false;
  if (value.freeze_authority_present !== undefined && value.freeze_authority_present !== null && typeof value.freeze_authority_present !== "boolean") return false;
  // Optional EVM fields
  if (value.owner_renounced !== undefined && value.owner_renounced !== null && typeof value.owner_renounced !== "boolean") return false;
  if (value.is_proxy !== undefined && value.is_proxy !== null && typeof value.is_proxy !== "boolean") return false;
  if (value.hidden_owner !== undefined && value.hidden_owner !== null && typeof value.hidden_owner !== "boolean") return false;
  if (value.is_mintable !== undefined && value.is_mintable !== null && typeof value.is_mintable !== "boolean") return false;
  if (value.is_honeypot !== undefined && value.is_honeypot !== null && typeof value.is_honeypot !== "boolean") return false;
  if (value.buy_tax !== undefined && value.buy_tax !== null && typeof value.buy_tax !== "string") return false;
  if (value.sell_tax !== undefined && value.sell_tax !== null && typeof value.sell_tax !== "string") return false;
  if (value.owner_address !== undefined && value.owner_address !== null && typeof value.owner_address !== "string") return false;
  if (value.transfer_pausable !== undefined && value.transfer_pausable !== null && typeof value.transfer_pausable !== "boolean") return false;
  if (value.is_blacklisted !== undefined && value.is_blacklisted !== null && typeof value.is_blacklisted !== "boolean") return false;
  if (value.cannot_sell_all !== undefined && value.cannot_sell_all !== null && typeof value.cannot_sell_all !== "boolean") return false;
  if (value.slippage_modifiable !== undefined && value.slippage_modifiable !== null && typeof value.slippage_modifiable !== "boolean") return false;
  if (value.can_take_back_ownership !== undefined && value.can_take_back_ownership !== null && typeof value.can_take_back_ownership !== "boolean") return false;
  if (value.owner_change_balance !== undefined && value.owner_change_balance !== null && typeof value.owner_change_balance !== "boolean") return false;
  return true;
}

/** Validate risk assessment object. */
export function isRiskAssessment(value: unknown): value is NonNullable<Report["risk"]> {
  if (!isRecord(value)) return false;
  if (typeof value.risk_index !== "string" && value.risk_index !== null) return false;
  if (typeof value.band !== "string") return false;
  if (typeof value.confidence_grade !== "string") return false;
  if (typeof value.confidence !== "string") return false;
  if (!Array.isArray(value.components)) return false;
  if (!Array.isArray(value.penalties)) return false;
  // Optional fields
  if (value.partial !== undefined && typeof value.partial !== "boolean") return false;
  if (value.index_min !== undefined && value.index_min !== null && typeof value.index_min !== "string") return false;
  if (value.index_max !== undefined && value.index_max !== null && typeof value.index_max !== "string") return false;
  return true;
}

/** Validate a complete report from the API. */
export function isReport(value: unknown): value is Report {
  if (!isRecord(value)) return false;
  if (!isModuleStatus(value.modules)) return false;
  const pool = value.pool;
  if (pool !== null && !isPool(pool)) return false;
  const security = value.security;
  if (security !== null && !isSecurity(security)) return false;
  if (value.risk !== undefined && value.risk !== null && !isRiskAssessment(value.risk)) return false;
  // Optional meta
  if (value.meta !== undefined && value.meta !== null && !isRecord(value.meta)) return false;
  // Optional pool_count
  if (value.pool_count !== undefined && typeof value.pool_count !== "number") return false;
  return true;
}

/** Share envelope: scan_id, mint, result, timestamps, share_url. */
export interface ShareEnvelope {
  scan_id: string;
  mint: string;
  result: Report;
  created_at?: string;
  expires_at?: string;
  share_url?: string;
}

/** Validate a share envelope response. */
export function isShareEnvelope(value: unknown): value is ShareEnvelope {
  if (!isRecord(value)) return false;
  if (typeof value.scan_id !== "string") return false;
  if (typeof value.mint !== "string") return false;
  if (!isReport(value.result)) return false;
  if (value.created_at !== undefined && typeof value.created_at !== "string") return false;
  if (value.expires_at !== undefined && typeof value.expires_at !== "string") return false;
  if (value.share_url !== undefined && typeof value.share_url !== "string") return false;
  return true;
}