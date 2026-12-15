import { useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  Archive, ArrowRight, ArrowUpRight, Bookmark, Check, Clock3, FileText, History, Link2, MapPin, X
} from "lucide-react";
import type { Lot, Tender } from "../lib/catalogue";
import { checkedAt, checkWarning, issuerTime as stamp, correction, documents, lotPath, portalFileLine, sourceFor, worksitePath, type StatePaths } from "../lib/cards";
import { lotDetail } from "../lib/notices";
import styles from "./notice-detail.module.css";
import NoticeSources from "./notice-sources";
import { LiveContext } from "./live-context";

const dates = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
});
const money = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
export function date(value?: string) {
  if (!value) return "Unconfirmed";
  // Lot timestamps are local to the issuer. Do not shift their displayed day.
  return dates.format(new Date(value));
}
function rupees(value?: number) {
  return value == null ? "Unconfirmed" : "₹" + money.format(value);
}
export function active(t: Tender, id = t.matchedLotId) {
  return t.lots.find(l => l.id === id) ?? t.lots[0];
}
function where(l: Lot) {
  if (l.workDistricts?.length) {
    const names = new Intl.ListFormat("en-IN", {type: "conjunction"}).format(l.workDistricts);
    const level = l.workDistricts.length > 1 ? "districts" : "district";
    return [names + " " + level, l.state].filter(Boolean).join(", ");
  }
  const location = [l.city, l.district && l.district !== l.city ? l.district + " district" : null, l.state];
  return location.filter(Boolean).join(", ") || "Worksite unconfirmed";
}

type ItemProps = { tender: Tender; saved: boolean; onSave: () => void };

function Save({ tender, saved, onSave, label }: ItemProps & { label?: boolean }) {
  const action = saved ? "Unsave " : "Save ";
  return <button type="button" className={'save' + (label ? ' with-label' : '')}
    aria-label={action + tender.reference} title={action + tender.reference}
    aria-pressed={saved} onClick={onSave}>
    <Bookmark key={String(saved)} size={19} fill={saved ? "currentColor" : "none"}/>
    {label && (saved ? "Saved" : "Save")}
  </button>;
}
function Location({ lot, paths }: { lot: Lot; paths: StatePaths }) {
  const { state, city, district, workDistricts } = lot;
  if (!state || !Object.hasOwn(paths, state)) return where(lot);
  function link(kind: "city" | "district", name: string) {
    const url = worksitePath(paths, { state: state!, [kind]: name });
    const label = name + " " + kind;
    return url ? <a key={label} href={url}>{label}</a> : <span key={label}>{label}</span>;
  }
  const districts = workDistricts ?? (district ? [district] : []);
  return <>
    {city && link("city", city)}
    {districts.map(d => link("district", d))}
    <a href={paths[state]}>{state}{!(city || districts.length) && " (state or UT only)"}</a>
  </>;
}

function LastCheck({ tender }: { tender: Tender }) {
  const check = checkedAt(tender.checked);
  return <>Last checked {check
    ? <time dateTime={tender.checked}>{check}</time>
    : "unknown"}</>;
}

function Status({ lot }: { lot: Lot }) {
  if (lot.status) return <span className="status withdrawn">
    {!/^(works|notice)$/i.test(lot.id) && "Lot " + lot.id + " · "}{lot.status === "cancelled" ? "Cancelled" : "Withdrawn"}</span>;
  return lot.changes.length ? <span className="status changed"><History size={13}/>Amended</span> : null;
}
function Facts({ lot, zone }: { lot: Lot; zone?: "IST" }) {
  const conflict = correction(lot) === null;
  return <dl className="facts">
    <div className="deadline"><dt>Submission deadline</dt>
      <dd>{lot.status ? 'No active deadline' : conflict ? 'Conflicting dates' : lot.deadline ? <time dateTime={lot.deadline}>{stamp(lot.deadline, zone ?? lot.timeZone)}</time> : 'Unconfirmed'}</dd>
    </div>
    <div><dt>Estimated value</dt><dd>{rupees(lot.estimate)}</dd></div>
    <div><dt>Bid deposit (EMD)</dt><dd>{lot.emdPercent != null && lot.emd == null ? lot.emdPercent + "% of tender value" : rupees(lot.emd)}</dd></div>
  </dl>;
}

