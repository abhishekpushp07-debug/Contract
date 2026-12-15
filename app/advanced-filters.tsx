import { useContext, useRef, useState } from "react";
import { CalendarDays, IndianRupee, Files } from "lucide-react";
import {
  amounts, choices, dates, FilterError, liveTrace, parseFilters, readFilters, validDay, type FilterFields,
} from "../lib/filters";
import { LiveContext } from "./live-context";
import { date } from "./records";

const tabs = ["Amounts", "Dates", "Evidence"];
function panelFor(field: keyof FilterFields) {
  if (field in amounts || field === "estimateUnknown" || field === "emdUnknown") return 0;
  if (field in dates || field === "deadline" || field === "publication") return 1;
  return 2;
}

// Allow copying a displayed rupee amount back into a range field. A misplaced
// comma must never turn an invalid limit into a different, valid number.
function rupeeInput(text: string) {
  const raw = text.trim().replace(/^₹\s*(?=\d)/, "");
  return /^\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d{1,2})?$/.test(raw) ? raw.replaceAll(",", "") : raw;
}

const money = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

export function filterLabel(key: keyof FilterFields, value: string, live = false) {
  if (key in amounts) {
    const amount = Number(value);
    return amounts[key as keyof typeof amounts] + " ₹" + (Number.isFinite(amount) ? money.format(amount) : value);
  }
  if (key in dates) return dates[key as keyof typeof dates] + " " + (validDay(value) ? date(value) : value);
  const options: Record<string, string> = live && key === "trace" ? liveTrace : choices[key as keyof typeof choices];
  return Object.hasOwn(options, value) ? options[value] : key + " · " + value;
}

