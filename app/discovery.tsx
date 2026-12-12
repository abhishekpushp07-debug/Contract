"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { buyerNameLimit, type BuyerResults, type Results, type Tender } from "../lib/catalogue";
import {
  Archive, Bookmark, Building2, ChartNoAxesColumn, Check, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, Compass, Info, List,
  Globe, MapPin, MapPinned, PanelsTopLeft, Rows2, Search, SlidersHorizontal, X
} from "lucide-react";
import { active, date, Modal, ResultCard, TenderDetail } from "./records";
import Coverage from "./coverage";

const endpoint = "/api/v1/tenders";
const storageKey = "contract.saved.v1";
const empty = {
  q: "", state: "", district: "", category: "", buyer: "", amended: "", sort: "", view: "", layout: "", tender: "", lot: ""
};
type Address = typeof empty;

function address(): Address {
  const p = new URLSearchParams(window.location.search);
  return {
    q: (p.get("q") || "").slice(0, 160),
    state: p.get("state")?.trim() || "",
    district: p.get("district")?.trim() || "",
    category: p.get("category") || "",
    buyer: p.get("buyer")?.trim() || "",
    amended: p.get("amended") === "1" ? "1" : "",
    sort: ["value", "deadline"].includes(p.get("sort") || "") ? p.get("sort")! : "",
    view: p.get("view") === "saved" ? "saved" : "",
    layout: p.get("layout") === "compact" ? "compact" : "",
    tender: p.get("tender") || "",
    lot: p.get("lot") || ""
  };
}
function query(values: Record<string, string>) {
  return new URLSearchParams(Object.entries(values).filter(([, value]) => !!value)).toString();
}
function readSaved() {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return Array.isArray(value) ? [...new Set<string>(value.filter((v: unknown) => typeof v === "string"))].slice(0, 100) : [];
  } catch { return []; }
}

class InvalidSearch extends Error {}
async function get<T>(url: string, signal: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal });
  if (res.status === 400) throw new InvalidSearch((await res.json()).error);
  if (!res.ok) throw new Error(String(res.status));
  return res.json();
}

function FilterField({ label, icon: Icon, value, all, options, onChange }: {
  label: string; icon: typeof MapPin; value: string; all: string;
  options: { value: string; label?: string }[]; onChange: (value: string) => void;
}) {
  return <label className="field">
    {label}
    <span className="select">
      <Icon size={16}/>
      <select value={value} aria-label={label} disabled={!value && !options.length} onChange={e => onChange(e.target.value)}>
        <option value="">{all}</option>
        {value && !options.some(o => o.value === value) && <option>{value}</option>}
        {options.map(o => <option value={o.value} key={o.value}>{o.label ?? o.value}</option>)}
      </select>
      <ChevronDown size={15}/>
    </span>
  </label>;
}