export function ResultCard({ tender, saved, onSave, onOpen, statePaths }: ItemProps & {
  onOpen: () => void; statePaths: StatePaths;
}) {
  const lot = active(tender);
  const change = correction(lot);
  const source = sourceFor(tender, lot);
  const warning = checkWarning(tender);
  const zone = lot.timeZone ?? (tender.hasSourceTrace ? "IST" : undefined);
  const code = !/^(works|notice)$/i.test(lot.id);
  return <article className="result" data-tender-id={tender.id}>
    <div className="card-head">
      <span className="category">{tender.category}</span>
      <span className="reference">{tender.reference}</span>
      <Status lot={lot}/>
      {warning && <span className="status withdrawn">{warning}</span>}
    </div>
    <Save tender={tender} saved={saved} onSave={onSave}/>
    <h3><button className="open-card" aria-label={"View " + tender.reference + " · " + tender.title} onClick={onOpen}>
      <span>{tender.title}</span>
    </button></h3>
    <p className="buyer">{tender.buyer}{tender.division && " · " + tender.division}</p>
    {(code || tender.lots.length > 1) && <p className="work-name">
      <span>{code ? 'Lot ' + lot.id : 'Selected lot'}</span>{" "}{lot.title !== tender.title && lot.title}
    </p>}
    <div className="card-location">
      <MapPin size={15}/><Location lot={lot} paths={statePaths}/>
      {tender.lots.length > 1 && <span className="lot-label">{tender.lots.length} lots</span>}
    </div>
    <p className="card-dates">Issued {tender.issued ? date(tender.issued) : "unconfirmed"} · Bid submission start {lot.submissionStart && lot.submissionStartEvidence
      ? <time dateTime={lot.submissionStart}>{stamp(lot.submissionStart, lot.timeZone)}</time> : "unconfirmed"}</p>
    <div className="card-foot">
      <Facts lot={lot} zone={zone}/>
      <span className="details-cta" aria-hidden="true">View details <ArrowRight size={16}/></span>
    </div>
    <div className="card-links">
      <a className="text-link" href={source.url} target="_blank" rel="noopener noreferrer"
        aria-label={source.label + " · " + tender.reference + " (opens in a new tab)"}>
        {source.label}<ArrowUpRight size={14}/>
      </a>
      {change && <a className="text-link" href={change.url} target="_blank" rel="noopener noreferrer">
        Latest change · {change.label}<ArrowUpRight size={14}/>
      </a>}
      <span>{documents(lot)}</span>
      <span className="last-check"><LastCheck tender={tender}/></span>
    </div>
  </article>;
}

export function Modal({ title, onDismiss, children, small = false }: {
  title: string; onDismiss: () => void; children: ReactNode; small?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    const origin = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (origin instanceof HTMLElement && origin.isConnected) origin.focus({ preventScroll: true });
    };
  }, []);
  return <dialog ref={ref} className={small ? "about-dialog" : "detail-dialog"} aria-label={title}
    onCancel={event => { event.preventDefault(); onDismiss(); }}
    onClick={event => { if (event.target === ref.current) onDismiss(); }}>
    <div className="panel">
      <div className="panel-head">
        <span>{title}</span>
        <button className="icon" aria-label="Close" onClick={onDismiss}><X size={21}/></button>
      </div>
      {children}
    </div>
  </dialog>;
}

