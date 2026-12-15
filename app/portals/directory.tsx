"use client";

import { memo, useEffect, useRef, useState } from "react";
import {
  ArrowUpRight, BookOpen, Bookmark, Building2, ChartNoAxesColumn, ChevronDown, Compass, Globe, Info, Link2, MapPin,
  PanelsTopLeft, Search, SlidersHorizontal, X
} from "lucide-react";
import {
  emptyPortalQuery, parsePortalQuery, PortalQueryError, portalChoices, portalPath, searchPortals,
  type Portal, type PortalQuery
} from "../../lib/portals";
import { date, Modal } from "../records";
import styles from "./directory.module.css";

const fields = [
  { key: "area", label: "Area", icon: MapPin, all: "All areas" },
  { key: "sector", label: "Sector", icon: PanelsTopLeft, all: "All sectors" },
  { key: "group", label: "Group", icon: Building2, all: "All groups" }
] as const;

const PortalCard = memo(function PortalCard({ portal }: { portal: Portal }) {
  const { id, name, area, kind, tags, url, evidence } = portal;
  const domain = new URL(url).hostname;
  const sourceDomain = new URL(evidence).hostname;
  const pdf = /\.pdf$/i.test(evidence);
  return <article className={styles.card} data-portal-id={id}>
    <div className="card-head">
      <span className="category">{kind}</span>
      <span className={styles.area}><MapPin size={14}/>{area}</span>
    </div>
    <h3>
      <a href={url} target="_blank" rel="noopener noreferrer">
        {name}<ArrowUpRight size={19}/>
      </a>
    </h3>
    <p>{tags.join(" · ")}</p>
    <div className={styles.links}>
      <span>{domain}</span>
      {evidence === url ? <span>Issuer page</span> :
        <a className="text-link" href={evidence} target="_blank" rel="noopener noreferrer"
          title={sourceDomain} aria-label={"Source" + (pdf ? " PDF" : "") + " for " + name + " on " + sourceDomain}>
          Source{pdf && " PDF"}<ArrowUpRight size={14}/>
        </a>}
    </div>
  </article>;
});

export function DirectoryNote({ live, asOf }: { live: boolean; asOf: string }) {
  return <p>This partial directory is dated {date(asOf)}. Counts refer to links. {live
    ? "Live listings on the Discover page come from public portal pages. This directory is reviewed separately and does not show whether a portal is available."
    : "We do not monitor availability or collect live notices from these sites."}</p>;
}

