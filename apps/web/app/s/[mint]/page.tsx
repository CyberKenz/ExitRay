"use client";

import { useEffect, useState } from "react";
import { ReportCards, ReportSkeleton } from "@/components/ReportCards";
import type { Lang } from "@/lib/lang";
import { pageCopy, renderErrorMessage, type ScanError } from "@/lib/i18n";
import { MetricsTicker } from "@/components/MetricsTicker";
import { NavPill } from "@/components/NavPill";
import type { Report } from "@/components/report-types";
import { isShareEnvelope } from "@/lib/guards";
import { ensureBackendAwake, requestWake } from "@/lib/backend-wake";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";
const LANG_STORAGE_KEY = "exitray.lang";

type StatusState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; error: ScanError }
  | { kind: "ready" };

function readStoredLang(): Lang | null {
  try {
    const raw = window.localStorage.getItem(LANG_STORAGE_KEY);
    return raw === "en" || raw === "id" ? raw : null;
  } catch {
    return null;
  }
}

export default function SharePage() {
  const [lang, setLang] = useState<Lang>("en");
  const [phase, setPhase] = useState<StatusState>({ kind: "idle" });
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState<ScanError | null>(null);

  const copy = pageCopy[lang];

  useEffect(() => {
    const stored = readStoredLang();
    if (stored) setLang(stored);
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    // Share page has distinct title; don't override with generic one.
    document.title = copy.share.title;
  }, [lang, copy.share.title]);

  function handleLangChange(next: Lang) {
    setLang(next);
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next);
      document.cookie = `exitray.lang=${next}; path=/; max-age=31536000; samesite=lax`;
    } catch {
      // Storage may be unavailable (private mode).
    }
  }

  // Extract mint from URL path; trim and decodeURIComponent for safety.
  const rawMint = typeof window !== "undefined" ? decodeURIComponent(window.location.pathname.split("/").pop() ?? "") : "";
  const mint = rawMint.trim();

  useEffect(() => {
    if (!mint) {
      setPhase({ kind: "error", error: { fallback: "invalidMint" } });
      return;
    }

    setPhase({ kind: "loading" });
    setError(null);

    let disposed = false;
    let cleanup: (() => void) | undefined;
    // Backend may be asleep: retry with backoff (5s, 20s, 45s) after the wake
    // gate, whether the wake page arrives as a 503 or a connection failure.
    const retryDelays = [5000, 20000, 45000];
    const scheduleRetry = (attempt: number) => {
      if (attempt >= retryDelays.length || disposed) return false;
      setTimeout(() => {
        if (disposed) return;
        cleanup = load(attempt + 1);
      }, retryDelays[attempt]);
      return true;
    };
    const load = (attempt: number) => {
      const controller = new AbortController();
      // 120s: free-tier backend may sleep; wake can exceed 45s.
      const timeout = setTimeout(() => controller.abort(), 120000);

      fetch(`${API_BASE}/v1/share/mint/${encodeURIComponent(mint)}`, {
        signal: controller.signal,
      })
        .then(async (resp) => {
          const body = (await resp.json().catch(() => null)) as unknown;
          if (!resp.ok) {
            if ([502, 503, 504].includes(resp.status) && scheduleRetry(attempt)) {
              void requestWake();
              return;
            }
            const problem = (body ?? {}) as Record<string, unknown>;
            const code = typeof problem.code === "string" ? problem.code : undefined;
            const detail = typeof problem.detail === "string" ? problem.detail : undefined;
            const err: ScanError = {
              code,
              detail,
              fallback:
                resp.status === 503
                  ? "waking"
                  : code === "EVM_NOT_SUPPORTED"
                    ? "evmNotSupported"
                    : "requestFailed",
              httpStatus: resp.status,
            };
            setError(err);
            setPhase({ kind: "error", error: err });
            return;
          }
          if (!isShareEnvelope(body)) {
            const err: ScanError = { fallback: "unexpected" };
            setError(err);
            setPhase({ kind: "error", error: err });
            return;
          }
          setReport(body.result);
          setPhase({ kind: "ready" });
        })
        .catch(() => {
          if (scheduleRetry(attempt)) {
            void requestWake();
            return;
          }
          const err: ScanError = { fallback: "network" };
          setError(err);
          setPhase({ kind: "error", error: err });
        })
        .finally(() => clearTimeout(timeout));

      return () => {
        clearTimeout(timeout);
        controller.abort();
      };
    };

    // Wake the free-tier backend first, then call the API only once its
    // health probe answers. The old flow polled the sleeping container and
    // logged a 503 for every retry.
    const deadline = Date.now() + 180000;
    void (async () => {
      const gate = await ensureBackendAwake(deadline);
      if (disposed) return;
      if (!gate.ok) {
        const err: ScanError = { fallback: "waking", detail: gate.detail };
        setError(err);
        setPhase({ kind: "error", error: err });
        return;
      }
      cleanup = load(0);
    })();

    return () => {
      disposed = true;
      cleanup?.();
    };
    // lang intentionally excluded: language only changes copy, not data.
  }, [mint]);

  return (
    <div className="page page-share">
      {/* Ambient orbs: decorative, behind all content. */}
      <div className="orbs" aria-hidden="true">
        <span className="orb orb-violet" />
        <span className="orb orb-cyan" />
      </div>

      <NavPill lang={lang} onLangChange={handleLangChange} />

      {/* Server wrapper generates metadata; this is the client shell. */}
      <header className="hero shell hero-share" id="share">
        <p className="eyebrow reveal">{copy.share.title}</p>
        <h1 className="hero-title reveal">{mint ? mint.slice(0, 8) + "…" + mint.slice(-8) : copy.share.invalidMint}</h1>
        <p className="hero-sub reveal">{copy.share.scanAnother}</p>
      </header>

      <main className="shell main">
        {phase.kind === "loading" ? (
          <ReportSkeleton lang={lang} />
        ) : phase.kind === "error" && error ? (
          <div className="alert" role="alert">
            <div className="alert-head">
              <h2 className="alert-title">{copy.share.errorTitle}</h2>
              {error.code ? <span className="code-chip">{error.code}</span> : null}
            </div>
            <p className="alert-detail">{renderErrorMessage(copy, error)}</p>
            <a href="/" className="btn">{copy.share.backHome}</a>
          </div>
        ) : phase.kind === "ready" && report ? (
          <>
            <MetricsTicker report={report} phase={"ready"} mint={mint} lang={lang} />
            <ReportCards report={report} lang={lang} />
          </>
        ) : null}
      </main>

      <footer className="footer" id="disclaimer">
        <div className="shell footer-inner">
          <div className="footer-brand-block">
            <p className="footer-sources">
              <span className="footer-sources-label">{copy.footer.sourcesLabel}:</span>{" "}
              {copy.footer.sourcesText}
            </p>
          </div>
          <span className="footer-rule" aria-hidden="true" />
          <div className="footer-note">
            <p className="footer-label">{copy.footer.disclaimerLabel}</p>
            <p className="disclaimer">
              <strong>{copy.footer.disclaimerLead}</strong> {copy.footer.disclaimerBody}
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}