// Same-origin wake gate for the free-tier SnapDeploy backend.
//
// Why this exists: the backend sleeps after ~15 min idle and, while asleep,
// returns a 503 HTML wake page for every path. Fetching that page from the
// browser neither wakes the container nor gives a usable response; it only
// fills the console with 503s. SnapDeploy's own wake page starts the container
// by calling its public wake API. This route does the same server-side, and
// exposes a health probe the client can poll without touching the container
// while it is asleep.
//
// GET  /api/wake -> { status: "ready" | "waking" | "blocked" | "unsupported" }
// POST /api/wake -> send one wake signal, then return the same shape.
import { NextResponse } from "next/server";
import { resolveWakeTarget } from "@/lib/wake-target";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

// Probe a real app route, not /health: SnapDeploy can answer the platform
// health check slightly before other paths stop serving the wake page. The
// version endpoint is cheap, has no provider calls, and proves the API router
// is serving JSON again.
const PROBE_PATH = "/v1/version";
const PROBE_TIMEOUT_MS = 4000;
const WAKE_TIMEOUT_MS = 10000;
// Coalesce callers that mount the page and submit within the same window.
const WAKE_DEDUPE_MS = 30000;
const NO_STORE = { "cache-control": "no-store" } as const;

// Best effort per server instance; a duplicate wake call is harmless.
let lastWakeRequestAt = 0;

type WakeStatus = "ready" | "waking" | "blocked" | "unsupported";

interface WakeBody {
  status: WakeStatus;
  detail?: string;
}

async function probe(origin: string): Promise<boolean> {
  try {
    const response = await fetch(`${origin}${PROBE_PATH}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
    });
    if (!response.ok) return false;
    const body = (await response.json().catch(() => null)) as {
      version?: unknown;
    } | null;
    return typeof body?.version === "string";
  } catch {
    return false;
  }
}

function currentTarget() {
  return resolveWakeTarget(process.env.API_PROXY_TARGET);
}

export async function GET(): Promise<NextResponse<WakeBody>> {
  const target = currentTarget();
  if (!target) {
    return NextResponse.json({ status: "unsupported" }, { headers: NO_STORE });
  }
  const ready = await probe(target.origin);
  return NextResponse.json(
    { status: ready ? "ready" : "waking" },
    { headers: NO_STORE },
  );
}

export async function POST(): Promise<NextResponse<WakeBody>> {
  const target = currentTarget();
  if (!target) {
    return NextResponse.json({ status: "unsupported" }, { headers: NO_STORE });
  }
  if (await probe(target.origin)) {
    return NextResponse.json({ status: "ready" }, { headers: NO_STORE });
  }
  if (!target.wakeUrl) {
    // Health probe says asleep, but this host has no known wake API. Report
    // "waking" so the client keeps its normal retry path.
    return NextResponse.json({ status: "waking" }, { headers: NO_STORE });
  }

  if (Date.now() - lastWakeRequestAt >= WAKE_DEDUPE_MS) {
    try {
      const response = await fetch(target.wakeUrl, {
        method: "POST",
        headers: { "content-type": "application/json" },
        cache: "no-store",
        signal: AbortSignal.timeout(WAKE_TIMEOUT_MS),
      });
      if (response.status === 402) {
        // Free plan exhausted or container cannot start. Surface the platform
        // message instead of polling until the scan deadline.
        const body = (await response.json().catch(() => null)) as {
          message?: unknown;
        } | null;
        return NextResponse.json(
          {
            status: "blocked",
            detail:
              typeof body?.message === "string" ? body.message : undefined,
          },
          { headers: NO_STORE },
        );
      }
      // Mark the signal only once the platform accepted it (or is already
      // waking us): a failed POST must stay retryable.
      if (response.ok || response.status === 429) {
        lastWakeRequestAt = Date.now();
      }
    } catch {
      // Best effort. The client keeps polling and a later POST retries.
    }
  }

  return NextResponse.json({ status: "waking" }, { headers: NO_STORE });
}
