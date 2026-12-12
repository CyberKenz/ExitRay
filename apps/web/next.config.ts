import type { NextConfig } from "next";
import { PHASE_PRODUCTION_BUILD } from "next/constants";

// Build output can go to a separate directory (NEXT_DIST_DIR=.next-build) so a
// production build never clobbers the `.next` directory of a running dev server.
export default function nextConfig(phase: string): NextConfig {
  // Production builds must embed a real API origin; never ship localhost.
  // Scoped to the build phase only: `next start` serves already-built
  // output and must not require the build-time env var again.
  if (phase === PHASE_PRODUCTION_BUILD && !process.env.NEXT_PUBLIC_API_BASE) {
    throw new Error("NEXT_PUBLIC_API_BASE is required for production builds");
  }
  // Same-origin mode: the browser calls /api/backend/* on our own origin and
  // Next proxies to the API. This removes CORS from the scan path, and a
  // SnapDeploy 503 "waking up" page becomes readable JSON-status instead of
  // an opaque net::ERR_FAILED.
  const apiProxyTarget = process.env.API_PROXY_TARGET?.trim().replace(/\/+$/, "") ?? "";
  const usesSameOriginProxy = (process.env.NEXT_PUBLIC_API_BASE ?? "").trim().startsWith("/");
  if (phase === PHASE_PRODUCTION_BUILD && usesSameOriginProxy && !apiProxyTarget) {
    throw new Error(
      "API_PROXY_TARGET is required when NEXT_PUBLIC_API_BASE is a same-origin path",
    );
  }
  return {
    distDir: process.env.NEXT_DIST_DIR ?? ".next",
    poweredByHeader: false,
    output: "standalone",
    // External rewrite, evaluated at build time. Empty when the app calls the
    // API directly (local dev, or an absolute NEXT_PUBLIC_API_BASE).
    rewrites: async () =>
      apiProxyTarget
        ? [{ source: "/api/backend/:path*", destination: `${apiProxyTarget}/:path*` }]
        : [],
    env: {
      NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE || "",
    },
    // Content-Security-Policy lives in middleware.ts (per-request nonce);
    // setting it here too would intersect with the nonce policy and block
    // Next.js inline flight scripts again.
    headers: async () => {
      return [
        {
          source: "/(.*)",
          headers: [
            { key: "X-Frame-Options", value: "DENY" },
            { key: "X-Content-Type-Options", value: "nosniff" },
            { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
            { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          ],
        },
      ];
    },
  };
}
