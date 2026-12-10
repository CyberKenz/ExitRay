import type { ReactNode } from "react";
import { isShareEnvelope } from "@/lib/guards";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8001";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ mint: string }>;
}): Promise<{ title: string; description: string }> {
  const { mint } = await params;
  const decodedMint = decodeURIComponent(mint);

  try {
    const resp = await fetch(`${API_BASE}/v1/share/mint/${encodeURIComponent(decodedMint)}`, {
      next: { revalidate: 3600 },
    });
    if (!resp.ok) {
      return {
        title: "ExitRay | Token Not Found",
        description: "The requested share link could not be loaded.",
      };
    }
    const body = (await resp.json()) as unknown;
    if (!isShareEnvelope(body)) {
      return {
        title: "ExitRay | Invalid Share",
        description: "The share data is invalid or incomplete.",
      };
    }
    const shortMint = decodedMint.slice(0, 8) + "…" + decodedMint.slice(-8);
    return {
      title: `ExitRay Report | ${shortMint}`,
      description: `Exit-risk analysis for token ${shortMint}.`,
    };
  } catch {
    return {
      title: "ExitRay | Share Unavailable",
      description: "Unable to load share data. The API may be temporarily unavailable.",
    };
  }
}

export default function ShareLayout({ children }: { children: ReactNode }) {
  return <>{children}</>;
}