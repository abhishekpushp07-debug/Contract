import type { Metadata } from "next";
import type { ReactNode } from "react";
import { connection } from "next/server";
import "@fontsource-variable/inter/index.css";
import "@fontsource-variable/manrope/index.css";
import "@fontsource-variable/noto-sans-devanagari/index.css";
import "./globals.css";
import { live } from "../lib/search";
import { site } from "../lib/site";

// The name, canonical origin and indexing come from settings. A live site reads them per request; sample and local
// builds stay prerendered and read them at build.
export async function generateMetadata(): Promise<Metadata> {
  if (live) await connection();
  const { name, url, indexable } = site();
  return {
    title: `${name} · Discover Indian public tenders`,
    // Live builds do not know in advance which edition they will serve, so they name no archive.
    description: live
      ? "Search Indian public tenders and check lot-specific deadlines, amendments and official documents."
      : "Search archived Indian public tenders and check lot-specific deadlines, amendments and official documents.",
    ...(url && { metadataBase: new URL(url) }),
    robots: { index: indexable, follow: indexable }
  };
}

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en-IN"><body>{children}</body></html>;
}
