import { notFound } from "next/navigation";
import { connection } from "next/server";
import { liveStatus } from "../../../lib/banner";
import Discovery from "../../discovery";
import { worksitePath, type Place } from "../../../lib/cards";
import { current, live, QueryError } from "../../../lib/search";

export default async function Worksite({ params }: { params: Promise<{ place: string[] }> }) {
  // Render a live edition per request, and answer both searches from that edition.
  if (live) await connection();
  const { search, statePaths, edition } = current();
  const { place: parts } = await params;
  const [key, kind, name] = parts;
  const state = Object.keys(statePaths).find(s => statePaths[s] === "/worksites/" + key);
  if (!state || !(parts.length === 1 || (parts.length === 3 && ["district", "city"].includes(kind)))) notFound();
  const place: Place = { state, ...(kind && { [kind]: name }) };
  if (!worksitePath(statePaths, place)) notFound();
  const initial = search({});
  // Only canonical district labels from the worksite facet get landing pages.
  if (place.district && !initial.districts.some(p => p.district === name && p.state === state)) notFound();
  try {
    const results = search(place);
    if (!results.total) notFound();
    return <Discovery initial={initial} statePaths={statePaths} live={liveStatus(edition)} landing={{ place, results }}/>;
  } catch (error) {
    if (error instanceof QueryError) notFound();
    throw error;
  }
}
