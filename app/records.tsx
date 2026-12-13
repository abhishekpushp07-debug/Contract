import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  Archive, ArrowRight, ArrowUpRight, Bookmark, Check, Clock3, FileText, History, Link2, MapPin, X
} from "lucide-react";
import type { Lot, Tender } from "../lib/catalogue";
import NoticeSources from "./notice-sources";

const dates = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
});
const money = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
export function date(value?: string) {
  if (!value) return "Unconfirmed";
  // Lot timestamps are local to the issuer. Do not shift their displayed day.
  return dates.format(new Date(value));
}
function stamp(value: string) {
  const [day, clock] = value.split("T");
  return date(day) + (clock ? " · " + clock.slice(0, 5) + " local" : "");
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
function Status({ lot }: { lot: Lot }) {
  if (lot.status) return <span className="status withdrawn">{lot.status === "cancelled" ? "Cancelled" : "Withdrawn"}</span>;
  return lot.changes.length ? <span className="status changed"><History size={13}/>Amended</span> : null;
}
function Facts({ lot }: { lot: Lot }) {
  return <dl className="facts">
    <div className="deadline"><dt>Submission deadline</dt>
      <dd>{lot.status ? 'No active deadline' : lot.deadline ? <time dateTime={lot.deadline}>{stamp(lot.deadline)}</time> : 'Unconfirmed'}</dd>
    </div>
    <div><dt>Estimated value</dt><dd>{rupees(lot.estimate)}</dd></div>
    <div><dt>Bid deposit (EMD)</dt><dd>{rupees(lot.emd)}</dd></div>
  </dl>;
}

export function ResultCard({ tender, saved, onSave, onOpen }: ItemProps & { onOpen: () => void }) {
  const lot = active(tender);
  return <article className="result" data-tender-id={tender.id}>
    <div className="card-head">
      <span className="category">{tender.category}</span>
      <span className="reference">{tender.reference}</span>
      <Status lot={lot}/>
    </div>
    <Save tender={tender} saved={saved} onSave={onSave}/>
    <h3><button className="open-card" aria-label={'View ' + tender.reference} aria-description={tender.title} onClick={onOpen}>
      {tender.title}
    </button></h3>
    <p className="buyer">{tender.buyer}</p>
    {tender.lots.length > 1 && <p className="work-name"><span>{/^works$/i.test(lot.id) ? 'Selected lot' : 'Lot ' + lot.id}</span>{lot.title}</p>}
    <div className="card-location">
      <MapPin size={15}/>{where(lot)}
      {tender.issued && <span className="issued">· Issued {date(tender.issued)}</span>}
      {tender.lots.length > 1 && <span className="lot-label">{tender.lots.length} lots</span>}
    </div>
    <div className="card-foot">
      <Facts lot={lot}/>
      <span className="details-cta" aria-hidden="true">View details <ArrowRight size={16}/></span>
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
  const [copy, setCopy] = useState("");
  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!copy) return;
    const timer = window.setTimeout(() => setCopy(""), 2200);
    return () => clearTimeout(timer);
  }, [copy]);
  async function copyLink() {
    const link = new URL(window.location.origin);
    link.searchParams.set("tender", tender.id);
    link.searchParams.set("lot", lot.id);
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
        <div className="card-head"><span className="category">{tender.category}</span><span className="reference">{tender.reference}</span></div>
        <h2>{tender.title}</h2>
        <p className="buyer"><strong>Department</strong> · {tender.buyer}</p>
        <button className="text-link buyer-link" onClick={onBuyer}>View all tenders from this department <ArrowRight size={15}/></button>
        <p className="issued">Notice issue date · {date(tender.issued)}</p>
        <div className="archive-check"><Archive size={15}/>Archived{tender.checked && " · Last checked " + date(tender.checked) + " UTC"}</div>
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
          {lot.title !== tender.title && <h3>{lot.title}</h3>}
          <Facts lot={lot}/>
          <p className="submission-start">Bid submission start · {lot.submissionStart
            ? <time dateTime={lot.submissionStart}>{stamp(lot.submissionStart)}</time> : "Unconfirmed"}</p>
          {lot.status && <p className="status-note">This lot has no active deadline. Earlier dates are shown for reference only.</p>}
        </div>
        {lot.changes.length > 0 &&
          <section>
            <h3>Deadline history</h3>
            <ol className="timeline">{lot.changes.map((c, i) =>
              <li key={i}>
                <div className="change"><time dateTime={c.from}>{stamp(c.from)}</time><ArrowRight size={15}/><time dateTime={c.to}>{stamp(c.to)}</time></div>
                <a href={c.evidence.url} target="_blank" rel="noopener noreferrer">
                  {c.evidence.label} <ArrowUpRight size={15}/>
                </a>
                {c.evidence.note && <p>{c.evidence.note}</p>}
              </li>)}
            </ol>
          </section>
        }
        {tender.hasSourceTrace === true &&
          <NoticeSources key={tender.id} tender={tender} lotId={lot.id} date={date}/>}
        {lot.notes.length > 0 && <section><h3>What to check</h3>
          <ul className="notes">{lot.notes.map((note, i) => <li key={i}>{note}</li>)}</ul>
        </section>}
        <section>
          <h3>Official documents</h3>
          {[...lot.evidence, ...(lot.submissionStartEvidence ? [lot.submissionStartEvidence] : [])].map((e, i) => <a className="document" key={i} href={e.url} target="_blank" rel="noopener noreferrer">
            <FileText size={19}/><span>{e.label}{e.note && <small>{e.note}</small>}</span><ArrowUpRight size={17}/>
          </a>)}
          {!lot.evidence.length && !lot.submissionStartEvidence && <p>No document was confirmed in this archive.</p>}
          <p className="archive-note"><Clock3 size={16}/>The archive may omit later changes or files. Check the issuer’s site before relying on these terms.</p>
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