function BuyerPicker({ value, onChange }: { value: string; onChange: (buyer: string) => void }) {
  const [term, setTerm] = useState("");
  const [pages, setPages] = useState([""]);
  const [result, setResult] = useState<{ key: string; data?: BuyerResults }>();
  const [retry, setRetry] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const cursor = pages[pages.length - 1];
  const key = query({ q: term.trim(), cursor });
  const data = result?.key === key ? result.data : undefined;
  const failed = result?.key === key && !data;

  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) input.current?.focus();
  }, []);
  useEffect(() => {
    list.current?.scrollTo(0, 0);
    const ctrl = new AbortController();
    const delay = window.setTimeout(() => {
      get<BuyerResults>("/api/v1/buyers" + (key ? "?" + key : ""), ctrl.signal)
        .then(data => { if (!ctrl.signal.aborted) setResult({ key, data }); })
        .catch(() => { if (!ctrl.signal.aborted) setResult({ key }); });
    }, !cursor && key ? 180 : 0);
    return () => { window.clearTimeout(delay); ctrl.abort(); };
  }, [key, cursor, retry]);

  function changeTerm(text: string) {
    setTerm(text);
    setPages([""]);
  }
  function turnPage(next: string[]) {
    setPages(next);
    list.current?.focus();
  }
  return <div className="buyer-picker">
    <div className="buyer-search">
      <Search size={18}/>
      <input ref={input} value={term} aria-label="Search buyer names" placeholder="Search buyer names"
        autoComplete="off" spellCheck={false} maxLength={buyerNameLimit}
        onChange={e => changeTerm(e.target.value)} onKeyDown={e => {
          if (e.nativeEvent.isComposing || (e.key !== "Enter" && e.key !== "ArrowDown")) return;
          // Suppress native activation before focus moves back to the trigger.
          e.preventDefault();
          if (e.key === "Enter" && data?.items.length === 1) onChange(data.items[0].name);
          else list.current?.querySelector("button")?.focus();
        }}/>
      {term && <button className="icon" aria-label="Clear buyer search" onClick={() => {
        changeTerm(""); input.current?.focus();
      }}><X size={16}/></button>}
    </div>
    <p>Names appear as listed in the archive. A name alone cannot verify legal identity.</p>
    <div className="buyer-heading">
      <span role="status">{data ? data.total + (data.total === 1 ? " name" : " names") : failed ? "Search paused" : "Searching…"}</span>
      {value && <button className="text-link" onClick={() => onChange("")}>Clear buyer</button>}
      <span>Archive tenders</span>
    </div>
    <div className="buyer-list" ref={list} tabIndex={-1}>
      {failed && <div role="alert">Could not load names. <button className="text-link" onClick={() => {
        setResult(undefined); setPages([""]); setRetry(retry + 1);
      }}>Try again</button></div>}
      {data?.total === 0 && <div>No matching buyer names. Try part of a name.</div>}
      {data?.items.map(({ name, count }) => <button key={name} aria-label={name} aria-pressed={value === name}
        aria-description={count + (count === 1 ? " archived tender" : " archived tenders")} onClick={() => onChange(name)}>
        {value === name && <Check size={16}/>}<span>{name}</span><b className="count">{count}</b>
      </button>)}
    </div>
    {(cursor || data?.next) && <div className="buyer-pages">
      <button className="icon" aria-label="Previous buyer page" disabled={!cursor} onClick={() => turnPage(pages.slice(0, -1))}><ChevronLeft size={18}/></button>
      <span>Page {pages.length}</span>
      <button className="icon" aria-label="Next buyer page" disabled={!data?.next} onClick={() => data?.next && turnPage([...pages, data.next])}><ChevronRight size={18}/></button>
    </div>}
  </div>;
}

