"use client";

import { useState, type ReactNode } from "react";
import { useSearchParams } from "next/navigation";
import {
  Archive, Bookmark, Building2, ChartNoAxesColumn, ChevronDown, Compass, Download,
  Globe, Info, MapPin, Search, SlidersHorizontal
} from "lucide-react";
import {
  parseRegisterQuery, registerPath, selectRegister, RegisterQueryError, type Register
} from "../../lib/register-query";
import { date, Modal } from "../records";
import SourceCard, { CheckTime } from "./source-check";
import styles from "./register.module.css";

function errorLink(message: string) {
  return <div className={"message wrap " + styles.error} role="alert">
    <Info/><h2 id="source-checks" tabIndex={-1}>Check your coverage link</h2><p>{message}.</p>
    <a className="text-link" href="/coverage">Open the published register</a>
  </div>;
}

function RegisterResults({ register }: {register: Register}) {
  const params = useSearchParams();
  if (params === null) {
    return <div id="source-checks" tabIndex={-1} className="message wrap" role="status">Loading coverage filters…</div>;
  }
  let filters;
  try {
    filters = parseRegisterQuery(register, params);
  } catch (error) {
    if (error instanceof RegisterQueryError) return errorLink(error.message);
    throw error;
  }
  const { state, buyer, revision } = filters;
  const region = register.regions.find(r => r.state === state);
  const office = register.rows.find(r => r.buyerId === buyer || r.buyer === buyer);
  if ((state && !region) || (buyer && !office)) return errorLink("The state, territory or department is unknown");
  const { rows, sourceCount, buyerCount, authorityCount, recordCount } = selectRegister(register, filters);
  const buyers = new Map(register.rows.map(r => [r.buyerId, r.buyer]));
  const reset = registerPath({ revision });
  const failuresFirst = [...rows].sort((a, b) => Number(b.result === "failed") - Number(a.result === "failed"));

  function update(next: string) {
    window.history.pushState(null, "", next);
  }

  return <div className="wrap workspace">
    <aside className={"filters " + styles.filters} aria-label="Coverage filters">
      <div className="filter-head"><h2><SlidersHorizontal size={18}/>Filters</h2></div>
      <form action="/coverage" method="get">
        {revision && <input type="hidden" name="revision" value={revision}/>}
        <label className="field">State or union territory
          <span className="select">
            <MapPin size={16}/>
            <select aria-label="State or union territory" name="state" title={state || "All areas"}
              value={state ?? ""} onChange={e => update(registerPath({ ...filters, state: e.target.value }))}>
              <option value="">All areas</option>
              {register.regions.map(area => <option key={area.state}>{area.state}</option>)}
            </select>
            <ChevronDown size={15}/>
          </span>
        </label>
        <label className="field">Department or office
          <span className="select">
            <Building2 size={16}/>
            <select aria-label="Department or office" name="buyer" title={office?.buyer || "All departments"}
              value={office?.buyerId ?? ""} onChange={e => update(registerPath({ ...filters, buyer: e.target.value }))}>
              <option value="">All departments</option>
              {[...buyers].sort((a, b) => a[1].localeCompare(b[1], "en")).map(([id, name]) =>
                <option key={id} value={id}>{name}</option>)}
            </select>
            <ChevronDown size={15}/>
          </span>
        </label>
        <noscript><button className="primary">Apply filters</button></noscript>
      </form>
      {(buyer || state) && <a className={"text-link " + styles.clear} href={reset} onClick={e => {
        e.preventDefault();
        update(reset);
        document.querySelector<HTMLSelectElement>('select[name="state"]')?.focus();
      }}>Clear filters</a>}
      <p className={styles.guide}>
        Each entry covers one department name on one source. {authorityCount === null ?
          "The number of distinct legal buyers is unknown." :
          <>These names represent {authorityCount} legal {authorityCount === 1 ? "buyer" : "buyers"}.</>}
      </p>
    </aside>
    <section aria-label="Source checks" className={styles.results}>
      <div className={styles.toolbar}>
        <div role="status" aria-atomic="true">
          <h2 id="source-checks" tabIndex={-1}>{sourceCount} {sourceCount === 1 ? "source" : "sources"}</h2>
          <p>{buyerCount} department {buyerCount === 1 ? "name" : "names"} · {recordCount} archived {recordCount === 1 ? "invitation" : "invitations"}</p>
        </div>
        <a href={registerPath({ ...filters, revision: register.revision }, true)}
          className="text-link" aria-label="Download JSON for these filters"
          download={"contract-coverage-" + register.asOf.slice(0, 10) + "-" + register.revision + ".json"}>
          <Download size={16}/>Download JSON
        </a>
      </div>
      {region && !office && region.status === "mixed" && <p className={styles.mixed}>Mixed coverage in {region.state}. Check each source for gaps.</p>}
      {rows.length ? <div className="cards">{failuresFirst.map(row =>
        <SourceCard key={row.sourceId + "/" + row.state + "/" + row.buyerId} row={row}/>
      )}</div> : <div className="message">
        <Search/><h3>{region && !region.sourceCount ? "No sources listed for " + region.state : "No matching sources"}</h3>
        <p>{office && region ? <>This register has no entry for {office.buyer} in {region.state}. </> : null}
          Other tenders may exist. Check the issuer’s portal before bidding.</p>
        <a className="text-link" href="/portals">Browse tender portals</a>
      </div>}
    </section>
  </div>;
}

