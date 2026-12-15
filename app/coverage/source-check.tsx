import { ArrowRight, ArrowUpRight, ChevronDown, CircleAlert, FileCheck2, MapPin } from "lucide-react";
import type { SourceCheck } from "../../lib/register-query";
import { date } from "../records";
import styles from "./register.module.css";

const stages = { candidate: "Candidate", archive: "Archive", active: "Active", unavailable: "Unavailable" };
const permissions = { unreviewed: "Unreviewed", "link-only": "Link only", mirror: "Mirroring permitted" };
const auditStatus = { stale: "Stale audit", current: "Current audit", unmeasured: "Unmeasured" };

export function CheckTime({ value }: {value: string | null}) {
  if (!value) return <>Not recorded</>;
  const clock = new Date(value).toISOString().slice(11, 19);
  return <time dateTime={value} className={styles.time}>{date(value)} <span>{clock} UTC</span></time>;
}

function Audit({ row: { freshness, audit } }: {row: SourceCheck}) {
  if (!audit || freshness === "unmeasured") return null;
  const lag = (minutes: number | null) => minutes === null ? "Unmeasured" : minutes + " min";
  return <>
    <h4>{auditStatus[freshness]} · Sampled {date(audit.sampled)}</h4>
    <dl className={styles.facts}>
      <div><dt>Notice recall</dt><dd>{audit.total ? audit.matched + " / " + audit.total : "Unmeasured"}</dd></div>
      <div><dt>Audit window</dt><dd>{date(audit.from)} – {date(audit.to)}</dd></div>
      <div><dt>Sample size</dt><dd>{audit.total}</dd></div>
      <div><dt>Accessible files</dt><dd>{audit.accessible ?? "Not recorded"}</dd></div>
      <div><dt>Source delay</dt><dd>{lag(audit.sourceLagMinutes)}</dd></div>
      <div><dt>Amendment delay</dt><dd>{lag(audit.amendmentLagMinutes)}</dd></div>
    </dl>
  </>;
}

export default function SourceCard({ row }: {row: SourceCheck}) {
  const listing = row.checkScope === "listing";
  const failed = row.result === "failed";
  const host = row.official && new URL(row.official).hostname;
  const examples = row.records.length;
  return <article className={styles.card} data-source-id={row.sourceId} aria-label={row.source + " · " + row.buyer}>
    <div className={styles.meta}>
      {failed ? <span className="status changed">
        <CircleAlert size={14}/>{listing ? "Refresh failed" : "Sample check failed"}
        {row.httpStatus !== null && " · HTTP " + row.httpStatus}
      </span> : row.result === "success" ?
        <span className="status"><FileCheck2 size={14}/>{listing ? "Listing checked" : "Sample checked"}</span> :
        <span className={styles.unknown}>Not checked yet</span>}
      <span className={styles.region}><MapPin size={14}/>{row.state}</span>
      {row.freshness !== "unmeasured" && <span className={row.freshness === "stale" ? "status changed" : "status"}>
        {auditStatus[row.freshness]}
      </span>}
    </div>
    <h3>{row.source}</h3>
    <p>{row.buyer}{!listing && <> · {examples} archived {examples === 1 ? "invitation" : "invitations"}</>}</p>
    {row.official && <a className={"text-link " + styles.issuer} href={row.official}
      aria-label={"Issuer page for " + row.source + " on " + host + " (opens in a new tab)"}
      target="_blank" rel="noopener noreferrer">{host}<ArrowUpRight size={15}/></a>}
    {listing && row.retainedCount !== null && <p className={styles.retained}>
      <strong>{row.retainedCount} earlier {row.retainedCount === 1 ? "invitation" : "invitations"} retained</strong> across
      offices on this site. This sample shows {examples} for this department.
    </p>}
    <details className={styles.details}>
      <summary>
        <span className={styles.clock}>Last attempt<CheckTime value={row.lastAttempt}/></span>
        <span className={styles.clock}>Last successful check<CheckTime value={row.lastSuccess}/></span>
        <span className={styles.show}>Evidence &amp; gaps<ChevronDown size={16}/></span>
      </summary>
      <div className={styles.evidence}>
        <h4>Archived invitations</h4>
        {examples ? <ul>{row.records.map(record => <li key={record.id}>
          <a className="text-link" href={"/?tender=" + encodeURIComponent(record.id)}>
            {record.reference}<ArrowRight size={15}/>
          </a>
          <span>Checked <CheckTime value={record.checked}/></span>
        </li>)}</ul> : <p>No public examples in this sample.</p>}
        {!row.official && <p>No shared issuer page confirmed. Check the links on each invitation.</p>}
        <h4>{listing ? "Site listing" : "Sample checks"}</h4>
        <dl className={styles.facts}>
          <div><dt>Channel roles</dt><dd>{row.roles.join(", ") || "Not recorded"}</dd></div>
          <div><dt>Stage</dt><dd>{stages[row.stage]}</dd></div>
          <div><dt>Mirror permission</dt><dd>{permissions[row.permission]}</dd></div>
        </dl>
        {row.gaps.length > 0 && <p><strong>Gaps</strong> · {row.gaps.join(" · ")}</p>}
        <Audit row={row}/>
      </div>
    </details>
  </article>;
}
