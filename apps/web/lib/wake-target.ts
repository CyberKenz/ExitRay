// Derive the SnapDeploy wake target from the server-side proxy target.
//
// The free-tier container sleeps after ~15 min idle and answers every request
// with a 503 "Waking up your container..." HTML page. Only the platform's
// public wake API actually starts it:
//   POST https://snapdeploy.dev/api/public/wake/<subdomain>
// This module is pure so both the route handler and unit tests can use it.

export interface WakeTarget {
  /** Stable origin used for the readiness probe (no trailing slash). */
  origin: string;
  /** Public wake endpoint, or null when the host is not a SnapDeploy container. */
  wakeUrl: string | null;
}

const SNAPDEPLOY_SUFFIXES = [
  ".containers.snapdeploy.app",
  ".containers.snapdeploy.dev",
] as const;

function snapdeployWakeUrl(url: URL): string | null {
  const host = url.hostname.toLowerCase();
  const suffix = SNAPDEPLOY_SUFFIXES.find((candidate) => host.endsWith(candidate));
  if (!suffix) return null;
  const subdomain = host.slice(0, -suffix.length);
  // Exactly one label before the platform suffix, e.g. "exitray-03d98".
  if (!subdomain || subdomain.includes(".")) return null;
  if (!/^[a-z0-9][a-z0-9-]*$/i.test(subdomain)) return null;
  return `https://snapdeploy.dev/api/public/wake/${encodeURIComponent(subdomain)}`;
}

/** Parse API_PROXY_TARGET into an origin plus an optional SnapDeploy wake URL. */
export function resolveWakeTarget(
  raw: string | undefined | null,
): WakeTarget | null {
  if (!raw) return null;
  let url: URL;
  try {
    url = new URL(raw.trim());
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  return { origin: url.origin, wakeUrl: snapdeployWakeUrl(url) };
}
