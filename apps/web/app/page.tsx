"use client";

import Image from "next/image";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { MetricsTicker } from "@/components/MetricsTicker";
import { NavPill } from "@/components/NavPill";
import { ReportCards, ReportSkeleton } from "@/components/ReportCards";
import { ScanForm } from "@/components/ScanForm";
import { AboutSection } from "@/components/AboutSection";
import type { ProblemDetails, Report } from "@/components/report-types";
import type { Lang } from "@/lib/lang";
import {
  pageCopy,
  renderErrorMessage,
  renderStatus,
  type ScanError,
  type StatusState,
} from "@/lib/i18n";
import { isReport } from "@/lib/guards";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8001";
const LANG_STORAGE_KEY = "exitray.lang";
// Free-tier cold start: SnapDeploy answers with a 503 "waking up" page that
// carries no CORS headers, so the browser reports it as a network failure.
// Retry with growing delay until the total deadline (~3 min) covers the wake.
const TOTAL_TIMEOUT_MS = 180000;
const RETRY_DELAYS_MS = [5000, 10000, 15000, 20000, 25000];

type Phase = "idle" | "loading" | "error" | "ready";

function readStoredLang(): Lang | null {
  try {
    const raw = window.localStorage.getItem(LANG_STORAGE_KEY);
    return raw === "en" || raw === "id" ? raw : null;
  } catch {
    return null;
  }
}

