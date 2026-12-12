import { NextResponse, type NextRequest } from "next/server";

// Content-Security-Policy with a per-request nonce.
//
// Next.js emits inline flight-data <script> blocks; a plain
// script-src 'self' blocks them. The nonce lets those through while
// keeping inline execution closed to anything without the nonce.
// This middleware is the ONLY place the CSP header is set: setting it
// also in next.config.ts headers() would make browsers enforce both
// policies (intersection), and the nonce-less copy would still block.
export function middleware(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const isDev = process.env.NODE_ENV === "development";

  let apiOrigin = "http://localhost:8001";
  try {
    apiOrigin = new URL(
      process.env.NEXT_PUBLIC_API_BASE || apiOrigin,
    ).origin;
  } catch {
    // Same-origin proxy mode (`/api/backend`): new URL throws. 'self' in
    // connect-src already covers it, so drop the extra origin.
    apiOrigin = "";
  }

  // React Refresh uses eval in development only; production stays strict.
  const scriptSrc = isDev
    ? `'self' 'nonce-${nonce}' 'unsafe-eval'`
    : `'self' 'nonce-${nonce}'`;

  const csp = [
    "default-src 'self'",
    `connect-src 'self' ${apiOrigin}`,
    "img-src 'self' data:",
    "style-src 'self' 'unsafe-inline'",
    `script-src ${scriptSrc}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
  ].join("; ");

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);

  const response = NextResponse.next({
    request: { headers: requestHeaders },
  });
  response.headers.set("Content-Security-Policy", csp);
  return response;
}

export const config = {
  matcher: [
    "/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|woff2|woff|ttf|otf)$).*)",
  ],
};
