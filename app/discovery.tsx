"use client";

import { useContext, useEffect, useMemo, useRef, useState } from "react";
import { buyerNameLimit, type BuyerResults, type Results, type Tender } from "../lib/catalogue";
import {
  Archive, ArrowUpRight, Clock3, Radio, Bookmark, Building2, ChartNoAxesColumn, Check, ChevronDown, ChevronLeft, ChevronRight, CircleAlert, Compass, Download, Info, List,
  Globe, IndianRupee, MapPin, MapPinned, PanelsTopLeft, Rows2, Search, SlidersHorizontal, X
} from "lucide-react";
import type { StatePaths, Landing } from "../lib/cards";
import { aboutText, lapseDelay, pageStatus, visible, type LiveStatus } from "../lib/banner";
import { LiveContext } from "./live-context";
import { getDiscovery as get, InvalidSearch } from "../lib/discovery-read";
import { active, date, Modal, ResultCard, TenderDetail } from "./records";
import { WatchButton, WatchPanel } from "./watch-panel";
import Coverage from "./coverage";
import AdvancedFilters, { filterLabel } from "./advanced-filters";
import { filterKeys, readFilters } from "../lib/filters";
import { customLabel, presetBounds, presetFor, valuePresets } from "../lib/amounts";
import { exportHref as exportLink, feedHref as feedLink, ndjsonHref as ndjsonLink } from "../lib/export-link";
import { buyerQuery } from "../lib/buyer-query";

const endpoint = "/api/v1/tenders";
const storageKey = "contract.saved.v1";
const sortChoices = [
  { value: "newest", label: "Newest first" }, { value: "oldest", label: "Oldest first" },
  { value: "deadline", label: "Closing soonest" }, { value: "time-left", label: "Most time left" },
  { value: "value", label: "Highest value" }, { value: "value-low", label: "Lowest value" },
];
const baseKeys = ["scope", "state", "district", "city", "category", "buyer", "amended"] as const;
const emptyFilters = {
  scope: "", state: "", district: "", city: "", category: "", buyer: "", amended: "", ...readFilters(() => ""),
};
const empty = {
  ...emptyFilters, q: "", sort: "", cursor: "", view: "", layout: "", tender: "", lot: ""
};
type Address = typeof empty;

