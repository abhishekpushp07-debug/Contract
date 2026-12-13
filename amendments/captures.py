"""Read linked snapshots of one offline register. No navigation or retrieval."""
from hashlib import sha256
from datetime import datetime, timedelta, timezone
import re

from adapter import replay
from amendment import extract_digest
from amendment.extract import discover
from budget.model import digest, encode, fields
from identity.model import key
from lots.model import bounded, code, plain
from policy.model import require
from rights.schema import canonical_origin
from validators.metadata import utc, stamp


def _clock(cell, zone, observed):
    if not cell:
        return None
    if cell.endswith("Z"):
        require(zone in (None, "UTC"), "Conflicting clock declaration")
        value = utc(cell)
    else:
        require(zone in ("UTC", "IST") and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", cell),
                "Need a declared local clock")
        offset = timedelta(minutes=330 if zone == "IST" else 0)
        value = datetime.fromisoformat(cell).replace(tzinfo=timezone(offset)).astimezone(timezone.utc)
    require(value <= observed, "Future source clock")
    return stamp(value)


def _manifest(obs, cells):
    state = cells.get("manifest", {}).get("raw")
    entries = []
    files = cells.get("documents")
    if not files and state is None:
        return None
    require(files and state in ("complete", "partial"), "Missing manifest extent or files")
    for doc in obs["documents"]:
        link = doc["anchor"]
        require(link["url"] and link["label"] == link["label"].strip(), "Invalid attachment")
        entries.append(dict(name=code(link["label"]), url=link["url"], ordinal=link["ordinal"]))
    require(len(entries) <= 64 and len({e["name"] for e in entries}) == len(entries),
            "Ambiguous attachment names")
    literal = "".join(e["name"] for e in entries) or "None"
    require("".join(files["raw"].split()) == literal, "Unlinked or ambiguous file")
    return dict(extent=state, entries=entries, cell=files["cell"])


def _board(obs, source, heading, visible):
    """Convert only an exact, linked Corrigendum cell to a C035 observation."""
    anchor, = heading.get("links", [])
    require(anchor["label"] == obs["amendment"] and anchor["url"], "Incomplete corrigendum link")
    binding = {k: source[k] for k in ("source_key", "tenant", "selector")}
    receipt = {k: source[k] for k in ("url", "sha256", "observed_at")}
    receipt.update(access="official_link_only")
    item = dict(binding=binding, receipt=receipt, row_number=heading["cell"]["row"],
                row=f'Corrigendum {obs["amendment"]} | {anchor["url"]}')
    if visible:
        item["visible_at"] = visible
    item["extract_sha256"] = extract_digest(item)
    entry = dict(id=obs["reference"], listing=item, processed_at=source["processed_at"])
    return discover(entry, {encode(binding): canonical_origin(source["url"])})


def _read(obs, source, scope, kind, page):
    cells = {}
    for cell in obs["fields"]:
        name = cell["name"] or " ".join(cell["label"].casefold().split())
        require(name not in cells, "Ambiguous column")
        cells[name] = cell

    def value(name):
        return cells.get(name, {}).get("raw") or None

    tender, lot, native = code(obs["raw_id"]), obs["lot"], obs["amendment"]
    if lot is not None:
        code(lot)
    if native is not None:
        code(native)
    require((native or kind not in ("corrections", "archive"))
            and (not native or kind != "newspaper"), "Unexpected register row")
    zone = value("timezone")
    require(zone in (None, "IST", "UTC"), "Unsupported zone")
    observed = utc(source["observed_at"])
    acquired = utc(source["fetched_at"])
    published, visible, changed = (_clock(value(field), zone, observed)
                                   for field in ("published", "visible", "changed by"))
    lag = int((acquired - utc(visible)).total_seconds()) if visible else None
    age = int((observed - utc(published)).total_seconds()) if published else None
    require(not (visible and published) or published <= visible, "Visibility precedes publication")
    board = _board(obs, source, cells["amendment"], visible) if native else None
    body = value("body")
    if body is not None:
        require(body.strip() and len(body) <= 16384, "Invalid notice body")
    required = [code(v) for v in value("required").split(",")] if value("required") else []
    require(len(required) <= 64 and len(set(required)) == len(required), "Ambiguous requirements")
    if kind == "newspaper":
        require(body, "Missing external citation")

    identity = dict(scope, tender=tender, lot=lot, native=native)
    return dict(identity=identity, event_id=key("event", identity), page=page, channel=kind,
                reference=obs["reference"], title=obs["title"], fields=obs["fields"],
                published_at=published, first_seen=source["observed_at"], visible_at=visible,
                acquired_at=source["fetched_at"],
                lag_seconds=lag, age_seconds=age, changed_by=changed, label=value("change label"),
                timezone=dict(raw=zone, cell=cells["timezone"]["cell"]) if zone else None,
                body=body, body_sha256=sha256(body.encode()).hexdigest() if body else None,
                manifest=_manifest(obs, cells), required=required, board=board)


