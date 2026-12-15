import type { Metadata } from "next";
import { connection } from "next/server";
import { liveStatus } from "../../lib/banner";
import { current, live } from "../../lib/search";
import Directory from "./directory";

export const metadata: Metadata = {
  title: "contract · Tender portals",
  description: "Find Indian public procurement portals and notice boards by area, sector or group."
};

export default async function Portals() {
  // A live edition renders per request. Sample and local builds stay prerendered.
  if (live) await connection();
  return <Directory live={live && !!liveStatus(current().edition)}/>;
}
