import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/inter/index.css";
import "@fontsource-variable/manrope/index.css";
import "@fontsource-variable/noto-sans-devanagari/index.css";
import "./globals.css";
import { live } from "../lib/search";

export const metadata: Metadata = {
  title: "contract · Discover Indian public tenders",
  // Live builds do not know in advance which edition they will serve, so they name no archive.
  description: live
    ? "Search Indian public tenders and check lot-specific deadlines, amendments and official documents."
    : "Search archived Indian public tenders and check lot-specific deadlines, amendments and official documents.",
  robots: { index: false, follow: false }
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en-IN"><body>{children}</body></html>;
}