function address(landing?: Landing): Address {
  const place = window.location.pathname.startsWith("/worksites/") ? landing?.place : undefined;
  const p = new URLSearchParams(window.location.search);
  return {
    ...readFilters(key => p.get(key)?.trim()),
    scope: p.get("scope")?.trim() || "",
    q: (p.get("q") || "").slice(0, 160),
    state: place?.state || p.get("state")?.trim() || "",
    district: place?.district || p.get("district")?.trim() || "",
    city: place?.city || p.get("city")?.trim() || "",
    cursor: p.get("cursor") || "",
    category: p.get("category") || "",
    buyer: p.get("buyer")?.trim() || "",
    amended: p.get("amended") === "1" ? "1" : "",
    sort: sortChoices.some(o => o.value === p.get("sort")) ? p.get("sort")! : "",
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

function DepartmentPicker({ value, scope, state, onChange }: {
  value: string; scope: string; state: string; onChange: (buyer: string, scope: string) => void;
}) {
  const live = useContext(LiveContext);
  const [national, setNational] = useState(scope === "national");
  const [term, setTerm] = useState("");
  const [pages, setPages] = useState([""]);
  const [result, setResult] = useState<{ key: string; data?: BuyerResults }>();
  const [retry, setRetry] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const cursor = pages[pages.length - 1];
  const selectedScope = national ? "national" : "";
  const key = buyerQuery({ q: term.trim(), cursor, scope: selectedScope, state });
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
      <input ref={input} value={term} aria-label="Search department names" placeholder="Search department names"
        autoComplete="off" spellCheck={false} maxLength={buyerNameLimit}
        onChange={e => changeTerm(e.target.value)} onKeyDown={e => {
          if (e.nativeEvent.isComposing || (e.key !== "Enter" && e.key !== "ArrowDown")) return;
          // Suppress native activation before focus moves back to the trigger.
          e.preventDefault();
          if (e.key === "Enter" && data?.items.length === 1) onChange(data.items[0].name, selectedScope);
          else list.current?.querySelector("button")?.focus();
        }}/>
      {term && <button className="icon" aria-label="Clear department search" onClick={() => {
        changeTerm(""); input.current?.focus();
      }}><X size={16}/></button>}
    </div>
    <p>{national
      ? "Selected Union authorities and institutions. Zero means no " + (live ? "listed" : "archived") + " tenders. Choose a zero-count department for its official portal."
      : (live ? "Names appear as listed in the notices." : "Names appear as listed in the archive.") + " A name alone cannot verify legal identity."}
      {" "}<button className="text-link" onClick={() => {
        setNational(!national);
        setPages([""]);
        input.current?.focus();
      }}>{national ? (live ? "Browse names" : "Browse archive names") : "Browse National departments"}</button>
    </p>
    <div className="buyer-heading">
      <span role="status">{data ? data.total + (data.total === 1 ? " name" : " names") : failed ? "Search paused" : "Searching…"}</span>
      {value && <button className="text-link" onClick={() => onChange("", scope)}>Clear department</button>}
      <span>{live ? "Tenders" : "Archive tenders"}</span>
    </div>
    <div className="buyer-list" ref={list} tabIndex={-1}>
      {failed && <div role="alert">Could not load names. <button className="text-link" onClick={() => {
        setResult(undefined); setPages([""]); setRetry(retry + 1);
      }}>Try again</button></div>}
      {data?.total === 0 && <div>No matching department names. Try part of a name.</div>}
      {data?.items.map(({ name, count }) => <button key={name} aria-label={name} aria-pressed={value === name}
        aria-description={count + (count === 1 ? (live ? " tender" : " archived tender") : (live ? " tenders" : " archived tenders"))} onClick={() => onChange(name, selectedScope)}>
        {value === name && <Check size={16}/>}<span>{name}</span><b className="count">{count}</b>
      </button>)}
    </div>
    {(cursor || data?.next) && <div className="buyer-pages">
      <button className="icon" aria-label="Previous department page" disabled={!cursor} onClick={() => turnPage(pages.slice(0, -1))}><ChevronLeft size={18}/></button>
      <span>Page {pages.length}</span>
      <button className="icon" aria-label="Next department page" disabled={!data?.next} onClick={() => data?.next && turnPage([...pages, data.next])}><ChevronRight size={18}/></button>
    </div>}
  </div>;
}

// The line under the page title. Archive wording is unchanged; a live edition says so with its own time.
export function Status({ live, inSaved, asOf }: { live?: LiveStatus; inSaved: boolean; asOf: string }) {
  return <p>{live ? (live.stale ? <Clock3 size={16}/> : <Radio size={16}/>) : <Archive size={16}/>}{inSaved
    ? "Saved in this browser · " + (live ? "Current listings only" : "Archived records only")
    : live ? live.text : "Archived sample · " + date(asOf) + " UTC · No live listings"}</p>;
}

export function AboutSummary({ live, total, asOf }: { live?: LiveStatus; total: number; asOf: string }) {
  return live
    ? <p>{aboutText(live, total)}{!live.stale && " The national share of tenders captured is unknown."}</p>
    : <p>This archive contains {total} records as of {date(asOf)} UTC. Live coverage and the national share of tenders captured are unknown.</p>;
}

export default function Discovery({ initial, statePaths, landing, live: served }: {
  initial: Results; statePaths: StatePaths; landing?: Landing; live?: LiveStatus;
}) {
  const [params, setParams] = useState<Address>({ ...empty, ...landing?.place });
  const landingKey = landing ? query(landing.place) : "";
  const [saved, setSaved] = useState<string[]>([]);
  const [lapsed, setLapsed] = useState(false);
  const [data, setData] = useState({ key: landingKey, results: landing?.results ?? initial });
  const [selected, setSelected] = useState<{ item: Tender; search?: string }>();
  const [detailError, setDetailError] = useState("");
  const [more, setMore] = useState(false);
  const [about, setAbout] = useState(false);
  const [pickingBuyer, setPickingBuyer] = useState(false);
  const [watching, setWatching] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const [filters, setFilters] = useState(false);
  const [failed, setFailed] = useState<{ key: string; problem?: string } | null>(null);
  const [retry, setRetry] = useState(0);
  const [feedback, setFeedback] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const moreRequest = useRef<AbortController | null>(null);
  const { q, scope, state, district, city, category, buyer, amended, sort, view, layout, tender, lot, cursor } = params;
  const ranges = readFilters(key => params[key]);
  const inSaved = view === "saved";
  const compact = layout === "compact";
  const extraCount = filterKeys.filter(key => params[key]).length;
  const selections = baseKeys.filter(key => params[key]).length + extraCount;
  const savedEmpty = inSaved && saved.length === 0;
  const criteria = { q: q.trim(), scope, state, district, city, category, buyer, amended, sort, ...ranges };
  const searchValues = { ...criteria, ids: inSaved ? saved.join(",") : "" };
  const key = query({ ...searchValues, cursor });
  const loading = !savedEmpty && data.key !== key && failed?.key !== key;
  // Staleness arrives with each search body, and from the clock when stale_after passes in an open page.
  const { live, unavailable } = pageStatus(served, lapsed, data.results.stale);
  // Once stale, no cached page (first page, landing page or earlier search) shows listings or a count.
  const results = visible(data.results, unavailable);
  // A live list with no search text is already newest first, so Relevance would mean nothing there.
  const newestDefault = !!live && !q.trim();
  const sortLabel = sortChoices.find(o => o.value === sort)?.label ?? (newestDefault ? "Newest first" : q.trim() ? "Best match" : "Default order");
  const valueChoice = presetFor(params.estimateMin, params.estimateMax);
  const exportHref = !loading && failed?.key !== key && !unavailable ? exportLink(params, results.total, inSaved) : undefined;
  const ndjsonHref = !loading && failed?.key !== key && !unavailable ? ndjsonLink(params, results.total, inSaved) : undefined;
  const feedHref = !loading && failed?.key !== key && !unavailable ? feedLink(params, results.total, inSaved) : undefined;
  useEffect(() => { if (data.results.stale) setLapsed(true); }, [data.results.stale]);
  useEffect(() => {
    const check = () => { if (lapseDelay(served) === 0) setLapsed(true); };
    check();
    const wait = lapseDelay(served);
    const timer = wait ? window.setTimeout(check, wait) : undefined;
    document.addEventListener("visibilitychange", check);
    return () => { window.clearTimeout(timer); document.removeEventListener("visibilitychange", check); };
  }, [served]);
  // A deep link with no explicit lot needs the matching lot even beyond page one.
  // Never show the first lot from stale, unfiltered results while resolving it.
  const detailSearch = tender && (buyer || scope || extraCount || (!lot && (selections || q || sort))) ? query({ ...criteria, ids:tender }) : "";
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

  // The API binds a Saved cursor to the exact ordered list of IDs. Preserve
  // every other parameter, including an open detail and its Back entry.
  function restartSavedPage() {
    const url = new URL(window.location.href);
    if (url.searchParams.get("view") !== "saved") return;
    moreRequest.current?.abort();
    if (!url.searchParams.has("cursor")) return;
    url.searchParams.delete("cursor");
    window.history.replaceState(window.history.state, "", url);
    setParams(prev => ({ ...prev, cursor: "" }));
  }

  useEffect(() => {
    function syncAddress() {
      setParams(address(landing));
      setFilters(false);
      setAbout(false);
      setWatching(false);
      setPickingBuyer(false);
      setAdvanced(false);
    }
    function syncSaved(event?: StorageEvent) {
      if (event && event.key !== storageKey && event.key !== null) return;
      if (event) restartSavedPage();
      setSaved(readSaved());
    }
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
  }, [landing]);

  useEffect(() => {
    setFailed(null);
    setMore(false);
    if (savedEmpty) {
      if (cursor) restartSavedPage();
      return;
    }
    if (key && data.key === key) return;
    if (landing && key === landingKey) {
      setData({ key, results: landing.results });
      return;
    }
    if (!key) {
      setData({ key, results: initial });
      return;
    }
    const ctrl = new AbortController();
    const delay = window.setTimeout(() => {
      get<Results>(endpoint + "?" + key, ctrl.signal)
        .then(results => { if (!ctrl.signal.aborted) setData({ key, results }); })
        .catch(error => {
          if (ctrl.signal.aborted) return;
          // An older Back entry or bookmark may predate the change to Saved.
          // Retry once without its cursor. Invalid filters still surface on page one.
          if (inSaved && cursor && error instanceof InvalidSearch) {
            restartSavedPage();
            return;
          }
          setFailed({ key, problem: error instanceof InvalidSearch ? error.message : undefined });
        });
    }, 180);
    return () => { window.clearTimeout(delay); ctrl.abort(); };
  }, [key, inSaved, cursor, savedEmpty, initial, retry, landing, landingKey, data.key]);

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

  function update(patch: Partial<Address>, push = Object.keys(emptyFilters).some(k => k in patch)) {
    const next = { ...params, ...patch };
    if (next.state !== state && patch.district === undefined) next.district = "";
    if (next.state !== state && patch.city === undefined) next.city = "";
    if (Object.keys(searchValues).some(k => k in patch) || "view" in patch) next.cursor = "";
    const path = query(next);
    const stay = landing && next.state === landing.place.state &&
      next.district === (landing.place.district || "") && next.city === (landing.place.city || "");
    const url = (stay ? window.location.pathname : "/") + (path ? "?" + path : "");
    if (push && url !== window.location.pathname + window.location.search) window.history.pushState({ detail: !!next.tender }, "", url);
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
      if (inSaved) restartSavedPage();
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
      const nextCursor = results.next;
      const nextKey = query({ ...searchValues, cursor: nextCursor });
      const next = await get<Results>(endpoint + "?" + nextKey, ctrl.signal);
      if (!ctrl.signal.aborted) {
        const url = new URL(window.location.href);
        url.searchParams.set("cursor", nextCursor);
        window.history.replaceState(window.history.state, "", url);
        setParams(prev => ({ ...prev, cursor: nextCursor }));
        setData({ key: nextKey, results: { ...next, items: [...results.items, ...next.items] } });
      }
    } catch {
      if (!ctrl.signal.aborted) setFeedback("Could not load more tenders. Please try again.");
    } finally { if (!ctrl.signal.aborted) setMore(false); }
  }
  function resetFilters() { update(emptyFilters); }
  function clear() { update({ ...emptyFilters, q: "", sort: "" }); }
  function inform() { setAbout(true); }

  const atLanding = landing && state === landing.place.state && district === (landing.place.district || "") &&
    city === (landing.place.city || "");
  const region = city ? city + " city, " + state : district ? district + " district, " + state : state;
  return <LiveContext.Provider value={!!live}>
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
          <h1>{inSaved ? "Saved tenders" : atLanding ? "Tenders in " + region : "Discover tenders"}</h1>
          <Status live={live} inSaved={inSaved} asOf={initial.asOf}/>
          <noscript>{live
            ? <p>Showing the first page of live listings. Search opens the JSON API. Enable JavaScript for filters and Saved.</p>
            : <p>Showing the first archive page. Search opens the JSON archive. Enable JavaScript for filters and Saved.</p>}</noscript>
          <form action={endpoint} role="search" className="search-box" onSubmit={e => {
            e.preventDefault();
            update({ q: q.trim() });
            document.getElementById("results")?.focus({ preventScroll: true });
            if (window.matchMedia("(max-width: 700px)").matches) document.getElementById("results")?.scrollIntoView({ block: "start" });
          }}>
            <Search size={21}/>
            <input name="q" ref={input} value={q} aria-label="Search tenders" maxLength={160} enterKeyHint="search"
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
            <button className="primary advanced-button" aria-haspopup="dialog" aria-label="More filters"
              aria-describedby="more-label" onClick={() => setAdvanced(true)}>
              <SlidersHorizontal size={16}/><span id="more-label">Value, dates &amp; more</span>
              {extraCount > 0 && <span className="count">{extraCount}</span>}
            </button>
            <fieldset className="scope">
              <legend>Issuing authority</legend>
              <div className="rail" data-second={scope === "national"}>
                {["", "national"].map(value => <label key={value}>
                  <input type="radio" name="scope" value={value} checked={value === scope}
                    onChange={() => update({ scope: value })}/>
                  <span>{value ? "National" : "All"}</span>
                </label>)}
              </div>
              {scope === "national" && <p>Union authorities and institutions. Choose a worksite separately.</p>}
            </fieldset>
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
            <label className="field">
              Tender value
              <span className="select">
                <IndianRupee size={16}/>
                <select aria-label="Tender value" value={valueChoice}
                  onChange={e => { if (e.target.value !== "custom") update(presetBounds(e.target.value)); }}>
                  <option value="">Any value</option>
                  {valueChoice === "custom" && <option value="custom">{customLabel(params.estimateMin, params.estimateMax)}</option>}
                  {valuePresets.map(o => <option value={o.id} key={o.id}>{o.label}</option>)}
                </select>
                <ChevronDown size={15}/>
              </span>
              <small className="field-note">Only tenders with a published value match a value range.</small>
            </label>
            <div className="field">
              <span id="buyer-label">Department</span>
              <button className="select buyer-trigger" aria-haspopup="dialog" aria-labelledby="buyer-label"
                aria-describedby="buyer-value" title={buyer || "All departments"} onClick={() => setPickingBuyer(true)}>
                <Building2 size={16}/><span id="buyer-value">{buyer || "All departments"}</span><ChevronDown size={15}/>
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
              }}>{loading || failed?.key === key || unavailable ? "Show results" : "Show " + (savedEmpty ? 0 : results.total).toLocaleString("en-IN") + (results.total === 1 && !savedEmpty ? " tender" : " tenders")}</button>
            </div>}
          </div>
        </aside>
        <section className="results" aria-label="Tender results">
          <div className="toolbar">
            <h2 aria-live="polite" aria-atomic="true">{loading ? "Searching…" : failed?.key === key ? "Search paused" : unavailable && !savedEmpty && !results.total ? "Unavailable" : (savedEmpty ? 0 : results.total) + (results.total === 1 && !savedEmpty ? " tender" : " tenders")}</h2>
            <WatchButton onOpen={() => setWatching(true)}/>
            {exportHref && <details className="export-menu">
              <summary aria-label="Export these tenders" title="Export these tenders"><Download size={15}/> Export</summary>
              <div className="export-list">
                <a download href={exportHref}>CSV (spreadsheet)</a>
                {ndjsonHref && <a download href={ndjsonHref}>NDJSON (programs)</a>}
                {feedHref && <a href={feedHref}>Atom feed (subscribe)</a>}
              </div>
            </details>}
            <div className="sort">
              <span>Sort by</span>
              <label>
                <strong>{sortLabel}</strong>
                <ChevronDown size={15}/>
                <select aria-label="Sort by" value={newestDefault && sort === "newest" ? "" : sort} onChange={e => update({ sort: e.target.value })}>
                  {newestDefault ? <option value="">Newest first</option> : <>
                    <option value="">{q.trim() ? "Best match" : "Default order"}</option>
                    <option value="newest">Newest first</option></>}
                  {sortChoices.slice(1).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              </label>
            </div>
            <div className="layout rail" data-second={compact} role="group" aria-label="Results layout">
              <button aria-label="Detailed view" title="Detailed view" aria-pressed={!compact} onClick={() => update({ layout: "" })}><Rows2 size={17}/></button>
              <button aria-label="Compact view" title="Compact view" aria-pressed={compact} onClick={() => update({ layout:"compact" })}><List size={19}/></button>
            </div>
          </div>
          {selections > 0 && <div className="chips">
            {[...baseKeys, ...filterKeys].map(field => {
              if (!params[field]) return null;
              const label = field in ranges ? filterLabel(field as keyof typeof ranges, params[field], !!live) :
                field === "amended" ? "Amended only" :
                field === "scope" && scope === "national" ? "National" :
                params[field] + (field === "district" ? " district" : field === "city" ? " city" : "");
              return <button key={field} aria-label={"Remove " + label + (field === "state" && (district || city) ? " and worksite" : "")}
                onClick={() => update({ [field]: "" })}>{field === "buyer" && <Building2 size={14}/>}{label}<X size={13}/></button>;
            })}
          </div>}
          {cursor && !loading && <button className="text-link restart" onClick={() => update({ cursor: "" })}>Back to first page</button>}
          {savedEmpty ?
            <div className="message"><Bookmark/><h3>No saved tenders yet</h3><p>Use the bookmark on a tender to save it in this browser.</p>
              <button className="primary" onClick={() => switchView(false)}>Discover tenders</button></div>
            : failed?.key === key && failed.problem ?
            <div className="message" role="alert"><CircleAlert/><h3>Check your filters</h3><p>{failed.problem}</p>
              <button className="primary" onClick={clear}>Clear search and filters</button></div>
            : failed?.key === key ?
            <div className="message"><CircleAlert/><h3>Search is unavailable</h3><button className="primary" onClick={() => setRetry(retry + 1)}>Try again</button></div>
            : unavailable && !savedEmpty && !results.total && !loading ?
            <div className="message" role="status"><CircleAlert/><h3>Live listings unavailable</h3>
              <p>The last edition has expired, so no listings are shown. This does not mean that no tenders match. Try again later.</p></div>
            : !results.total && !loading ?
            <div className="message"><Search/><h3>No matches in this {inSaved ? 'saved list' : live ? 'edition' : 'archive'}</h3>
              <p>{results.departmentPortal ? (live ? "No listed tenders match these filters. Check the official portal for current notices." : "No archived tenders match these filters. Check the official portal for current notices.") :
                buyer ? "Department names match exactly. Choose another name or remove a filter." :
                scope ? "National includes selected Union authorities and institutions. Try removing a worksite or another filter." :
                (ranges.startFrom || ranges.startTo) && !initial.hasSubmissionStarts ?
                  (live ? "No lot has a documented submission start. Remove the start range to see other tenders." : "No lot in this archive has a documented submission start. Remove the start range to see other tenders.") :
                extraCount ? (live ? "Check your ranges or include records with unknown amounts." : "This archive is partial. Check your ranges or include records with unknown amounts.") :
                district ? "Only recorded worksite districts match this filter. Try another district or remove the filter." :
                "Try a reference, district or work description in English or Hindi."}</p>
              {results.departmentPortal && <a className="text-link portal-link" href={results.departmentPortal.url}
                target="_blank" rel="noopener noreferrer">{results.departmentPortal.name} <ArrowUpRight size={16}/></a>}
              <button className="primary" onClick={clear}>Clear search and filters</button><button className="text-link" onClick={inform}>Check coverage</button></div>
            : <>
              <div aria-busy={loading} inert={loading} className={"cards" + (compact ? " compact" : "")}>
                {results.items.map(item => <ResultCard key={item.id} tender={item} statePaths={statePaths} saved={saved.includes(item.id)} onSave={() => toggleSave(item)}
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
      <span>{live ? "Public notices · Issuer local times" : "Archived public notices · Issuer local times"}</span>
      <button className="text-link" onClick={inform}>About data</button>
    </footer>
    {watching && <Modal title="Search watches" onDismiss={() => setWatching(false)} small>
      <WatchPanel criteria={loading || failed?.key === key ? undefined : criteria}
        items={loading || failed?.key === key || savedEmpty ? [] : results.items} inSaved={inSaved}/>
    </Modal>}
    {advanced && <Modal title="More filters" onDismiss={() => setAdvanced(false)} small>
      <AdvancedFilters initial={ranges} hasSubmissionStarts={initial.hasSubmissionStarts} onApply={values => {
        update(values);
        setAdvanced(false);
      }}/>
    </Modal>}
    {pickingBuyer && <Modal title="Choose department" onDismiss={() => setPickingBuyer(false)} small>
      <DepartmentPicker value={buyer} scope={scope} state={state} onChange={(buyer, scope) => { update({ buyer, scope }); setPickingBuyer(false); }}/>
    </Modal>}
    {about && <Modal title={live ? "About this data" : "About this archive"} onDismiss={() => setAbout(false)} small>
      <div className="about-content">
        <h2>Indian public tenders</h2>
        <p>Our goal is to cover all publicly advertised government tenders across India, from Union ministries and public enterprises to state, district and local authorities.</p>
        <AboutSummary live={live} total={initial.total} asOf={initial.asOf}/>
        <p><a href="/coverage" className="text-link">View source coverage</a> to check the last attempt, successful checks and gaps for each department.</p>
        <Coverage records={initial.total} asOf={initial.asOf}/>
        <p>National includes selected Union departments, institutions and public enterprises. The Department list includes national portals with zero {live ? "listed" : "archived"} tenders. Current availability is unknown.</p>
        <p>District filters use recorded worksites for the selected lot. Office addresses and meeting venues alone do not establish a worksite. A notice may list several districts or leave the location unspecified.</p>
        <p>The Department filter groups tenders by the exact name in {live ? "the notice" : "this archive"}. An issuing office may appear under its own name. Matching names alone do not establish a shared legal identity. Counts in the picker cover the whole {live ? "edition" : "archive"}, including when you filter Saved.</p>
        <p>Dates, deposits and estimates apply to the displayed lot. Categories may be inferred from the title. “Amended only” finds deadline changes. Deadline times follow the issuer’s local clock. Card checks use Indian Standard Time. Coverage reports use UTC.</p>
        <p>Official links may have changed, and attachments or later orders may be missing. Always confirm current terms with the issuer.</p>
        <p>Saved tenders and search watches stay in this browser. Clearing site data removes both.</p>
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
  </LiveContext.Provider>;
}
