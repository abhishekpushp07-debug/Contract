import type { MetadataRoute } from "next";
import { connection } from "next/server";
import { rules } from "../lib/seo";

export default async function robots(): Promise<MetadataRoute.Robots> {
  await connection();  // read the settings per request, not at build
  return rules();
}
