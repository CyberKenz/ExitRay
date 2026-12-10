// Shared display formatting: presentation only, never used for risk logic.
import type { Lang } from "@/lib/lang";

const LOCALES: Record<Lang, string> = { en: "en-US", id: "id-ID" };

export function formatUsd(value: string | null, lang: Lang = "en"): string | null {
  if (value === null) return null;
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  return `$${n.toLocaleString(LOCALES[lang], { maximumFractionDigits: 2 })}`;
}

export function formatPrice(value: string | null, lang: Lang = "en"): string | null {
  if (value === null) return null;
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  // Keep precision for sub-cent meme-coin prices.
  const digits = n !== 0 && Math.abs(n) < 0.01 ? 8 : 4;
  return `$${n.toLocaleString(LOCALES[lang], {
    minimumFractionDigits: 0,
    maximumFractionDigits: digits,
  })}`;
}

export function shortMint(address: string): string {
  if (address.length <= 16) return address;
  return `${address.slice(0, 8)}…${address.slice(-8)}`;
}

export function formatUtc(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return `${d.toISOString().slice(11, 19)} UTC`;
}
