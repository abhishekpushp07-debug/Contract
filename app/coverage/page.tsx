import type { Metadata } from "next";
import { connection } from "next/server";
import { register } from "../../lib/register";
import RegisterView from "./register-view";
import CompletenessSection from "./completeness";
import { current, live, statePaths } from "../../lib/search";

export const metadata: Metadata = {
  title: "contract · Source coverage",
  description: "Check archived sources, failed refreshes and gaps by state, union territory or issuing office."
};

export default async function CoveragePage() {
  // Render the requested filters on first paint, including links to unavailable revisions.
  await connection();
  // A live edition renders per request. Before one loads (or when stale) the page is the archive page.
  const { search, edition } = current();
  return <RegisterView register={register}>
    <CompletenessSection live={live && edition?.source === "live" && !edition.stale} search={search} statePaths={statePaths} edition={edition}/>
  </RegisterView>;
}
