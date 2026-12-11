import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/inter/index.css";
import "@fontsource-variable/manrope/index.css";
import "@fontsource-variable/noto-sans-devanagari/index.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "contract · Discover Indian public tenders",
  description: "Search archived Indian public tenders and check lot-specific deadlines, amendments and official documents.",
  robots: { index: false, follow: false }
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en-IN"><body>{children}</body></html>;
}
