// Browser-side wake gate for the free-tier backend.
//
// In production NEXT_PUBLIC_API_BASE is "/api/backend" (same-origin proxy).
// The browser talks to /api/wake, which probes and wakes the container
// server-side, so it never fetches the sleeping container itself and never
// logs the 503 wake page. Local dev with an absolute API base skips the gate.

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export const WAKE_GATE_ENABLED = API_BASE.startsWith("/api/backend");

const WAKE_ENDPOINT = "/api/wake";
const POLL_INTERVAL_MS = 3000;

export type WakeGateResult = { ok: true } | { ok: false; detail?: string };

interface WakeResponse {
  status?: "ready" | "waking" | "blocked" | "unsupported";
  detail?: string;
}

async function readWakeResponse(
  response: Response,
): Promise<WakeResponse | null> {
  try {
    return (await response.json()) as WakeResponse;
  } catch {
    return null;
  }
}

function interpret(body: WakeResponse | null): WakeGateResult | null {
  if (!body) return null;
  // "unsupported" means there is no proxy target to gate (local dev).
  if (body.status === "ready" || body.status === "unsupported") {
    return { ok: true };
  }
  if (body.status === "blocked") return { ok: false, detail: body.detail };
  if (body.status === "waking") return { ok: false };
  return null;
}

/** Send one wake signal. Safe to call on mount and again before a scan. */
export async function requestWake(): Promise<WakeGateResult> {
  if (!WAKE_GATE_ENABLED) return { ok: true };
  try {
    const response = await fetch(WAKE_ENDPOINT, {
      method: "POST",
      cache: "no-store",
    });
    return interpret(await readWakeResponse(response)) ?? { ok: false };
  } catch {
    return { ok: false };
  }
}

/** Poll the server-side health probe until ready or the shared deadline. */
export async function waitForBackend(
  deadline: number,
  isCancelled?: () => boolean,
): Promise<WakeGateResult> {
  if (!WAKE_GATE_ENABLED) return { ok: true };

  while (Date.now() < deadline) {
    if (isCancelled?.()) return { ok: false };
    try {
      const response = await fetch(WAKE_ENDPOINT, { cache: "no-store" });
      const result = interpret(await readWakeResponse(response));
      if (result?.ok) return result;
      if (result?.detail) return result; // blocked: polling cannot help
    } catch {
      // Transient probe failure; keep polling until the deadline.
    }
    const delay = Math.min(POLL_INTERVAL_MS, deadline - Date.now());
    if (delay > 0) {
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
  return { ok: false };
}

/** One-shot gate: wake if needed, then wait until the API answers. */
export async function ensureBackendAwake(
  deadline: number,
  isCancelled?: () => boolean,
): Promise<WakeGateResult> {
  if (!WAKE_GATE_ENABLED) return { ok: true };
  const wake = await requestWake();
  if (wake.ok) return wake;
  if (wake.detail) return wake; // blocked by the platform
  return waitForBackend(deadline, isCancelled);
}
