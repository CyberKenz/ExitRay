import Image from "next/image";
import { useEffect, useRef, useState, type CSSProperties } from "react";
import { pageCopy, type PageCopy } from "@/lib/i18n";
import type { Report } from "./report-types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";
const SPEED_PX_PER_SEC = 40;

type Tone = "" | "ok" | "risk" | "unknown" | "violet" | "cyan";
type Item = { label: string; value: string; tone: Tone } | { logo: true };
type TickerCopy = PageCopy["ticker"];

type Props = {
  report: Report | null;
  phase: "idle" | "loading" | "deep_scanning" | "error" | "ready" | "partial";
  mint: string;
  errorCode?: string;
  lang: string;
  /** Fetch /v1/health only after the backend wake gate says it is ready. */
  ready?: boolean;
};

type HealthInfo = {
  riskConfigVersion?: string;
  cacheTtlS?: number;
  chains?: string[];
};

const CHAIN_PRIORITY = ["solana", "base", "bsc"];

function chainDisplay(chains: string[] | undefined): string {
  // F-12: no hardcoded chain list. Health endpoint (registry) is the source.
  if (!chains || chains.length === 0) return "-";
  const ordered = [...chains].sort((a, b) => {
    const ia = CHAIN_PRIORITY.indexOf(a);
    const ib = CHAIN_PRIORITY.indexOf(b);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });
  return ordered.map((c) => (c === "solana" ? "SOL" : c.toUpperCase())).join(" · ");
}

/**
 * Seamless horizontal marquee (single source of items, rendered into two
 * identical groups; the second is aria-hidden). Group content repeats until
 * wider than the viewport; duration = group width / SPEED so motion speed
 * is constant at every viewport size. Animation is transform-only.
 */
export function MetricsTicker({ lang, ready = true }: Props) {
  const copy = pageCopy[lang as "en" | "id"].ticker;
  const l = copy.labels;
  const v = copy.values;

  const [health, setHealth] = useState<HealthInfo>({});
  const [repeat, setRepeat] = useState(2);
  const [durationS, setDurationS] = useState(40);
  const viewportRef = useRef<HTMLDivElement>(null);
  const groupRef = useRef<HTMLDivElement>(null);

  // Risk config version / cache TTL / live chains come from the API health
  // endpoint (single source: config/risk.yaml + config/chains.yaml).
  useEffect(() => {
    // On a cold free-tier container this request would hit the wake page and
    // log a 503 in the console. Wait for the page-level wake gate instead.
    if (!ready) return;
    let cancelled = false;
    fetch(`${API_BASE}/v1/health`)
      .then((r) => (r.ok ? r.json() : null))
      .then((body) => {
        if (cancelled || !body) return;
        setHealth({
          riskConfigVersion:
            typeof body.risk_config_version === "string" ? body.risk_config_version : undefined,
          cacheTtlS: typeof body.cache_ttl_s === "number" ? body.cache_ttl_s : undefined,
          chains: Array.isArray(body.chains) ? body.chains : undefined,
        });
      })
      .catch(() => {
        // Ticker still renders with "-" fallbacks; never block the page.
      });
    return () => {
      cancelled = true;
    };
  }, [ready]);

  const items: Item[] = [
    { logo: true },
    { label: l.chains, value: chainDisplay(health.chains), tone: "" },
    { label: l.sources, value: "GECKOTERMINAL · RUGCHECK · GOPLUS", tone: "" },
    { label: l.disclaimer, value: v.notFinancialAdvice, tone: "violet" },
  ];
  const itemsKey = JSON.stringify(items);

  // Measure group width; repeat content until group >= viewport, then set
  // duration from width so speed stays constant. Re-measures on resize.
  useEffect(() => {
    const viewport = viewportRef.current;
    const group = groupRef.current;
    if (!viewport || !group) return;
    const measure = () => {
      const groupWidth = group.scrollWidth;
      const viewportWidth = viewport.clientWidth;
      if (groupWidth === 0 || viewportWidth === 0) return;
      const singleWidth = groupWidth / repeat;
      const needed = Math.max(1, Math.ceil(viewportWidth / singleWidth));
      if (needed !== repeat) {
        setRepeat(needed);
        return;
      }
      setDurationS(Math.max(1, groupWidth / SPEED_PX_PER_SEC));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [repeat, itemsKey]);

  const renderGroup = (duplicate: boolean) => (
    <div
      className="ticker-group"
      aria-hidden={duplicate ? "true" : undefined}
      ref={duplicate ? undefined : groupRef}
    >
      {Array.from({ length: repeat }).flatMap((_, copyIdx) =>
        items.map((item, i) =>
          "logo" in item ? (
            <span className="tk-item tk-logo-item" key={`${copyIdx}-logo-${i}`}>
              <Image
                className="tk-logo"
                src="/exitray_logo.png"
                alt={duplicate ? "" : "ExitRay"}
                width={644}
                height={418}
                aria-hidden={duplicate ? "true" : undefined}
              />
            </span>
          ) : (
            <span className="tk-item" key={`${copyIdx}-${item.label}-${i}`}>
              <span className="tk-label">{item.label}</span>
              <span className={`tk-value${item.tone ? ` tk-${item.tone}` : ""}`}>{item.value}</span>
            </span>
          ),
        ),
      )}
    </div>
  );

  return (
    <section className="ticker">
      <div
        className="ticker-viewport"
        ref={viewportRef}
        tabIndex={0}
        role="region"
        aria-label={copy.ariaLabel}
      >
        <div
          className="ticker-track"
          style={{ "--marquee-duration": `${durationS}s` } as CSSProperties}
        >
          {renderGroup(false)}
          {renderGroup(true)}
        </div>
      </div>
    </section>
  );
}
