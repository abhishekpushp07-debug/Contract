import { useContext, useEffect, useState } from "react";
import { LiveContext } from "./live-context";
import { ChevronDown } from "lucide-react";

type CoverageSnapshot = typeof import("../lib/search").coverage;

// preload lets a render test show the loaded table without a fetch. The site never passes it.
export default function Coverage({ records, asOf, preload }: { records: number; asOf: string; preload?: CoverageSnapshot }) {
  const live = useContext(LiveContext);
  const [snapshot, setSnapshot] = useState<CoverageSnapshot | undefined>(preload);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    fetch("/api/v1/coverage", { signal: controller.signal, cache: "no-cache" })
      .then(async response => {
        if (!response.ok) throw new Error("Coverage unavailable");
        const data: CoverageSnapshot = await response.json();
        if (data.mode !== "archive" || data.asOf !== asOf || data.records !== records) {
          throw new Error("Archive edition mismatch");
        }
        if (!controller.signal.aborted) setSnapshot(data);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [asOf, records, attempt]);

  return <details className="coverage">
    <summary>Coverage by state and union territory <ChevronDown size={16}/></summary>
    {error ? <p role="alert">The breakdown for this edition is unavailable. <button className="text-link" onClick={() => setAttempt(attempt + 1)}>Retry</button></p>
      : !snapshot ? <p role="status">{live ? "Checking coverage…" : "Checking the archive…"}</p> :
      <>
        <p>{live
          ? "Records with a known worksite can appear in more than one area. A dash means no record has an identified worksite there. Other tenders may exist."
          : "Records with a known worksite can appear in more than one area. A dash means this sample has no identified worksite there. Other tenders may exist."}</p>
        <p>Of {snapshot.records} records, {snapshot.recordsWithoutAssignedWorksiteState} lack a confirmed state or territory and {snapshot.recordsWithoutAssignedDistrict} lack a confirmed district. They remain available without location filters.</p>
        <p>As of {snapshot.directory.asOf}, the directory has evidence for {snapshot.directory.verifiedDistricts} of its {snapshot.directory.namedDistricts} listed districts. This is a partial list. Filters show districts with recorded worksites.</p>
        <table aria-label={live ? "Records by known worksite" : "Archived records by known worksite"}>
          <thead><tr><th scope="col">Worksite</th><th scope="col">Records</th></tr></thead>
          <tbody>{snapshot.jurisdictions.map(area =>
            <tr key={area.name}><th scope="row">{area.name}</th><td>{area.recordsWithKnownWorksite || "—"}</td></tr>
          )}</tbody>
        </table>
      </>}
  </details>;
}
