import type { NextConfig } from "next";

// Production builds must embed a real API origin; never ship localhost.
if (process.env.NODE_ENV === "production" && !process.env.NEXT_PUBLIC_API_BASE) {
  throw new Error("NEXT_PUBLIC_API_BASE is required for production builds");
}

// Build output can go to a separate directory (NEXT_DIST_DIR=.next-build) so a
// production build never clobbers the `.next` directory of a running dev server.
const nextConfig: NextConfig = {
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  poweredByHeader: false,
  output: "standalone",
  // Production build requires NEXT_PUBLIC_API_BASE; fail if missing.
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

export default nextConfig;