export default function Home() {
  const [lang, setLang] = useState<Lang>("en");
  const [mint, setMint] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState<ScanError | null>(null);
  const [report, setReport] = useState<Report | null>(null);
  const [status, setStatus] = useState<StatusState>({ kind: "idle" });
  const [navHidden, setNavHidden] = useState(false);
  // Synchronous guard: two submits in the same tick must yield one request.
  const scanInFlight = useRef(false);
  const restoreFocusToStatus = useRef(false);
  const keepFocusOnRetry = useRef(false);

  const copy = pageCopy[lang];

  // Restore the stored language after mount (SSR always renders "en").
  useEffect(() => {
    const stored = readStoredLang();
    if (stored) setLang(stored);
  }, []);

  // Keep <html lang> and the document title in sync with the UI language.
  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = copy.docTitle;
  }, [lang, copy.docTitle]);

  // Warm the free-tier backend while the visitor pastes a mint. A sleeping
  // container takes up to ~2 minutes to wake; this starts the wake on page
  // load instead of on submit. Failures are harmless — the scan surfaces them.
  useEffect(() => {
    void fetch(`${API_BASE}/health`, { cache: "no-store" }).catch(() => {});
  }, []);

  // Hide navbar on scroll down past 100px, show on scroll up.
  useEffect(() => {
    let lastScrollY = window.scrollY;
    let ticking = false;
    const updateNav = () => {
      const currentY = window.scrollY;
      if (currentY > lastScrollY && currentY > 100) {
        setNavHidden(true);
      } else if (currentY < lastScrollY) {
        setNavHidden(false);
      }
      lastScrollY = currentY;
      ticking = false;
    };
    const onScroll = () => {
      if (!ticking) {
        window.requestAnimationFrame(updateNav);
        ticking = true;
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function handleLangChange(next: Lang) {
    setLang(next);
    try {
      window.localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // Storage may be unavailable (private mode): the UI still switches.
    }
  }

  async function scan(event?: FormEvent, attempt = 0) {
    event?.preventDefault();
    const target = mint.trim();
    if (!target || scanInFlight.current) return;
    scanInFlight.current = true;

    // Restore keyboard focus on completion only if the user was inside the
    // form when the scan started (never steal focus from elsewhere).
    // Retries preserve the original attempt's focus intent.
    const active = document.activeElement;
    restoreFocusToStatus.current =
      keepFocusOnRetry.current ||
      (active instanceof HTMLElement && active.closest("form.scan") !== null);
    keepFocusOnRetry.current = false;

    setPhase("loading");
    setError(null);
    setReport(null);
    setStatus({ kind: "scanning", mint: target });

    const startTime = Date.now();
    const deadline = startTime + TOTAL_TIMEOUT_MS;
    // Per-attempt timeout: never more than 2 min, and never past the deadline.
    const attemptTimeoutMs = Math.min(120000, deadline - startTime);
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), attemptTimeoutMs);
    let outcome: "ready" | "error" = "error";

    try {
      const resp = await fetch(
        `${API_BASE}/v1/tokens/${encodeURIComponent(target)}/report`,
        { signal: controller.signal },
      );
      const body = (await resp.json().catch(() => null)) as unknown;

      if (!resp.ok) {
        // 502/503/504 usually mean the free container is still waking. Retry
        // until the total deadline is reached.
        if (
          [502, 503, 504].includes(resp.status) &&
          attempt < RETRY_DELAYS_MS.length &&
          Date.now() < deadline
        ) {
          keepFocusOnRetry.current = restoreFocusToStatus.current;
          const delay = Math.min(
            RETRY_DELAYS_MS[attempt],
            deadline - Date.now(),
          );
          setTimeout(() => void scan(undefined, attempt + 1), delay);
          return;
        }
        const problem = (body ?? {}) as Partial<ProblemDetails>;
        // Server RFC 9457 messages are English and shown as-is; only our own
        // fallbacks go through the dictionary.
        setError({
          code: problem.code,
          detail: problem.detail ?? problem.title,
          fallback: "requestFailed",
          httpStatus: resp.status,
        });
        setPhase("error");
        setStatus({ kind: "failed", code: problem.code });
        return;
      }
      if (!isReport(body)) {
        setError({ fallback: "unexpected" });
        setPhase("error");
        setStatus({ kind: "unexpected" });
        return;
      }
      outcome = "ready";
      setReport(body);
      setPhase("ready");
      setStatus({ kind: "ready" });
    } catch (err) {
      const aborted =
        (err instanceof DOMException && err.name === "AbortError") ||
        (err instanceof Error && err.name === "AbortError");
      // Retry connection-level failures (backend still waking) until the
      // total deadline. A deadline-exceeded timeout is terminal: retrying
      // forever reads as stuck.
      if (
        !aborted &&
        attempt < RETRY_DELAYS_MS.length &&
        Date.now() < deadline
      ) {
        keepFocusOnRetry.current = restoreFocusToStatus.current;
        const delay = Math.min(
          RETRY_DELAYS_MS[attempt],
          deadline - Date.now(),
        );
        setTimeout(() => void scan(undefined, attempt + 1), delay);
        return;
      }
      setError({ fallback: "network" });
      setPhase("error");
      setStatus({ kind: "network" });
    } finally {
      clearTimeout(timeout);
      scanInFlight.current = false;
      if (restoreFocusToStatus.current) {
        restoreFocusToStatus.current = false;
        // One frame lets the ready/error state paint before focus moves.
        // On success, bring the risk card into view and focus it; on
        // error, return focus to the always-mounted status line.
        requestAnimationFrame(() => {
          if (outcome === "ready") {
            const card = document.getElementById("card-risk");
            if (card) {
              const reduced = window.matchMedia(
                "(prefers-reduced-motion: reduce)",
              ).matches;
              card.scrollIntoView({
                behavior: reduced ? "auto" : "smooth",
                block: "start",
              });
              card.focus({ preventScroll: true });
              return;
            }
          }
          document.getElementById("status-line")?.focus();
        });
      }
    }
  }

  return (
    <div className="page">
      {/* Ambient violet/cyan orbs: decorative, behind all content. */}
      <div className="orbs" aria-hidden="true">
        <span className="orb orb-violet" />
        <span className="orb orb-cyan" />
        <span className="orb orb-violet-2" />
      </div>

      <NavPill
        lang={lang}
        onLangChange={handleLangChange}
        hidden={navHidden}
      />

      {/* Main landmark wraps hero, ticker, status, and results. */}
      <main className="shell main">
        <section className="hero shell" id="scan">
          <p className="eyebrow reveal">{copy.hero.eyebrow}</p>
          <h1 className="hero-title reveal" style={{ animationDelay: "0.1s" }}>
            {copy.hero.titleLead}{" "}
            <span className="shimmer">{copy.hero.titleShimmer}</span>
          </h1>
          <p className="hero-sub reveal" style={{ animationDelay: "0.2s" }}>
            {copy.hero.sub}
          </p>
          <div className="hero-form reveal" style={{ animationDelay: "0.3s" }}>
            <ScanForm
              value={mint}
              onChange={setMint}
              onSubmit={scan}
              loading={phase === "loading"}
              lang={lang}
            />
          </div>
        </section>

        <MetricsTicker
          report={report}
          phase={phase}
          mint={mint.trim()}
          errorCode={error?.code}
          lang={lang}
        />

        <p
          className="status"
          id="status-line"
          role="status"
          aria-live="polite"
          tabIndex={-1}
          data-state={phase}
        >
          {renderStatus(copy, status)}
        </p>

        {phase === "loading" ? (
          <p className="scan-waking-hint">{copy.form.wakingHint}</p>
        ) : null}

        {phase === "idle" ? (
          <section className="panel" aria-labelledby="idle-title">
            <h2 id="idle-title">{copy.panel.idleTitle}</h2>
            <p className="panel-lead">{copy.panel.idleLead}</p>
            <ul className="coverage">
              <li>
                <span className="cov-name">{copy.panel.poolName}</span>{" "}
                {copy.panel.poolDesc}
              </li>
              <li>
                <span className="cov-name">{copy.panel.securityName}</span>{" "}
                {copy.panel.securityDesc}
              </li>
              <li>
                <span className="cov-name">{copy.panel.modulesName}</span>{" "}
                {copy.panel.modulesDesc}
              </li>
            </ul>
            <p className="panel-note">{copy.panel.note}</p>
          </section>
        ) : null}

        {phase === "error" && error ? (
          <div className="alert" role="alert">
            <div className="alert-head">
              <h2 className="alert-title">{copy.error.title}</h2>
              {error.code ? <span className="code-chip">{error.code}</span> : null}
            </div>
            <p className="alert-detail">{renderErrorMessage(copy, error)}</p>
            <button type="button" className="btn" onClick={() => void scan()}>
              {copy.error.retry}
            </button>
          </div>
        ) : null}

        {phase === "loading" ? <ReportSkeleton lang={lang} /> : null}

        {phase === "ready" && report ? <ReportCards report={report} lang={lang} /> : null}
      </main>

      <AboutSection lang={lang} />

      <footer className="footer" id="disclaimer">
        <div className="shell footer-inner">
          <div className="footer-brand-block">
            <p className="footer-brand">
              <Image
                className="footer-logo"
                src="/exitray_logo.png"
                alt="ExitRay"
                width={644}
                height={418}
              />
            </p>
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
