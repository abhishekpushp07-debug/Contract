import type { MetadataRoute } from "next";
import { connection } from "next/server";
import { entries } from "../lib/seo";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  await connection();  // read the settings and the edition per request, not at build
  return entries();
}
