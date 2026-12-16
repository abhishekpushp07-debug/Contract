import { completeness, centralUnread } from "../../lib/completeness";
import type { Edition } from "../../lib/search";
import type { Query, Results } from "../../lib/catalogue";

// Integer percent of lots, rounded down: 99.9% never reads as 100%.
export const percent = (part: number, whole: number) => whole ? Math.floor(part * 100 / whole) + "%" : "–";

/** Live sites only: how much of the open data carries each field. Sample and local builds render nothing. */
export default function CompletenessSection({ live, search, statePaths, edition }: {
  live: boolean; search: (query: Query, all?: boolean) => Results; statePaths: Record<string, string>; edition?: Edition;
}) {
  if (!live) return null;
  const { asOf, states, central, totals } = completeness(search);
  const updated = edition?.generatedAt ? edition.generatedAt.replace("T", " ").slice(0, 16) + " UTC" : asOf;
  return <section className="wrap completeness" aria-labelledby="completeness-heading">
    <h2 id="completeness-heading">Completeness of the live data</h2>
    <p>Counts of open lots in the data served now (updated {updated}). A lot counts when the portal published that field and the crawler has read its detail page; the rest fill in as details are read.</p>
    <div className="completeness-scroll" tabIndex={0} role="region" aria-label="Completeness by state">
      <table>
        <caption>By state</caption>
        <thead><tr><th scope="col">State</th><th scope="col">Open tenders</th><th scope="col">District %</th><th scope="col">Estimate %</th>
          <th scope="col">EMD %</th><th scope="col">Documents %</th><th scope="col">Departments</th></tr></thead>
        <tbody>{states.map(row => <tr key={row.state}>
          <th scope="row">{statePaths[row.state] ? <a className="text-link" href={statePaths[row.state]}>{row.state}</a> : row.state}</th>
          <td>{row.tenders}</td><td>{percent(row.withDistrict, row.lots)}</td><td>{percent(row.withEstimate, row.lots)}</td>
          <td>{percent(row.withEmd, row.lots)}</td><td>{percent(row.withDocuments, row.lots)}</td><td>{row.departments}</td>
        </tr>)}</tbody>
        <tfoot><tr><th scope="row">All states</th><td>{totals.tenders}</td><td>{percent(totals.withDistrict, totals.lots)}</td>
          <td>{percent(totals.withEstimate, totals.lots)}</td><td>{percent(totals.withEmd, totals.lots)}</td>
          <td>{percent(totals.withDocuments, totals.lots)}</td><td>{totals.departments}</td></tr></tfoot>
      </table>
    </div>
    {central.length > 0 && <div className="completeness-scroll" tabIndex={0} role="region" aria-label="Completeness by central buyer">
      <table>
        <caption>Central buyers</caption>
        <thead><tr><th scope="col">Buyer</th><th scope="col">Open tenders</th><th scope="col">Estimate %</th><th scope="col">Documents %</th><th scope="col">States</th></tr></thead>
        <tbody>{central.map(row => <tr key={row.buyer}>
          <th scope="row">{row.buyer}</th><td>{row.tenders}</td><td>{percent(row.withEstimate, row.lots)}</td>
          <td>{percent(row.withDocuments, row.lots)}</td><td>{row.states}</td>
        </tr>)}</tbody>
      </table>
    </div>}
    <p className="completeness-note">Not read yet: {centralUnread.map(([who, why]) => who + " (" + why + ")").join("; ")}.</p>
  </section>;
}