export default function Discovery({ initial }: { initial: Results }) {
  const [params, setParams] = useState(empty);
  const [saved, setSaved] = useState<string[]>([]);
  const [data, setData] = useState({ key: "", results: initial });
  const [selected, setSelected] = useState<{ item: Tender; search?: string }>();
  const [detailError, setDetailError] = useState("");
  const [more, setMore] = useState(false);
  const [about, setAbout] = useState(false);
  const [pickingBuyer, setPickingBuyer] = useState(false);
  const [filters, setFilters] = useState(false);
  const [failed, setFailed] = useState<{ key: string; problem?: string } | null>(null);
  const [retry, setRetry] = useState(0);
  const [feedback, setFeedback] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const moreRequest = useRef<AbortController | null>(null);
  const { q, state, district, category, buyer, amended, sort, view, layout, tender, lot } = params;
  const inSaved = view === "saved";
  const compact = layout === "compact";
  const selections = [state, district, category, buyer, amended].filter(Boolean).length;
  const savedEmpty = inSaved && saved.length === 0;
  const criteria = { q: q.trim(), state, district, category, buyer, amended, sort };
  const key = query({ ...criteria, ids: inSaved ? saved.join(",") : "" });
  const loading = !savedEmpty && data.key !== key && failed?.key !== key;
  const results = data.results;
  // A deep link with no explicit lot needs the matching lot even beyond page one.
  // Never show the first lot from stale, unfiltered results while resolving it.
  const detailSearch = tender && (buyer || (district && !lot)) ? query({ ...criteria, ids:tender }) : "";
  const listed = tender && (!detailSearch || data.key === key) ? results.items.find(t => t.id === tender) : undefined;
  const record = listed ?? (selected?.item.id === tender && (!detailSearch || selected.search === detailSearch)
    ? selected.item : undefined);
  // The initial page contains all pairs, including districts beyond page one.
  // Derive options synchronously so changing state cannot leave stale choices.
  const districts = useMemo(() => {
    const choices = initial.districts.filter(pair => !state || pair.state === state);
    const counts = new Map<string, number>();
    for (const { district } of choices) counts.set(district, (counts.get(district) ?? 0) + 1);
    return choices.map(pair => {
      const label = state ? pair.district : pair.district + ", " + pair.state;
      return { ...pair, label, value: counts.get(pair.district) === 1 ? pair.district : label };
    });
  }, [initial.districts, state]);

  useEffect(() => {
    function syncAddress() {
      setParams(address());
      setFilters(false);
      setAbout(false);
      setPickingBuyer(false);
    }
    function syncSaved() { setSaved(readSaved()); }
    function shortcut(e: KeyboardEvent) {
      if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey &&
        !document.querySelector("dialog[open]") && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "")) {
        e.preventDefault();
        input.current?.focus();
      }
    }
    syncAddress();
    syncSaved();
    window.addEventListener("storage", syncSaved);
    window.addEventListener("popstate", syncAddress);
    window.addEventListener("keydown", shortcut);
    return () => {
      window.removeEventListener("storage", syncSaved);
      window.removeEventListener("popstate", syncAddress);
      window.removeEventListener("keydown", shortcut);
    };
  }, []);

  useEffect(() => {
    setFailed(null);
    setMore(false);
    if (savedEmpty || !key) {
      setData({ key, results: savedEmpty ? { ...initial, total: 0, items: [], next: null } : initial });
      return;
    }
    const ctrl = new AbortController();
    const delay = window.setTimeout(() => {
      get<Results>(endpoint + "?" + key, ctrl.signal)
        .then(results => { if (!ctrl.signal.aborted) setData({ key, results }); })
        .catch(error => {
          if (!ctrl.signal.aborted) setFailed({ key, problem: error instanceof InvalidSearch ? error.message : undefined });
        });
    }, 180);
    return () => { window.clearTimeout(delay); ctrl.abort(); };
  }, [key, savedEmpty, initial, retry]);

  useEffect(() => () => moreRequest.current?.abort(), [key, savedEmpty]);

  useEffect(() => {
    if (!tender || record || (detailSearch && loading)) return;
    setDetailError("");
    const ctrl = new AbortController();
    const request = detailSearch
      ? get<Results>(endpoint + "?" + detailSearch, ctrl.signal).then(r => r.items.find(t => t.id === tender))
      : get<Tender>(endpoint + "/" + encodeURIComponent(tender), ctrl.signal);
    request
      .then(item => {
        if (ctrl.signal.aborted) return;
        if (item) setSelected({ item, search: detailSearch });
        else setDetailError(tender);
      })
      .catch(() => { if (!ctrl.signal.aborted) setDetailError(tender); });
    return () => ctrl.abort();
  }, [tender, record, detailSearch, loading, retry]);

  useEffect(() => {
    if (!feedback) return;
    const timer = window.setTimeout(() => setFeedback(""), 2500);
    return () => window.clearTimeout(timer);
  }, [feedback]);

  function update(patch: Partial<Address>, push = false) {
    const next = { ...params, ...patch };
    if (next.state !== state && patch.district === undefined) next.district = "";
    const path = query(next);
    const url = window.location.pathname + (path ? "?" + path : "");
    if (push) window.history.pushState({ detail: !!next.tender }, "", url);
    else window.history.replaceState({ detail: !!next.tender && !!window.history.state?.detail }, "", url);
    setParams(next);
  }
  function switchView(savedView: boolean) {
    update({ ...empty, layout, view: savedView ? "saved" : "" }, true);
    setFilters(false);
    window.scrollTo(0, 0);
  }
  function closeDetail() {
    if (window.history.state?.detail) window.history.back();
    else update({ tender: "", lot: "" });
  }
  function toggleSave(item: Tender) {
    const adding = !saved.includes(item.id);
    if (adding && saved.length >= 100) {
      setFeedback("Remove a saved tender to make space for another. This browser holds 100.");
      return;
    }
    const next = adding ? [...saved, item.id] : saved.filter(id => id !== item.id);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
      setSaved(next);
      setFeedback(adding ? "Saved on this device" : "Removed from saved");
    } catch { setFeedback("Storage unavailable. Your saved list could not be changed."); }
  }
  async function loadMore() {
    if (!results.next || more || loading) return;
    const ctrl = new AbortController();
    moreRequest.current = ctrl;
    setMore(true);
    try {
      const cursor = query({ cursor: results.next });
      const next = await get<Results>(endpoint + "?" + (key ? key + "&" : "") + cursor, ctrl.signal);
      if (!ctrl.signal.aborted) setData({ key, results: { ...next, items: [...results.items, ...next.items] } });
    } catch {
      if (!ctrl.signal.aborted) setFeedback("Could not load more tenders. Please try again.");
    } finally { if (!ctrl.signal.aborted) setMore(false); }
  }
  function resetFilters() { update({ state: "", district: "", category: "", buyer: "", amended: "" }); }
  function clear() { update({ q: "", state: "", district: "", category: "", buyer: "", amended: "", sort: "" }); }
  function inform() { setAbout(true); }

  return <>
    <a href="#results" className="skip">Skip to results</a>
    <header className="topbar">
      <div className="wrap nav-row">
        <a href="/" className="brand" onClick={e => { e.preventDefault(); switchView(false); }}>
          <span aria-hidden="true"/>contract
        </a>
        <nav aria-label="Main">
          <button aria-current={!inSaved ? "page" : undefined} onClick={() => switchView(false)}><Compass size={18}/>Discover</button>
          <button aria-current={inSaved ? "page" : undefined} onClick={() => switchView(true)}><Bookmark size={17}/>Saved{saved.length > 0 && <span className="count">{saved.length}</span>}</button>
          <a href="/portals"><Globe size={17}/>Portals</a>
          <a href="/coverage"><ChartNoAxesColumn size={17}/>Coverage</a>
        </nav>
        <button className="about-link" aria-label="About data" onClick={inform}><Info size={17}/><span>About data</span></button>
      </div>
    </header>
    <main>
      <div className="hero">
        <div className="wrap">
          <h1>{inSaved ? "Saved tenders" : "Discover tenders"}</h1>
          <p><Archive size={16}/>{inSaved ? "Saved in this browser · Archived records only" : "Archived sample · " + date(initial.asOf) + " · No live listings"}</p>
          <form role="search" className="search-box" onSubmit={e => {
            e.preventDefault();
            update({ q: q.trim() });
            document.getElementById("results")?.focus({ preventScroll: true });
            if (window.matchMedia("(max-width: 700px)").matches) document.getElementById("results")?.scrollIntoView({ block: "start" });
          }}>
            <Search size={21}/>
            <input ref={input} value={q} aria-label="Search tenders" maxLength={160} enterKeyHint="search"
              autoComplete="off" spellCheck={false} onChange={e => update({ q: e.target.value })}
              placeholder="Work, place or tender ID"/>
            {q ? <button type="button" className="clear-input" aria-label="Clear search" onClick={() => {
              update({ q: "" }); input.current?.focus();
            }}><X size={16}/></button> : <kbd aria-hidden="true">/</kbd>}
            <button className="primary search-button" type="submit">Search</button>
          </form>
        </div>
      </div>
      <div className="wrap workspace" id="results" tabIndex={-1}>
        <aside className={"filters" + (filters ? " expanded" : "")}>
          <div className="filter-head">
            <h2><SlidersHorizontal size={18}/>Filters</h2>
            <button className="filter-toggle" onClick={() => setFilters(!filters)} aria-expanded={filters} aria-controls="filter-form">
              <SlidersHorizontal size={16}/>Filters{selections > 0 && <span className="count">{selections}</span>}<ChevronDown size={15}/>
            </button>
            {selections > 0 && <button className="text-link reset" onClick={resetFilters}>Reset</button>}
          </div>
          <div id="filter-form">
            <FilterField label="State or union territory" icon={MapPin} value={state} all="All states and UTs"
              options={initial.states.map(value => ({ value }))} onChange={state => update({ state })}/>
            <FilterField label="Worksite district" icon={MapPinned} value={district}
              all={districts.length ? "All districts" : "No districts recorded"} options={districts}
              onChange={value => {
                const choice = districts.find(o => o.value === value);
                if (choice && choice.value !== choice.district) update({ state: choice.state, district: choice.district });
                else update({ district: value });
              }}/>
            <FilterField label="Category" icon={PanelsTopLeft} value={category} all="All categories"
              options={initial.categories.map(value => ({ value }))} onChange={category => update({ category })}/>
            <div className="field">
              <span id="buyer-label">Buyer</span>
              <button className="select buyer-trigger" aria-haspopup="dialog" aria-labelledby="buyer-label"
                aria-describedby="buyer-value" title={buyer || "All buyers"} onClick={() => setPickingBuyer(true)}>
                <Building2 size={16}/><span id="buyer-value">{buyer || "All buyers"}</span><ChevronDown size={15}/>
              </button>
            </div>
            <label className="amended">
              Amended only
              <input type="checkbox" checked={!!amended} onChange={e => update({ amended: e.target.checked ? "1" : "" })}/>
              <span className="track" aria-hidden="true"/>
            </label>
            {filters && <div className="filter-actions">
              {selections > 0 && <button className="text-link" onClick={resetFilters}>Reset</button>}
              <button className="primary" onClick={() => {
                setFilters(false);
                document.getElementById("results")?.focus({ preventScroll: true });
                document.getElementById("results")?.scrollIntoView({ block: "start" });
              }}>Show results</button>
            </div>}
          </div>
        </aside>
        <section className="results" aria-label="Tender results">
          <div className="toolbar">
            <h2 aria-live="polite" aria-atomic="true">{loading ? "Searching…" : failed?.key === key ? "Search paused" : (savedEmpty ? 0 : results.total) + (results.total === 1 && !savedEmpty ? " tender" : " tenders")}</h2>
            <div className="sort">
              <span>Sort by</span>
              <label>
                <strong>{sort === "value" ? "Highest value" : sort === "deadline" ? "Earliest deadline" : "Relevance"}</strong>
                <ChevronDown size={15}/>
                <select aria-label="Sort by" value={sort} onChange={e => update({ sort: e.target.value })}>
                  <option value="">Relevance</option>
                  <option value="deadline">Earliest deadline</option>
                  <option value="value">Highest value</option>
                </select>
              </label>
            </div>
            <div className="layout" role="group" aria-label="Results layout">
              <button aria-label="Detailed view" title="Detailed view" aria-pressed={!compact} onClick={() => update({ layout: "" })}><Rows2 size={17}/></button>
              <button aria-label="Compact view" title="Compact view" aria-pressed={compact} onClick={() => update({ layout:"compact" })}><List size={19}/></button>
            </div>
          </div>
          {selections > 0 && <div className="chips">
            {(["state","district","category","buyer","amended"] as const).map(field => {
              if (!params[field]) return null;
              const label = field === "amended" ? "Amended only" : params[field] + (field === "district" ? " district" : "");
              return <button key={field} aria-label={"Remove " + label + (field === "state" && district ? " and district" : "")}
                onClick={() => update({ [field]: "" })}>{field === "buyer" && <Building2 size={14}/>}{label}<X size={13}/></button>;
            })}
          </div>}
          {savedEmpty ?
            <div className="message"><Bookmark/><h3>No saved tenders yet</h3><p>Use the bookmark on a tender to save it in this browser.</p>
              <button className="primary" onClick={() => switchView(false)}>Discover tenders</button></div>
            : failed?.key === key && failed.problem ?
            <div className="message" role="alert"><CircleAlert/><h3>Check your filters</h3><p>{failed.problem}</p>
              <button className="primary" onClick={clear}>Clear search and filters</button></div>
            : failed?.key === key ?
            <div className="message"><CircleAlert/><h3>Search is unavailable</h3><button className="primary" onClick={() => setRetry(retry + 1)}>Try again</button></div>
            : !results.total && !loading ?
            <div className="message"><Search/><h3>No matches in this {inSaved ? 'saved list' : 'archive'}</h3>
              <p>{buyer ? "Buyer names match exactly. Choose another name or remove a filter." :
                district ? "Only recorded worksite districts match this filter. Try another district or remove the filter." :
                "Try a reference, district or work description in English or Hindi."}</p>
              <button className="primary" onClick={clear}>Clear search and filters</button><button className="text-link" onClick={inform}>Check coverage</button></div>
            : <>
              <div aria-busy={loading} inert={loading} className={"cards" + (compact ? " compact" : "")}>
                {results.items.map(item => <ResultCard key={item.id} tender={item} saved={saved.includes(item.id)} onSave={() => toggleSave(item)}
                  onOpen={() => {
                    setSelected({ item });
                    update({ tender:item.id, lot:active(item).id }, true);
                  }}/>)}
              </div>
              {results.next && <button className="load-more" disabled={loading || more} onClick={loadMore}>{more ? "Loading…" : "Load more tenders"}<ChevronDown size={17}/></button>}
            </>}
        </section>
      </div>
    </main>
    <footer className="wrap">
      <span>contract</span>
      <span>Archived public notices · Issuer local times</span>
      <button className="text-link" onClick={inform}>About data</button>
    </footer>
    {pickingBuyer && <Modal title="Choose buyer" onDismiss={() => setPickingBuyer(false)} small>
      <BuyerPicker value={buyer} onChange={buyer => { update({ buyer }); setPickingBuyer(false); }}/>
    </Modal>}
    {about && <Modal title="About this archive" onDismiss={() => setAbout(false)} small>
      <div className="about-content">
        <h2>Indian public tenders</h2>
        <p>Our goal is to cover all publicly advertised government tenders across India, from Union ministries and public enterprises to state, district and local buyers.</p>
        <p>This archive contains {initial.total} records as of {date(initial.asOf)} UTC. Live coverage and the national share of tenders captured are unknown.</p>
        <p><a href="/coverage" className="text-link">View source coverage</a> to check the last attempt, successful checks and gaps for each buyer.</p>
        <Coverage records={initial.total} asOf={initial.asOf}/>
        <p>District filters use recorded worksites for the selected lot. Buyer addresses and meeting venues alone do not establish a worksite. A notice may list several districts or leave the location unspecified.</p>
        <p>The buyer filter groups tenders by the exact name in this archive. An issuing office may appear under its own name. Matching names alone do not establish a shared legal identity. Counts in the picker cover the whole archive, including when you filter Saved.</p>
        <p>Dates, deposits and estimates apply to the displayed lot. Categories may be inferred from the title. “Amended only” finds deadline changes. Deadline times follow the issuer’s local clock. Source checks use UTC.</p>
        <p>Official links may have changed, and attachments or later orders may be missing. Always confirm current terms with the issuer.</p>
        <p>Saved tenders stay in this browser. Clearing site data removes the list.</p>
      </div>
    </Modal>}
    {tender && <Modal title="Tender details" onDismiss={closeDetail}>
      {record ? <TenderDetail tender={record} lotId={lot} onLot={id => update({ lot:id })}
          onBuyer={() => {
            update({ ...empty, layout, buyer: record.buyer }, true);
            setFilters(false);
            requestAnimationFrame(() => {
              document.getElementById("results")?.focus({ preventScroll: true });
              window.scrollTo(0, 0);
            });
          }}
          saved={saved.includes(record.id)} onSave={() => toggleSave(record)}/>
        : detailError === tender ? <div className="message" role="alert"><h3>This tender is unavailable</h3>
          <button className="primary" onClick={() => setRetry(retry+1)}>Try again</button></div> : <div role="status" className="message">Loading tender…</div>}
      {feedback && <div role="status" className="toast">{feedback}</div>}
    </Modal>}
    {!tender && feedback && <div role="status" className="toast">{feedback.startsWith("Saved") || feedback.startsWith("Removed") ? <Check size={17}/> : <CircleAlert size={17}/>}{feedback}</div>}
  </>;
}
