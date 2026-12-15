import { useContext, useEffect, useRef, useState } from "react";
import { Bell, ChevronDown, Pause, Play, Trash2 } from "lucide-react";

import type { Tender } from "../lib/catalogue";
import { issuerTime, lotPath } from "../lib/cards";
import { filterKeys } from "../lib/filters";
import { changeId, checkArchive, maxWatches, StaleEdition, readWatches, watchKey, watchQuery, type Watch } from "../lib/watches";
import { date } from "./records";
import { LiveContext } from "./live-context";
import { filterLabel } from "./advanced-filters";
import styles from "./watch-panel.module.css";

const descriptions: Record<string, string> = {
  q: "Search", ids: "Tender", category: "Category", state: "State", district: "Worksite district",
  city: "City", buyer: "Department", scope: "Authority", sort: "Sort",
};

function describe(query: string, live: boolean) {
  return Array.from(new URLSearchParams(query), ([key, value]) => {
    const field = filterKeys.find(k => k === key);
    if (field) return filterLabel(field, value, live);
    if (key === "amended") return "Amended only";
    return descriptions[key] + " · " + value;
  }).join("  /  ") || "All tenders";
}

function Changes({ items, label }: { items: Watch["alerts"]; label: string }) {
  if (!items.length) return null;
  return <details>
    <summary>{label} · {items.length}</summary>
    <ol>{items.map(c => <li key={changeId(c)}>
      <a className="text-link" href={lotPath(c.tender, c.lot)}>{c.reference} · Lot {c.lot}</a>
      <p>{c.kind === "deadline" ? "Closing changed from " + issuerTime(c.from) + " to " + issuerTime(c.to)
        : c.kind === "notice" ? "Issued " + date(c.issued)
        : c.kind === "cancelled" ? "Cancelled" : "Withdrawn"}</p>
    </li>)}</ol>
  </details>;
}

export function WatchButton({ onOpen }: { onOpen: () => void }) {
  return <button className={styles.trigger} aria-label="Watches" title="Watches" aria-haspopup="dialog" onClick={onOpen}>
    <Bell size={16}/><span>Watches</span>
  </button>;
}