def _facts(row):
    # A repeated row can move between pages or anchor positions.
    return digest([(f["label"], f["raw"], [a["url"] for a in f.get("links", [])])
                   for f in row["fields"]] + [[(e["name"], e["url"])
                   for e in (row["manifest"] or {}).get("entries", [])]])


def snapshot(kind, panels, as_of):
    require(bounded(panels, "pages", 16), "Empty scan")
    pages, events, seen = [], {}, set()
    following = None
    count = 0
    for page, panel in enumerate(panels, 1):
        fields(panel, "identity request capture")
        require("sha256" in panel["capture"], "Pin the saved page digest")
        report = replay(panel)
        require(report["status"] in ("parsed", "empty") and report["operation"] == "listing"
                and all(w["code"] == "unknown_column" for w in report["warnings"]), "Unreliable page")
        source = report["source"]
        here = {k: plain(source[k], 128) for k in ("buyer", "source_id", "tenant", "selector", "source_key")}
        here["origin"] = canonical_origin(source["url"])
        require(utc(source["evidence"]["observed_at"]) <= utc(source["observed_at"])
                <= utc(source["fetched_at"]) <= utc(source["processed_at"]) <= as_of,
                "Unusable observation clocks")
        if pages:
            require(here == scope and following and following["page"] == page
                    and following["anchor"]["url"] == source["url"]
                    and pages[-1]["source"]["observed_at"] <= source["observed_at"],
                    "Broken or unscoped pagination")
        scope = here
        require(source["url"] not in seen, "Repeated page")
        seen.add(source["url"])
        following = report["next_page"]
        count += len(report["observations"])
        require(count <= 512, "Too many register rows")
        rows = []
        for obs in report["observations"]:
            row = _read(obs, source, scope, kind, page)
            prior = events.setdefault(row["event_id"], row)
            require(prior is row or _facts(prior) == _facts(row), "Conflicting observations in scan")
            rows.append(row)
        pages.append(dict(source=source, rows=rows, next_page=following,
                          status=report["status"], warnings=report["warnings"]))
    require(following is None, "Missing continuation")
    checkpoint = dict(channel=kind, scope=scope, page=len(pages), timestamp=source["observed_at"],
                      url=source["url"], snapshot_sha256=digest(panels),
                      anchors=[r["event_id"] for r in pages[-1]["rows"]])
    return dict(pages=pages, cursor=checkpoint), events


def scan(item, as_of):
    fields(item, "channel current", "previous cursor")
    kind = item["channel"]
    require(kind in ("notices", "corrections", "archive", "newspaper"), "Unknown register")
    old, past, resume = None, {}, None
    if "previous" in item:
        old, past = snapshot(kind, item["previous"], as_of)
    if "cursor" in item:
        resume = item["cursor"]
        require(old and encode(resume) == encode(old["cursor"]), "Detached checkpoint")
    new, present = snapshot(kind, item["current"], as_of)
    scope = new["cursor"]["scope"]
    first = new["pages"][0]["source"]
    if old:
        require(scope == old["cursor"]["scope"] and old["cursor"]["timestamp"] < first["observed_at"]
                and first["url"] == old["pages"][0]["source"]["url"], "Unrelated or stale scans")
    overlap = [dict(event_id=k, previous_page=past[k]["page"], current_page=v["page"])
               for k, v in present.items() if k in past]
    # Resume at the previous boundary. Still look back through all newer pages
    # and forward through every continuation, including an extended tail.
    start = min(resume["page"], len(new["pages"])) if resume else 1
    order = [start, *range(start - 1, 0, -1), *range(start + 1, len(new["pages"]) + 1)]
    replayed = {}
    for i in order:
        for row in new["pages"][i - 1]["rows"]:
            replayed[row["event_id"]] = present[row["event_id"]]
    trace = dict(channel=kind, previous=old, current=new, resumed_from=resume,
                 inspected_pages=order, overlap=overlap, last_checked=new["cursor"]["timestamp"])
    return trace, scope, past, replayed
