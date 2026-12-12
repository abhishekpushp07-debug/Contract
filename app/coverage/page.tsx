import type { Metadata } from "next";
import { connection } from "next/server";
import { register } from "../../lib/register";
import RegisterView from "./register-view";

export const metadata: Metadata = {
  title: "contract · Source coverage",
  description: "Check archived sources, failed refreshes and gaps by state, union territory or issuing office."
};

export default async function CoveragePage() {
  // Render the requested filters on first paint, including links to unavailable revisions.
  await connection();
  return <RegisterView register={register}/>;
}
