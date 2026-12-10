/** UI language codes supported by the app. Shared by every copy module. */
export type Lang = "en" | "id";

/** Locale used for number, currency and percent formatting per language. */
export const LOCALES: Record<Lang, string> = { en: "en-US", id: "id-ID" };

/** Locale-aware integer formatting (module counts, pool counts). */
export function formatCount(value: number, lang: Lang): string {
  return value.toLocaleString(LOCALES[lang]);
}

/** Locale-aware percent formatting; input is the raw API string. */
export function formatPercent(value: string, lang: Lang): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return `${value}%`;
  return `${n.toLocaleString(LOCALES[lang])}%`;
}
