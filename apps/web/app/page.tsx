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
import { ensureBackendAwake, requestWake, waitForBackend } from "@/lib/backend-wake";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";
const LANG_STORAGE_KEY = "exitray.lang";
const DEVICE_STORAGE_KEY = "exitray.deviceId";
// Scan budget: healthy first result <=3s, complete <=15s. The hard stop is
// 7 minutes because the free-tier backend sleeps and measured cold wake is
// ~5-6 minutes. Retries share one deadline held in scanDeadlineRef, so a wake
// that outlasts the budget ends in a classified "still waking" message.
const TOTAL_TIMEOUT_MS = 420000;
const RETRY_DELAY_MS = 5000;
const RETRYABLE_STATUSES = [502, 503, 504];
// Deep scan polling config
const POLL_INTERVAL_MS = 2000;
const POLL_MAX_ATTEMPTS = 20; // ~40s max
const POLL_MAX_FAILURES = 2;

type Phase = "idle" | "loading" | "deep_scanning" | "error" | "ready" | "partial";

interface DeepScanState {
  scanId: string;
  stage: string;
  progress: number;
  errorCode?: string;
  warning?: string;
}

function getDeviceId(): string {
  try {
    const existing = window.localStorage.getItem(DEVICE_STORAGE_KEY);
    if (existing) return existing;
    const created =
      typeof crypto !== "undefined" && "randomUUID" in crypto
        ? crypto.randomUUID()
        : `device-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    window.localStorage.setItem(DEVICE_STORAGE_KEY, created);
    return created;
  } catch {
    return "anonymous-device";
  }
}

function isValidTarget(target: string): boolean {
  if (/^0x[0-9a-fA-F]{40}$/.test(target)) return true; // EVM
  return /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(target); // Solana base58
}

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
  const [deepScan, setDeepScan] = useState<DeepScanState | null>(null);
  // True once /api/wake reports the backend ready. Gates non-critical
  // backend reads (the metrics ticker) so they never hit a sleeping container.
  const [backendReady, setBackendReady] = useState(false);
  // Synchronous guard: two submits in the same tick must yield one request.
  const scanInFlight = useRef(false);
  const restoreFocusToStatus = useRef(false);
  const keepFocusOnRetry = useRef(false);
  const pollAbortRef = useRef<AbortController | null>(null);
  // One deadline per user scan, shared by every retry. A retry must not
  // restart the clock or a sleeping backend could keep it loading forever.
  const scanDeadlineRef = useRef<number | null>(null);
  // Generation counter: authoritative poll cancellation. The AbortController
  // ref alone is unreliable because pollDeepScan clears it in its finally.
  const pollGenRef = useRef(0);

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

  // Start the free-tier backend while the visitor pastes a mint. The container
  // sleeps after ~15 min idle; /api/wake sends SnapDeploy's wake signal
  // server-side on page load instead of waiting for submit. When the container
  // is cold, keep polling the same route so non-critical reads (ticker) stay
  // gated until the API genuinely answers. Failures are harmless: the scan
  // gate repeats the same flow with its own deadline.
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const wake = await requestWake();
      if (cancelled) return;
      if (wake.ok) {
        setBackendReady(true);
        return;
      }
      if (wake.detail) return; // platform refused (e.g. quota)
      const result = await waitForBackend(Date.now() + 180000, () => cancelled);
      if (!cancelled && result.ok) setBackendReady(true);
    })();
    return () => {
      cancelled = true;
    };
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

  // Cancel any in-flight deep scan poll on unmount or new scan
  function cancelPoll() {
    pollGenRef.current += 1;
    pollAbortRef.current?.abort();
    pollAbortRef.current = null;
  }

  async function startDeepScan(target: string): Promise<string | null> {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    try {
      const resp = await fetch(`${API_BASE}/v1/scans`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Device-ID": getDeviceId() },
        body: JSON.stringify({ mint: target }),
        signal: controller.signal,
      });
      const body = (await resp.json().catch(() => null)) as unknown;
      if (!resp.ok) {
        const problem = (body ?? {}) as Partial<ProblemDetails>;
        throw { code: problem.code, detail: problem.detail ?? problem.title, status: resp.status };
      }
      if (!body || typeof body !== "object" || !("scan_id" in body)) {
        throw { code: "UNEXPECTED", detail: "Invalid scan response", status: 500 };
      }
      return (body as { scan_id: string }).scan_id;
    } finally {
      clearTimeout(timeout);
    }
  }

  async function pollDeepScan(scanId: string): Promise<{
    status: string;
    progress: number;
    stage: string;
    result?: Report;
    error?: string;
    error_code?: string;
    warning?: string;
    sections?: Record<string, { status: string; reason?: string | null }>;
  } | null> {
    const controller = new AbortController();
    pollAbortRef.current = controller;
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const resp = await fetch(`${API_BASE}/v1/scans/${encodeURIComponent(scanId)}`, {
        signal: controller.signal,
      });
      if (!resp.ok) {
        return null;
      }
      return (await resp.json()) as {
        status: string;
        progress: number;
        stage: string;
        result?: Report;
        error?: string;
        error_code?: string;
        warning?: string;
        sections?: Record<string, { status: string; reason?: string | null }>;
      };
    } catch {
      return null;
    } finally {
      clearTimeout(timeout);
      if (pollAbortRef.current === controller) pollAbortRef.current = null;
    }
  }

  async function runDeepScanPoll(scanId: string, hasLightReport = false) {
    const gen = pollGenRef.current;
    const degradeToPartial = (warning: string, code?: string) => {
      setPhase("partial");
      setStatus({ kind: "partial", code, warning });
    };
    let failures = 0;
    for (let attempt = 0; attempt < POLL_MAX_ATTEMPTS; attempt++) {
      if (gen !== pollGenRef.current) return;
      const data = await pollDeepScan(scanId);
      if (gen !== pollGenRef.current) return;
      if (!data) {
        failures++;
        if (failures > POLL_MAX_FAILURES) {
          if (hasLightReport) {
            degradeToPartial("Deep scan unavailable; basic data shown.", "DEEP_SCAN_ERROR");
            return;
          }
          setError({
            code: "DEEP_SCAN_ERROR",
            fallback: "unexpected",
            detail: "Polling failed repeatedly",
          });
          setPhase("error");
          setStatus({ kind: "failed", code: "DEEP_SCAN_ERROR" });
          return;
        }
        await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
        continue;
      }
      failures = 0;
      const holdersSection = data.sections?.holders;
      setDeepScan({
        scanId,
        stage: data.stage,
        progress: data.progress,
        errorCode: data.error_code,
        warning: data.warning ?? holdersSection?.reason ?? undefined,
      });
      setStatus({
        kind: "deep_scanning",
        mint: scanId,
        stage: data.stage,
        progress: data.progress,
      });

      if (data.status === "completed" || data.status === "partial") {
        if (data.result) {
          setReport(data.result);
          setPhase(data.status === "partial" ? "partial" : "ready");
          setStatus({
            kind: data.status === "partial" ? "partial" : "ready",
            code: data.error_code,
            warning: data.warning,
          });
        } else if (data.error) {
          if (hasLightReport) {
            degradeToPartial(data.error, data.error_code);
          } else {
            setError({
              code: data.error_code ?? "DEEP_SCAN_ERROR",
              detail: data.error,
              fallback: "unexpected",
            });
            setPhase("error");
            setStatus({ kind: "failed", code: data.error_code });
          }
        }
        return;
      }
      if (data.status === "failed" || data.status === "timeout") {
        if (hasLightReport) {
          degradeToPartial(data.error ?? "Deep scan unavailable; basic data shown.", data.error_code);
        } else {
          setError({
            code: data.error_code ?? "DEEP_SCAN_ERROR",
            detail: data.error ?? "Deep scan failed",
            fallback: "unexpected",
          });
          setPhase("error");
          setStatus({ kind: "failed", code: data.error_code });
        }
        return;
      }
      await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
    }
    // Max attempts reached: keep the light result, mark deep as unavailable.
    if (gen !== pollGenRef.current) return;
    if (hasLightReport) {
      degradeToPartial("Deep scan still running; basic data shown.", "TIMEOUT");
      return;
    }
    setError({
      code: "TIMEOUT",
      fallback: "unexpected",
      detail: "Deep scan timed out",
    });
    setPhase("error");
    setStatus({ kind: "failed", code: "TIMEOUT" });
  }

  async function scan(event?: FormEvent, attempt = 0) {
    event?.preventDefault();
    const target = mint.trim();
    if (!target || scanInFlight.current) return;
    if (!isValidTarget(target)) {
      cancelPoll();
      setError({ code: "INVALID_MINT", fallback: "invalidMint" });
      setPhase("error");
      setStatus({ kind: "failed", code: "INVALID_MINT" });
      return;
    }
    scanInFlight.current = true;
    cancelPoll();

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
    setDeepScan(null);

    const startTime = Date.now();
    if (attempt === 0 || scanDeadlineRef.current === null) {
      scanDeadlineRef.current = startTime + TOTAL_TIMEOUT_MS;
    }
    const deadline = scanDeadlineRef.current;
    let outcome: "ready" | "error" | "deep_scan" = "error";
    let timeout: ReturnType<typeof setTimeout> | undefined;

    try {
      // Wake gate: SnapDeploy only starts a sleeping container through its
      // wake API. Polling the container itself returns 503 forever, so gate
      // the report call on /api/wake and keep the browser console clean.
      if (attempt === 0) {
        setStatus({ kind: "starting" });
        const gate = await ensureBackendAwake(deadline);
        if (!gate.ok) {
          setError({ fallback: "waking", detail: gate.detail });
          setPhase("error");
          setStatus({ kind: "waking" });
          return;
        }
        setBackendReady(true);
      }
      setStatus({ kind: "scanning", mint: target });

      // Per-attempt timeout starts after the gate: waiting for the backend
      // must not consume the 15s fetch budget.
      const attemptTimeoutMs = Math.max(
        1,
        Math.min(15000, deadline - Date.now()),
      );
      const controller = new AbortController();
      timeout = setTimeout(() => controller.abort(), attemptTimeoutMs);
      const resp = await fetch(
        `${API_BASE}/v1/tokens/${encodeURIComponent(target)}/report`,
        { signal: controller.signal },
      );
      const body = (await resp.json().catch(() => null)) as unknown;

      if (!resp.ok) {
        // 502/503/504 mean the free container is still waking. Retry until
        // the shared deadline instead of reporting a network error early.
        if (
          RETRYABLE_STATUSES.includes(resp.status) &&
          Date.now() < deadline
        ) {
          keepFocusOnRetry.current = restoreFocusToStatus.current;
          // A 503 here means the container slept between the gate and the
          // call; re-arm the wake signal before the next attempt.
          void requestWake();
          const delay = Math.min(RETRY_DELAY_MS, deadline - Date.now());
          setTimeout(() => void scan(undefined, attempt + 1), delay);
          return;
        }
        // Deadline reached with a wake status: say the backend is still
        // waking, not that the API did not respond.
        if (resp.status === 503) {
          setError({ fallback: "waking" });
          setPhase("error");
          setStatus({ kind: "waking" });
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
      // Light report succeeded - now start deep scan
      outcome = "deep_scan";
      setReport(body);
      setPhase("ready");
      setStatus({ kind: "ready" });
      setBackendReady(true);

      // Start deep scan in background. A deep-scan failure must never
      // discard the light report already on screen: degrade to partial.
      // Retry the start on a wake-status/network error: right after a cold
      // wake one edge can still answer 503 for a few seconds even though
      // the light report already succeeded on another edge.
      try {
        let scanId: string | null = null;
        for (let deepAttempt = 0; deepAttempt < 3 && !scanId; deepAttempt++) {
          try {
            scanId = await startDeepScan(target);
          } catch (err) {
            const status = (err as { status?: number } | null)?.status;
            const retryable =
              status === undefined || RETRYABLE_STATUSES.includes(status);
            if (!retryable || deepAttempt === 2 || Date.now() >= deadline) {
              throw err;
            }
            void requestWake();
            await new Promise((r) => setTimeout(r, 3000));
          }
        }
        if (scanId) {
          setPhase("deep_scanning");
          setStatus({ kind: "deep_scanning", mint: target, stage: "starting", progress: 0 });
          await runDeepScanPoll(scanId, true);
        }
      } catch {
        setPhase("partial");
        setStatus({ kind: "partial", warning: "Deep scan unavailable; basic data shown." });
      }
    } catch (err) {
      // Retry connection-level failures and per-attempt timeouts (backend
      // still waking) until the shared deadline. Only the deadline is
      // terminal: the wake page carries no CORS headers on a direct call,
      // which surfaces here as a TypeError.
      if (Date.now() < deadline) {
        keepFocusOnRetry.current = restoreFocusToStatus.current;
        void requestWake();
        const delay = Math.min(RETRY_DELAY_MS, deadline - Date.now());
        setTimeout(() => void scan(undefined, attempt + 1), delay);
        return;
      }
      // Check if it's a structured error from deep scan start
      if (err && typeof err === "object" && "code" in err) {
        const e = err as { code?: string; detail?: string; status?: number };
        setError({
          code: e.code,
          detail: e.detail,
          fallback: "requestFailed",
          httpStatus: e.status,
        });
        setPhase("error");
        setStatus({ kind: "failed", code: e.code });
      } else {
        setError({ fallback: "network" });
        setPhase("error");
        setStatus({ kind: "network" });
      }
    } finally {
      if (timeout !== undefined) clearTimeout(timeout);
      scanInFlight.current = false;
      if (restoreFocusToStatus.current) {
        restoreFocusToStatus.current = false;
        // One frame lets the ready/error state paint before focus moves.
        // On success, bring the risk card into view and focus it; on
        // error, return focus to the always-mounted status line.
        requestAnimationFrame(() => {
          if (outcome === "ready" || outcome === "deep_scan") {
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
              loading={phase === "loading" || phase === "deep_scanning"}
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
          ready={backendReady}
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

        {phase === "deep_scanning" && deepScan ? (
          <div className="deep-scan-progress" role="progressbar" aria-valuenow={deepScan.progress} aria-valuemin={0} aria-valuemax={100}>
            <div className="progress-bar">
              <div className="progress-fill" style={{ width: `${deepScan.progress}%` }} />
            </div>
            <p className="progress-label">
              {copy.form.deepScanHint?.({ stage: deepScan.stage, progress: deepScan.progress }) ?? `Deep scan: ${deepScan.stage} (${deepScan.progress}%)`}
            </p>
          </div>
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

        {phase === "partial" && report ? (
          <>
            <div className="partial-banner" role="alert">
              <span className="warning-icon" aria-hidden="true">⚠</span>
              <span>{renderStatus(copy, status)}</span>
            </div>
            <ReportCards report={report} lang={lang} />
          </>
        ) : null}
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