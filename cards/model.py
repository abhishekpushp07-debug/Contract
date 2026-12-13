"""A private, escaped card and structured view of a single archived work lot."""
from collections import Counter
from copy import deepcopy
from zoneinfo import ZoneInfo
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import quote, urlencode, urlsplit

from indexing.model import bounded, digest, integer, scope, string
from policy.model import fields, instant, require, rows
from search.snapshot import catalogue


def render_budget(sample):
    """Evaluate an observed visible-card paint, never HTTP completion alone."""
    fields(sample, "latency_ms download_bps upload_bps request_ms paint_ms budget_ms")
    expected = dict(latency_ms=150, download_bps=1600000, upload_bps=750000)
    require(all(integer(sample[k]) == v for k, v in expected.items()), "Expected fixed 3G profile")
    elapsed = integer(sample["paint_ms"], 0) - integer(sample["request_ms"], 0)
    require(elapsed > 0, "Invalid card paint")
    limit = integer(sample["budget_ms"])
    return dict(profile="3G", elapsed_ms=elapsed, budget_ms=limit,
                result="over_budget" if elapsed > limit else "within_budget")


def _link(value):
    url = urlsplit(string(value, 2048))
    require(url.scheme == "https" and url.hostname and url.username is None
            and url.port in (None, 443) and not re.search(r"[\s\\]", value)
            and not re.search(r"(?i)(^|/)(login|signin|sign-in)([./]|$)", url.path)
            and not re.search(r"(?i)(token|signature|password|session|secret)", url.query),
            "Public source citation required")
    return value


def _clean(tender):
    """Strip only the reviewed display metadata for the common catalogue validator."""
    copy = deepcopy(tender)
    require(isinstance(copy, dict), "Tender required")
    if "division" in copy:
        string(copy.pop("division"))
    require(re.fullmatch(r"[A-Za-z0-9._-]{1,128}", string(copy.get("id"))), "Invalid tender ID")
    for lot in rows(copy.get("lots"), "lots"):
        require(isinstance(lot, dict), "Lot required")
        if "emdPercent" in lot:
            integer(lot.pop("emdPercent"), 0, 100)
        if "timeZone" in lot:
            require(lot.pop("timeZone") == "IST", "Only printed IST supported")
        if lot.get("emd") is None:
            lot.pop("emd", None)
        if "submissionStart" in lot:
            start, end = string(lot["submissionStart"]), lot.get("deadline")
            if end:
                end = string(end)
                require(start[:10] <= end[:10] and ("T" not in end or start <= end), "Reversed dates")
        for doc in rows(lot.get("evidence"), "evidence"):
            require(isinstance(doc, dict) and doc.pop("access", "source-only") in ("source-only", "mirrored"),
                    "Unknown document state")
    docs = catalogue([copy])
    for doc in docs:
        _link(doc["citation"])
        lot = doc["original_lot"]
        for e in lot["evidence"] + [c["evidence"] for c in lot["changes"]]:
            _link(e["url"])
        if "submissionStartEvidence" in lot:
            _link(lot["submissionStartEvidence"]["url"])
    return docs


def _place(unit):
    label = unit.get("state")
    districts = unit.get("workDistricts") or ([unit["district"]] if unit.get("district") else [])
    city = unit.get("city")
    directory = json.loads((Path(__file__).parents[1] / "geo/data/directory.json").read_bytes())
    key = next((r["key"] for r in directory["regions"] if r["verified"] and r["kind"] in ("state", "ut")
                and r["label"] == label and r["start"] <= directory["snapshot"]
                and (not r["end"] or r["end"] >= directory["snapshot"])), None)
    names = ([city + " city"] if city else []) + [d + " district" for d in districts]
    routes = []
    if key:
        base = "/worksites/" + key.lower()
        routes.append(base)
        for kind, value in [("district", d) for d in districts] + ([("city", city)] if city else []):
            if len(value) <= 100 and value not in (".", "..") and not re.search(r"[/\\]", value):
                routes.append(base + "/" + kind + "/" + quote(value, safe=""))
    if label:
        names.append(label if names else label + " (state or UT only)")
    return ", ".join(names) or "Worksite unconfirmed", routes


def _status(projection, tender):
    success = instant(tender["checked"])
    now = instant(projection["as_of"]) if "as_of" in projection else success
    require(now >= success, "Future verification")
    stale = False
    if "max_age_minutes" in projection:
        require("as_of" in projection, "Missing observation clock")
        stale = (now - success).total_seconds() > 60 * integer(projection["max_age_minutes"])
    if "failed_refresh" in projection:
        event = projection["failed_refresh"]
        fields(event, "buyer source checked attempt")
        require(all(event[k] == tender[k] for k in ("buyer", "source", "checked"))
                and success < instant(event["attempt"]) <= now, "Unbound refresh")
        return "Refresh failed · Stale listing" if stale else "Refresh failed · Last known record"
    return "Stale listing" if stale else "Archived"


def _navigation(request):
    filters = request.get("filters", {})
    fields(filters, "", "q state district city scope category buyer amended sort estimateMin estimateMax "
           "emdMin emdMax estimateUnknown emdUnknown startFrom startTo closingFrom closingTo issuedFrom issuedTo "
           "lotStatus deadline publication documents lots trace layout view")
    pairs = [(name, string(value)) for name, value in sorted(filters.items())]
    if "cursor" in request:
        pairs.append(("cursor", string(request["cursor"], 80)))
    return pairs, "/" + ("?" + urlencode(pairs) if pairs else "")


