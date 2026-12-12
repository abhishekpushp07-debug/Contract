import { useEffect, useRef, useState, type ReactNode } from "react";
import { ArrowUpRight, ChevronDown } from "lucide-react";
import type { SourceTrace, Tender } from "../lib/catalogue";
import styles from "./notice-sources.module.css";

function SourceLink({ url, children }: { url: string; children: ReactNode }) {
  return <a href={url} target="_blank" rel="noopener noreferrer">
    <span>{children}</span><ArrowUpRight size={15} aria-hidden="true"/>
  </a>;
}

type Props = {
  tender: Pick<Tender, "id" | "reference" | "source">;
  lotId: string;
  date: (value: string) => string;
};

function Instructions({ trace, lotId, date }: Omit<Props, "tender"> & { trace: SourceTrace }) {
  const page = trace.instructionsUrl.match(/#page=(\d+)$/)?.[1];
  const changes = trace.changes.filter(change => change.lot === lotId);
  // The editorial qualification can discuss a different lot's corrections.
  const qualification = !changes.length ? "No correction for this lot appears in the archive."
    : changes.length === trace.changes.length ? trace.qualification
    : "The archive may omit later corrections for this lot.";
  return <>
    <SourceLink url={trace.noticeUrl}>Notice issued <time dateTime={trace.issuedOn}>{date(trace.issuedOn)}</time></SourceLink>
    <p>{trace.instructions}</p>
    <SourceLink url={trace.instructionsUrl}>Original instructions{page && " (page " + page + ")"}</SourceLink>
    {changes.map(change => <SourceLink key={change.url} url={change.url}>
      Correction issued <time dateTime={change.issuedOn}>{date(change.issuedOn)}</time>
    </SourceLink>)}
    {trace.amendmentUrl && trace.amendmentUrl !== trace.noticeUrl &&
      <SourceLink url={trace.amendmentUrl}>Issuer’s amendments board</SourceLink>}
    <p className={styles.limit}>{qualification}</p>
  </>;
}

export default function NoticeSources({ tender: { id, reference, source }, lotId, date }: Props) {
  const summary = useRef<HTMLElement>(null);
  const [open, setOpen] = useState(false);
  const [result, setResult] = useState<SourceTrace | "error">();

  useEffect(() => {
    if (!open || result) return;
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const response = await fetch(`/api/v1/tenders/${encodeURIComponent(id)}/sources`, { signal });
        if (!response.ok) throw new Error(String(response.status));
        const trace: SourceTrace = await response.json();
        if (trace.reference !== reference || trace.noticeUrl !== source ||
            !trace.instructionsUrl?.startsWith("https://") || !Number.isFinite(Date.parse(trace.issuedOn)) ||
            !Array.isArray(trace.changes) || trace.changes.some(c => !Number.isFinite(Date.parse(c.issuedOn)))) {
          throw new Error("Invalid notice");
        }
        if (!signal.aborted) setResult(trace);
      } catch {
        if (!signal.aborted) setResult("error");
      }
    }
    void load();
    return () => controller.abort();
  }, [open, result, id, reference, source]);

  return <details className={styles.sources} onToggle={event => {
    setOpen(event.currentTarget.open);
    if (!event.currentTarget.open && result === "error") setResult(undefined);
  }}>
    <summary ref={summary}>Bidding instructions and corrections<ChevronDown size={17} aria-hidden="true"/></summary>
    {open && <div className={styles.body}>
      {!result ? <p role="status">Loading archived instructions…</p>
        : result === "error" ? <p role="alert">Could not load the archived instructions.{" "}
          <button type="button" className="text-link" onClick={() => {
            summary.current?.focus({ preventScroll: true });
            setResult(undefined);
          }}>Try again</button>
        </p> : <Instructions trace={result} lotId={lotId} date={date}/>}
    </div>}
  </details>;
}