export default function Directory({ live = false }: { live?: boolean }) {
  const [filters, setFilters] = useState(emptyPortalQuery);
  const [invalid, setInvalid] = useState(false);
  const [about, setAbout] = useState(false);
  const [copyStatus, setCopyStatus] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const results = useRef<HTMLHeadingElement>(null);
  const { q, area, sector, group } = filters;
  const { asOf, items } = searchPortals(filters);
  const matches = invalid ? [] : items;

  useEffect(() => {
    function restore() {
      try {
        setFilters(parsePortalQuery(new URLSearchParams(window.location.search)));
        setInvalid(false);
      } catch (error) {
        if (!(error instanceof PortalQueryError)) throw error;
        setFilters(emptyPortalQuery);
        setInvalid(true);
      }
    }
    function shortcut(event: KeyboardEvent) {
      if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey &&
        !document.querySelector("dialog[open]") && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || "")) {
        event.preventDefault();
        input.current?.focus();
      }
    }
    restore();
    window.addEventListener("popstate", restore);
    window.addEventListener("keydown", shortcut);
    return () => {
      window.removeEventListener("popstate", restore);
      window.removeEventListener("keydown", shortcut);
    };
  }, []);

  useEffect(() => {
    if (!copyStatus) return;
    const timer = window.setTimeout(() => setCopyStatus(""), 2400);
    return () => window.clearTimeout(timer);
  }, [copyStatus]);

  function update(patch: Partial<PortalQuery>) {
    const next = { ...filters, ...patch };
    window.history.replaceState(null, "", portalPath(next));
    setInvalid(false);
    setFilters(next);
    setCopyStatus("");
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.origin + portalPath(filters));
      setCopyStatus("Copied");
    } catch { setCopyStatus("Use address bar"); }
  }

  return <>
    <a href="#portal-results" className="skip">Skip to results</a>
    <header className="topbar">
      <div className="wrap nav-row">
        <a href="/" className="brand"><span aria-hidden="true"/>contract</a>
        <nav aria-label="Main">
          <a href="/"><Compass size={18}/>Discover</a>
          <a href="/?view=saved"><Bookmark size={17}/>Saved</a>
          <a href="/portals" aria-current="page"><Globe size={17}/>Portals</a>
          <a href="/coverage"><ChartNoAxesColumn size={17}/>Coverage</a>
        </nav>
        <button className="about-link" aria-label="About portals" onClick={() => setAbout(true)}>
          <Info size={17}/><span>About portals</span>
        </button>
      </div>
    </header>
    <main>
      <div className="hero">
        <div className="wrap">
          <h1>Tender portals</h1>
          <p><BookOpen size={16}/>Directory · {date(asOf)}{live ? " · Reviewed separately from live listings" : " · No live listings"}</p>
          <form role="search" className="search-box" onSubmit={event => {
            event.preventDefault();
            update({ q: q.trim() });
            results.current?.focus();
            results.current?.scrollIntoView({ block: "nearest" });
          }}>
            <Search size={21}/>
            <input ref={input} aria-label="Search portals" value={q} maxLength={160} enterKeyHint="search"
              autoComplete="off" spellCheck={false} placeholder="Name, area or sector"
              onChange={event => update({ q: event.target.value })}/>
            {q ? <button type="button" className="clear-input" aria-label="Clear search" onClick={() => {
              update({ q: "" }); input.current?.focus();
            }}><X size={16}/></button> : <kbd aria-hidden="true">/</kbd>}
            <button className="primary search-button" type="submit">Search</button>
          </form>
        </div>
      </div>
      <div className="wrap workspace">
        <aside className={"filters " + styles.filters} aria-label="Portal filters">
          <div className="filter-head"><h2><SlidersHorizontal size={18}/>Filters</h2></div>
          <div className={styles.fields}>
            {fields.map(({ key, label, icon: Icon, all }) =>
              <label className="field" key={key}>
                {label}
                <span className="select">
                  <Icon size={16}/>
                  <select aria-label={label} value={filters[key]} title={filters[key] || all}
                    onChange={event => update({ [key]: event.target.value })}>
                    <option value="">{all}</option>
                    {filters[key] && !portalChoices[key].includes(filters[key]) && <option>{filters[key]}</option>}
                    {portalChoices[key].map(value => <option key={value}>{value}</option>)}
                  </select>
                  <ChevronDown size={15}/>
                </span>
              </label>
            )}
          </div>
          <p className={styles.guidance}>Check the official notice for changes, deadlines and where to submit your bid.</p>
        </aside>
        <section aria-label="Portal results">
          <div className={"toolbar " + styles.toolbar}>
            <h2 id="portal-results" ref={results} tabIndex={-1} aria-live="polite" aria-atomic="true">
              {matches.length} {matches.length === 1 ? "portal" : "portals"}
            </h2>
            {!invalid && <button className="text-link" aria-label="Copy link to these portals" onClick={copyLink}>
              <Link2 size={16}/><span aria-live="polite">{copyStatus || "Copy link"}</span>
            </button>}
          </div>
          {(area || sector || group) && <div className="chips">
            {fields.map(({ key }) => filters[key] && <button key={key} aria-label={"Remove " + filters[key]}
              onClick={() => update({ [key]: "" })}>{filters[key]}<X size={13}/></button>)}
          </div>}
          {matches.length ? <div className={styles.grid}>
            {matches.map(portal => <PortalCard key={portal.id} portal={portal}/>)}
          </div> : <div className="message">
            <Search/><h3>{invalid ? "Check your link" : "No matching portals"}</h3>
            <p>{invalid ? "The link contains an invalid or repeated filter." :
              "This directory is partial. Try a shorter name or remove a filter."}</p>
            <button className="primary" onClick={() => { update(emptyPortalQuery); input.current?.focus(); }}>
              Clear search and filters
            </button>
          </div>}
        </section>
      </div>
    </main>
    <footer className="wrap">
      <span>contract</span><span>Selected public procurement sites across India</span>
      <button className="text-link" onClick={() => input.current?.focus()}>Back to search</button>
    </footer>
    {about && <Modal title="About this directory" onDismiss={() => setAbout(false)} small>
      <div className="about-content">
        <h2>Finding a tender</h2>
        <p>Choose India for national portals or select a state or union territory for regional sites. Area describes the portal’s scope. Sector includes topics such as notices and awards.</p>
        <p>Open a portal by selecting its name. A separate Source link points to the reference for that address. “Issuer page” means the portal itself is the reference. External links open in a new tab.</p>
        <DirectoryNote live={live} asOf={asOf}/>
        <p>The issuer may publish changes and accept bids on different sites. Follow the instructions in the notice and check for amendments before submitting.</p>
      </div>
    </Modal>}
  </>;
}