export default function AdvancedFilters({ initial, hasSubmissionStarts, onApply }: {
  initial: FilterFields; hasSubmissionStarts: boolean; onApply: (values: FilterFields) => void;
}) {
  const live = useContext(LiveContext);
  const [tab, setTab] = useState(0);
  const scroller = useRef<HTMLDivElement>(null);
  function switchTab(index: number) {
    setTab(index);
    scroller.current?.scrollTo({ top: 0 });
  }
  function panel(index: number) {
    return { id: "panel-" + index, "aria-labelledby": "tab-" + index, role: "tabpanel", hidden: tab !== index };
  }
  const [draft, setDraft] = useState(initial);
  const [problem, setProblem] = useState<FilterError>();
  function control(key: keyof FilterFields) {
    return {
      name: key, value: draft[key],
      "aria-invalid": problem?.field === key || undefined,
      "aria-describedby": problem?.field === key ? "range-error" : undefined,
      onChange: (event: React.ChangeEvent<HTMLSelectElement | HTMLInputElement>) => {
        setProblem(undefined);
        setDraft({ ...draft, [key]: event.target.value });
      },
    };
  }
  function select(key: keyof typeof choices, label: string, all: string) {
    return <label>{label}
      <select aria-label={label} {...control(key)}>
        <option value="">{all}</option>
        {Object.entries(live && key === "trace" ? liveTrace : choices[key]).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
    </label>;
  }
  function amountRange(key: "estimate" | "emd", label: string) {
    const min = `${key}Min` as const, max = `${key}Max` as const;
    return <fieldset>
      <legend>{label}</legend>
      <div className="bounds">
        <label>Min ₹<input {...control(min)} inputMode="decimal" placeholder="Any" aria-label={amounts[min]}/></label>
        <label>Max ₹<input {...control(max)} inputMode="decimal" placeholder="Any" aria-label={amounts[max]}/></label>
      </div>
      {select(`${key}Unknown`, key === "estimate" ? "Unknown estimates" : "Unknown EMD",
        draft[min] || draft[max] ? "Exclude unknown (default)" : "Include unknown (default)")}
    </fieldset>;
  }
  function dateRange(key: "closing" | "issued", label: string) {
    const start = `${key}From` as const, end = `${key}To` as const;
    return <fieldset>
      <legend>{label}</legend>
      <div className="bounds">
        <label>From<input type="date" {...control(start)} aria-label={dates[start]}/></label>
        <label>To<input type="date" {...control(end)} aria-label={dates[end]}/></label>
      </div>
      {select(key === "closing" ? "deadline" : "publication",
        key === "closing" ? "Closing date availability" : "Issue date availability",
        draft[start] || draft[end] ? "Recorded dates in range" : "Any")}
    </fieldset>;
  }

  return <form className="advanced" noValidate onSubmit={event => {
    event.preventDefault();
    const values = readFilters(key => key in amounts ? rupeeInput(draft[key]) : draft[key]);
    try {
      const invalid = event.currentTarget.querySelector<HTMLInputElement>("input[type=date]:invalid");
      if (invalid) throw new FilterError(invalid.name as keyof FilterFields, "Enter a complete, valid date.");
      parseFilters(values);
    } catch (error) {
      if (!(error instanceof FilterError)) throw error;
      setProblem(error);
      switchTab(panelFor(error.field));
      const focus = event.currentTarget.elements.namedItem(error.field);
      if (focus instanceof HTMLElement) requestAnimationFrame(() => focus.focus());
      return;
    }
    onApply(values);
  }}>
    <div className="rail filter-tabs" role="tablist" aria-label="Filter groups" data-tab={tab}>
      {tabs.map((label, index) =>
        <button type="button" role="tab" key={label} id={"tab-" + index}
          aria-selected={tab === index} aria-controls={"panel-" + index} tabIndex={tab === index ? 0 : -1}
          onClick={() => switchTab(index)} onKeyDown={event => {
            const next = event.key === "ArrowRight" ? (index + 1) % tabs.length :
              event.key === "ArrowLeft" ? (index + tabs.length - 1) % tabs.length :
              event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : null;
            if (next === null) return;
            event.preventDefault();
            switchTab(next);
            document.getElementById("tab-" + next)?.focus();
          }}>{label}</button>)}
    </div>
    <div className="advanced-body" ref={scroller}>
      <section {...panel(0)}>
        <h3><IndianRupee size={17}/>Amounts in INR</h3>
        <p>Use rupees, such as ₹1,25,000 or 125000. Both limits are inclusive.</p>
        <div className="range-pair">
          {amountRange("estimate", "Estimated value")}
          {amountRange("emd", "Bid deposit (EMD)")}
        </div>
        <p className="filter-note">A range excludes unknown amounts by default. A recorded zero is an amount.
          Estimates and deposits must match the same lot.</p>
      </section>
      <section {...panel(1)}>
        <h3><CalendarDays size={17}/>Dates</h3>
        <p>Use the issuer’s local dates, including both days. Ranges skip unknown dates. The notice issue date records
          publication.</p>
        <div className="range-pair">
          {dateRange("closing", "Closing date")}
          {dateRange("issued", "Notice issue date")}
          <fieldset disabled={!hasSubmissionStarts} aria-describedby="start-note">
            <legend>Bid submission start</legend>
            <div className="bounds">
              <label>From<input type="date" {...control("startFrom")} aria-label={dates.startFrom}/></label>
              <label>To<input type="date" {...control("startTo")} aria-label={dates.startTo}/></label>
            </div>
          </fieldset>
          <p id="start-note">{hasSubmissionStarts
            ? "Only lots with an explicit submission start can match this range."
            : (live ? "No lot has a documented submission start. Notice issue and bid opening dates are separate events."
              : "No lot in this archive has a documented submission start. Notice issue and bid opening dates are separate events.")}</p>
        </div>
      </section>
      <section {...panel(2)}>
        <h3><Files size={17}/>Lots and evidence</h3>
        <p>{live ? "This listing may omit later changes. A missing withdrawal or cancellation does not mean bidding is open." : "The archive may omit later changes. A missing withdrawal or cancellation does not mean bidding is open."}</p>
        <div className="range-pair">
          {select("lotStatus", "Lot status", "Any status")}
          {select("lots", "Lots per tender", "Any number")}
          {select("documents", "Official documents", "With or without links")}
          {select("trace", "Bidding instructions and corrections", "Any")}
        </div>
        <p className="filter-note">{live ? "A linked document is a reference to the issuer’s file. Check the issuer’s site for current files and amendments." : "A linked document is a reference in this archive. Check the issuer’s site for current files and amendments."}</p>
      </section>
    </div>
    {problem && <p className="range-error" id="range-error" role="alert">{problem.message}</p>}
    <div className="panel-foot">
      <button type="reset" className="text-link" onClick={() => {
        setDraft(readFilters(() => ""));
        setProblem(undefined);
      }}>Reset more filters</button>
      <button className="primary">Apply filters</button>
    </div>
  </form>;
}
