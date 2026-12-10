import type { ReactNode } from "react";
import { Inter, Instrument_Serif } from "next/font/google";
import { cookies } from "next/headers";
import "./globals.css";

// Self-hosted by Next at build time: no runtime request to the Google CDN.
const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const instrumentSerif = Instrument_Serif({
  subsets: ["latin"],
  weight: "400",
  style: "normal",
  variable: "--font-instrument",
  display: "swap",
  // Only used by .reading-title (below fold, post-scan): skip preload to
  // avoid "preloaded but not used" console warnings.
  preload: false,
});

// Read locale from cookie; default to "en".
async function getLang(): Promise<"en" | "id"> {
  const cookieStore = await cookies();
  const lang = cookieStore.get("exitray.lang")?.value;
  return lang === "id" ? "id" : "en";
}

export const metadata = {
  title: "ExitRay | ExitRisk - Forensics",
  description: "One-page exit-risk report for Solana, Base, and BNB Chain tokens. Not financial advice.",
  openGraph: {
    title: "ExitRay | ExitRisk - Forensics",
    description: "One-page exit-risk report for Solana, Base, and BNB Chain tokens. Not financial advice.",
  },
  twitter: {
    title: "ExitRay | ExitRisk - Forensics",
    description: "One-page exit-risk report for Solana, Base, and BNB Chain tokens. Not financial advice.",
  },
};

export const viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#030303",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const lang = await getLang();
  return (
    <html lang={lang}>
      <head />
      <body className={`${inter.variable} ${instrumentSerif.variable} scroll-smooth`}>{children}</body>
    </html>
  );
}