export default function RegisterView({ register, children }: {register: Register; children?: ReactNode}) {
  const [about, setAbout] = useState(false);
  return <>
    <a href="#source-checks" className="skip">Skip to source checks</a>
    <header className="topbar">
      <div className="wrap nav-row">
        <a href="/" className="brand"><span aria-hidden="true"/>contract</a>
        <nav aria-label="Main">
          <a href="/"><Compass size={18}/>Discover</a>
          <a href="/?view=saved"><Bookmark size={17}/>Saved</a>
          <a href="/portals"><Globe size={17}/>Portals</a>
          <a href="/coverage" aria-current="page"><ChartNoAxesColumn size={17}/>Coverage</a>
        </nav>
        <button className="about-link" aria-label="About coverage" onClick={() => setAbout(true)}>
          <Info size={17}/><span>About coverage</span>
        </button>
      </div>
    </header>
    <main>
      <div className={"hero " + styles.hero}>
        <div className="wrap">
          <h1>Source coverage</h1>
          <p><Archive size={16}/>Archived sample · {date(register.asOf)} · No live checks</p>
        </div>
      </div>
      {children}
      <RegisterResults register={register}/>
    </main>
    <footer className="wrap">
      <span>contract</span><span>Register {register.revision} · <CheckTime value={register.asOf}/></span>
      <button className="text-link" onClick={() => setAbout(true)}>About coverage</button>
    </footer>
    {about && <Modal title="About coverage" onDismiss={() => setAbout(false)} small>
      <div className="about-content">
        <h2>Reading the register</h2>
        <p>The register lists selected sources by jurisdiction. A state entry can cover just one office. Check the issuer’s current notice and amendments before bidding.</p>
        <p>A sample check records the latest archived invitation check for that office. A listing check covers the publisher’s site across offices. After a failed refresh, the last successful check and earlier examples stay visible.</p>
        <p>We count a shared site once and list each department name separately. Names alone cannot establish legal identity. A gap here tells you what this archive lacks. Other tenders may exist.</p>
        <p>Notice recall measures how many invitations matched an independent sample for a given period. Unmeasured means we cannot estimate how many notices we missed.</p>
        <p>Issuer links open in a new tab. Download JSON includes your filtered results as of <CheckTime value={register.asOf}/>.</p>
      </div>
    </Modal>}
  </>;
}