export function WatchPanel({ criteria, items, inSaved }: {
  criteria?: Record<string, string>; items: Tender[]; inSaved: boolean;
}) {
  const live = useContext(LiveContext);
  const [selected, setSelected] = useState("");
  const [watches, setWatches] = useState<Watch[]>([]);
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const version = useRef<string | null>(null);

  useEffect(() => {
    function sync(event?: StorageEvent) {
      if (event && event.key !== null && event.key !== watchKey) return;
      pending.current?.abort();
      setBusy(false);
      try {
        version.current = localStorage.getItem(watchKey);
        setWatches(readWatches(version.current));
        setReady(true);
        setMessage(event ? "Watches updated in another tab." : "");
      } catch {
        setWatches([]);
        setReady(false);
        setMessage("Cannot read watches. Check browser storage. Existing data has been left alone.");
      }
    }
    sync();
    window.addEventListener("storage", sync);
    return () => { pending.current?.abort(); window.removeEventListener("storage", sync); };
  }, []);

  function save(next: Watch[], status: string) {
    try {
      if (localStorage.getItem(watchKey) !== version.current) {
        setMessage("Watches changed. Reopen this panel and try again.");
        return;
      }
      const raw = JSON.stringify(next);
      const checked = readWatches(raw);
      localStorage.setItem(watchKey, raw);
      version.current = raw;
      setWatches(checked);
      setMessage(status);
    } catch {
      setMessage("Could not save changes. Check your browser storage or delete an old watch.");
    }
  }
  async function check(query: string, previous?: Watch) {
    const ctrl = new AbortController();
    pending.current = ctrl;
    setBusy(true);
    setMessage(live ? "Checking listings…" : "Checking the archive…");
    try {
      const watch = await checkArchive(query, ctrl.signal, previous);
      if (ctrl.signal.aborted) return;
      const next = previous ? watches.map(w => w === previous ? watch : w) : [watch, ...watches];
      const count = watch.alerts.length - (previous?.alerts.length ?? 0);
      save(next, !previous ? "Watch saved. Past changes appear under " + (live ? "History." : "Archive history.") :
        previous.paused ? (live ? "Resumed from this edition." : "Resumed from this archive edition.") :
        count ? count + (count === 1 ? " new alert." : " new alerts.") : "No new alerts in this edition.");
    } catch (error) {
      if (!ctrl.signal.aborted) setMessage(error instanceof StaleEdition ? "Live listings are unavailable. Try again later." : (live ? "Could not check all listings." : "Could not check the full archive.") + " Try again or narrow your search to 100 tenders.");
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }
  let query: string | undefined;
  if (criteria) {
    try {
      if (selected) query = watchQuery({ ids: selected });
      else if (!inSaved) query = watchQuery(criteria);
    } catch { /* Keep existing watches accessible while a search is invalid. */ }
  }
  const duplicate = watches.some(w => w.query === query);
  const full = watches.length === maxWatches;
  return <div className={styles.body}>
    <p>{live ? "Check listings here for new notices, closing changes and cancellations. Watches stay in this browser. No background checks or messages." : "Check the archive here for new notices, closing changes and cancellations. Watches stay in this browser. No background checks or messages."}</p>
    <div className={styles.create}>
      <label>What to watch
        <span className={styles.select}>
          <select value={selected} onChange={e => setSelected(e.target.value)} disabled={busy}>
            <option value="">{inSaved ? "Choose a tender" : "Current search"}</option>
            {items.map(t => <option value={t.id} key={t.id}>{t.reference}</option>)}
          </select>
          <ChevronDown size={16}/>
        </span>
      </label>
      {query !== undefined ? <>
        <p>{describe(query, live)}</p>
        <button className="primary" disabled={!ready || busy || duplicate || full} onClick={() => check(query)}>
          <Bell size={16}/>{duplicate ? "Already watching" : selected ? "Watch this tender" : "Watch this search"}
        </button>
      </> : <p>{inSaved ? "Choose a listed tender or watch a search in Discover." : "Wait for a valid search to finish."}</p>}
      {full && <p>This browser holds {maxWatches} watches. Delete one to make space.</p>}
    </div>
    <div role="status">{message}</div>
    {watches.map(w => {
      const params = new URLSearchParams(w.query);
      const id = params.get("ids");
      const name = id ? "Tender " + id : params.get("q") ? "Search for “" + params.get("q") + "”" :
        params.get("city") || params.get("district") || params.get("state") || params.get("category") ||
        params.get("buyer") || (w.query ? "Filtered tenders" : "All tenders");
      return <section key={w.query} className={styles.item}>
        <h3><a href={id ? "/?" + new URLSearchParams({ tender: id }) : "/?" + w.query}>{name}</a></h3>
        {!id && w.query && <details>
          <summary>Search criteria</summary>
          <p>{describe(w.query, live)}</p>
        </details>}
        <p>{w.paused ? "Paused · " : ""}{w.count} {w.count === 1 ? "match" : "matches"}{live ? " · Edition of " : " · Archive of "}{date(w.checked)}</p>
        {w.unresolved && <p>Some closing changes lack a verified issuer order. Check the lot history before relying on these alerts.</p>}
        <Changes items={w.alerts} label="Alerts"/>
        <Changes items={w.history} label={live ? "History" : "Archive history"}/>
        <div className={styles.actions}>
          {!w.paused && <button className="text-link" disabled={busy} onClick={() => check(w.query, w)}>{live ? "Check now" : "Check archive"}</button>}
          <button disabled={busy} onClick={() => w.paused ? check(w.query, w) :
            save(watches.map(current => current === w ? { ...w, paused: true } : current), "Paused. Resume starts from the next check.")}>
            {w.paused ? <><Play size={14}/> Resume</> : <><Pause size={14}/> Pause</>}
          </button>
          <button disabled={busy} onClick={() => save(watches.filter(current => current !== w), "Watch deleted.")}>
            <Trash2 size={14}/> Delete
          </button>
        </div>
      </section>;
    })}
    <p className={styles.note}>Checking sends the search or tender ID to this site. Searches track the displayed lot per match. Tender watches track all lots. Missing records do not prove cancellation. Clearing site data removes watches.</p>
  </div>;
}