export function TenderDetail({ tender, lotId, onLot, onBuyer, saved, onSave }: ItemProps & {
  lotId: string; onLot: (id: string) => void; onBuyer: () => void;
}) {
  const lot = active(tender, lotId || tender.matchedLotId);
  const warning = checkWarning(tender);
  const detail = lotDetail(tender, lot.id)!;
  const route = detail.biddingRoute;
  const live = useContext(LiveContext);
  const zone = detail.timeZone ?? undefined;
  const [copy, setCopy] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!copy) return;
    const timer = window.setTimeout(() => setCopy(""), 2200);
    return () => clearTimeout(timer);
  }, [copy]);
  async function copyLink() {
    const link = new URL(lotPath(tender.id, lot.id), window.location.origin);
    try {
      await navigator.clipboard.writeText(link.toString());
      setCopy("Copied");
    } catch {
      setCopy("Use address bar");
    }
  }
  return <>
    <div className="detail-content" ref={scroller}>
      <div className="record-header">
        <div className="card-head">
          <span className="category">{tender.category}</span>
          <span className={styles.sourceReference}>Source reference · <span className="reference">{tender.reference}</span></span>
        </div>
        <h2>{tender.title}</h2>
        <p className="buyer"><strong>Department</strong> · {tender.buyer}{tender.division && " · " + tender.division}</p>
        <p className={styles.identity}>Canonical ID · {tender.id}</p>
        <button className="text-link buyer-link" onClick={onBuyer}>View all tenders from this department <ArrowRight size={15}/></button>
        <p className="issued">Notice issue date · {date(tender.issued)}</p>
        <div className="archive-check">{live ? <Clock3 size={15}/> : <><Archive size={15}/>Archived · </>}<LastCheck tender={tender}/>{warning && " · " + warning}</div>
      </div>
      {tender.lots.length > 1 &&
        <div className="lot-switch" role="group" aria-label="Select lot">
          {tender.lots.map(l => <button key={l.id} data-lot-id={l.id} aria-pressed={l.id === (lotId || lot.id)}
            onClick={() => {
              onLot(l.id);
              setCopy("");
              scroller.current?.scrollTo({ top: 0 });
            }}>
            {/^works$/i.test(l.id) ? 'Work' : 'Lot ' + l.id} · {l.district || l.city || l.title}
          </button>)}
        </div>
      }
      {lotId && lotId !== lot.id ? <div className="message" role="alert">This lot is unavailable. <button className="text-link" onClick={() => onLot(lot.id)}>Show the first listed lot</button></div> :
      <div className="lot-content" key={lot.id}>
        <div className="lot-data" aria-live="polite">
          <div className="lot-line"><MapPin size={16}/>{where(lot)}<Status lot={lot}/></div>
          <h3>{lot.title === tender.title ? "Submission and costs" : lot.title}</h3>
          <Facts lot={lot} zone={zone}/>
          <p className="submission-start">Bid submission start · {lot.submissionStart
            ? <time dateTime={lot.submissionStart}>{stamp(lot.submissionStart, lot.timeZone)}</time> : "Unconfirmed"}</p>
          {lot.status && <p className="status-note">This lot has no active deadline. Earlier dates are shown for reference only.</p>}
        </div>
        {lot.changes.length > 0 &&
          <section>
            <h3>Deadline history</h3>
            <ol className="timeline">{lot.changes.map((c, i) =>
              <li key={i}>
                <div className="change">
                  <time dateTime={c.from}><span className={styles.history}>From </span>{stamp(c.from, zone)}</time>
                  <ArrowRight size={15} aria-hidden="true"/>
                  <time dateTime={c.to}><span className={styles.history}>To </span>{stamp(c.to, zone)}</time>
                </div>
                <a href={c.evidence.url} target="_blank" rel="noopener noreferrer">
                  {c.evidence.label} <ArrowUpRight size={15}/>
                </a>
                {c.evidence.note && <p>{c.evidence.note}</p>}
              </li>)}
            </ol>
          </section>
        }
        {route && <section>
          <h3>Bidding route</h3>
          <p className={styles.access}>The issuer directed bidders to {route.destination} for forms and submission.
            {" "}{live ? "This link opens the portal listing. This site cannot confirm a submission link or current bidding status." : "This link opens the portal listing. The archive cannot confirm a submission link or current bidding status."}</p>
          <div className={styles.routes}>
            <a href={route.listingUrl} target="_blank" rel="noopener noreferrer">
              {route.destination} listing <ArrowUpRight size={15} aria-hidden="true"/>
            </a>
            <a href={route.instructionsUrl} target="_blank" rel="noopener noreferrer">
              NIT instructions · page 2 <ArrowUpRight size={15} aria-hidden="true"/>
            </a>
          </div>
        </section>}
        {tender.hasSourceTrace === true &&
          <NoticeSources key={tender.id} tender={tender} lotId={lot.id} date={date}/>}
        {lot.notes.length > 0 && <section><h3>What to check</h3>
          <ul className="notes">{lot.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
        </section>}
        <section>
          <h3>Official documents</h3>
          {detail.boq && <div className={styles.missing}>
            <strong>BOQ · Unverified</strong>
            <p className={styles.access}>{live ? detail.boq.reason.replace("The archive has", "This site has") : detail.boq.reason}</p>
          </div>}
          {detail.documents.map((e, i) => <a className="document" key={i} href={e.url} target="_blank" rel="noopener noreferrer">
            <FileText size={19} aria-hidden="true"/><span>{e.label}
              <small className={styles.file}>Source only{e.filename && " · " + e.filename}</small>
              {e.note && <small>{e.note}</small>}</span><ArrowUpRight size={17} aria-hidden="true"/>
          </a>)}
          {!!lot.portalFiles?.length && <>
            {lot.portalFiles.map((f, i) => <div className="document" key={"portal-" + i}>
              <FileText size={19} aria-hidden="true"/><span>{f.name}
                <small className={styles.file}>{portalFileLine(f)}</small></span>
            </div>)}
            <p>Download these files from the tender's page on the issuer's portal; this site does not hold copies.</p>
          </>}
          {!detail.documents.length && !lot.portalFiles?.length && <p>{live ? "No document was confirmed for this lot." : "No document was confirmed in this archive."}</p>}
          <p className="archive-note"><Clock3 size={16}/>{live ? "This listing may omit later changes or files. Check the issuer’s site before relying on these terms." : "The archive may omit later changes or files. Check the issuer’s site before relying on these terms."}</p>
        </section>
      </div>}
    </div>
    <div className="panel-foot">
      <Save tender={tender} saved={saved} onSave={onSave} label/>
      <button disabled={!!lotId && lotId !== lot.id} className="link-copy" aria-label="Copy link to this lot" title="Copy link to this lot" onClick={copyLink}>
        {copy === "Copied" ? <Check size={17}/> : <Link2 size={17}/>}<span aria-live="polite" className={copy ? "copy-status" : ""}>{copy || "Copy link"}</span>
      </button>
      <a href={tender.source} target="_blank" rel="noopener noreferrer" className="primary">Official source <ArrowUpRight size={17}/></a>
    </div>
  </>;
}