def _money(amount):
    if amount is None:
        return "Undisclosed"
    digits = str(amount)
    head = digits[:-3]
    return "₹" + (re.sub(r"(?<=.)(?=(..)+$)", ",", head) + "," if head else "") + digits[-3:]


def _html(view):
    v = {k: escape(value) for k, value in view.items() if isinstance(value, str)}
    change = (f'<a href="{v["change_url"]}">Latest change · {v["change"]}</a>' if view["change"] else "")
    details = "".join(f"<dt>{name}</dt><dd>{v[key]}</dd>" for name, key in [
        ("Issued", "issued"), ("Bid submission start", "start"), ("Submission deadline", "close"),
        ("Estimated value", "estimate"), ("Bid deposit (EMD)", "emd"), ("Documents", "documents")])
    return (f'<article style="overflow-wrap:anywhere;min-width:0"><p>{v["status"]} · {v["reference"]}</p>'
            f'<h3><a href="{v["detail"]}" aria-label="{v["accessible_name"]}" '
            'style="display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden">'
            f'{v["title"]}</a></h3><p>{v["department"]}</p><p>{v["lot_label"]} · {v["worksite"]}</p>'
            f'<dl>{details}</dl>{change}<p>Last checked <time datetime="{v["checked_at"]}">{v["checked"]}</time></p>'
            f'<a href="{v["source"]}">{v["source_label"]}</a></article>')


def render_card(projection):
    """Render one lot, scoped by the checked archive tender. No network or device clock."""
    bounded(projection)
    fields(projection, "tender lot", "filters cursor as_of max_age_minutes failed_refresh cached_close measurement")
    tender, code = projection["tender"], string(projection["lot"])
    docs = _clean(tender)
    match = next((d for d in docs if d["lot"] == code), None)
    require(match, "Lot outside invitation")
    unit = next(lot for lot in tender["lots"] if lot["id"] == code)
    history = unit["changes"]
    change = history[-1]["evidence"] if history and not unit.get("status") else None
    files = {}
    links = unit["evidence"] + [c["evidence"] for c in history]
    if "submissionStartEvidence" in unit:
        links += [unit["submissionStartEvidence"]]
    for link in links:
        key = link["url"].split("#")[0]
        if files.get(key) != "source-only":
            files[key] = link.get("access", "source-only")
    counts = Counter(files.values())
    summary = " · ".join(f"{counts[k]} {k}" for k in sorted(counts)) or "No file confirmed"
    first = unit["evidence"][0] if unit["evidence"] else dict(url=tender["source"], label="Issuer page")
    site, routes = _place(unit)
    title, reference = tender["title"], tender["reference"]
    lot_label = "Lot " + code
    if unit.get("status"):
        lot_label += " · " + unit["status"].capitalize()
    deposit = _money(unit.get("emd"))
    if unit.get("emd") is None and unit.get("emdPercent") is not None:
        deposit = f'{unit["emdPercent"]}% of tender value'

    def local(value):
        if not value:
            return "Unconfirmed"
        return value.replace("T", " ") + (" " + unit.get("timeZone", "issuer local") if "T" in value else "")

    checked = instant(tender["checked"]).astimezone(ZoneInfo("Asia/Kolkata"))
    selection = [("tender", tender["id"]), ("lot", code)]
    pairs, back = _navigation(projection)
    cached = projection.get("cached_close")
    if cached is not None:
        string(cached)
    view = dict(mode="archive", scope=scope(match), evidence_sha256=digest(tender),
                title=title, reference=reference, accessible_name=f"View {reference} · {title}",
                department=" · ".join(filter(None, [tender["buyer"], tender.get("division")])),
                lot_label=lot_label, worksite=site, worksite_routes=routes, robots="noindex, nofollow",
                issued=tender.get("issued", "Unconfirmed"), start=local(unit.get("submissionStart")),
                close="No active deadline" if unit.get("status") else local(unit.get("deadline")),
                estimate=_money(unit.get("estimate")), emd=deposit, documents=summary,
                change=change and change["label"], change_url=change and change["url"],
                checked=checked.strftime("%Y-%m-%d %H:%M IST"), checked_at=tender["checked"], status=_status(projection, tender),
                source=first["url"], source_label=first["label"], register=tender["source"],
                canonical="/?" + urlencode(selection), detail="/?" + urlencode(pairs + selection), back=back,
                cache_mismatch="cached_close" in projection and cached != unit.get("deadline"),
                warnings=match["warnings"])
    filters = [(name, value) for name, value in pairs if name != "cursor"]
    if filters:
        entries = "".join(f"<li>{escape(name)} · {escape(value)}</li>" for name, value in filters)
        view["controls"] = f"<details><summary>Filters ({len(filters)})</summary><ul>{entries}</ul></details>"
    view["html"] = _html(view)
    if "measurement" in projection:
        view["measurement"] = render_budget(projection["measurement"])
    return view


def landing(cards, path):
    """Resolve a path against an already rendered archive page, never alias text."""
    string(path, 512)
    require(0 <= len(rows(cards, "cards")) <= 50, "Page limit")
    matches = [v["canonical"] for v in cards if path in v["worksite_routes"]]
    return dict(status=200 if matches else 404, items=matches, robots="noindex, nofollow")
