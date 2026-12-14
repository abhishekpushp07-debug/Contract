"""B05 group 2 controls: CPPP route permissions, listing checks, organisation chains, detail IDs and event slots."""
import re
from html.parser import HTMLParser

from nic.reader import _NAMES, _key, _prompt  # reuse the NIC column vocabulary and session/access prompt rules
from rights import evaluate

from v3.b05.common import Rejected, comparison, scoped_key


def route_inventory(routes, terms, origin, at):
    """B05.06 Each CPPP route is authorised only by its own dated terms; being reachable grants nothing."""
    resources = [{"id": r["id"], "url": origin + r["path"], "owner": "CPPP", "class": r["class"]} for r in routes]
    asks = []
    for r in routes:
        ask = {"id": r["id"], "resource": r["id"], "action": r["action"], "at": at}
        if r["action"] == "listing":
            ask["interval_minutes"] = r["interval_minutes"]
        asks.append(ask)
    report = evaluate(dict(terms, resources=resources, requests=asks))
    decided = {d["id"]: d for d in report["decisions"]}
    out = {}
    for r in routes:
        d = decided[r["id"]]
        out[r["id"]] = {"method": r["method"], "path": r["path"], "action": r["action"], "accessible": r["accessible"],
                        "authorised": d["status"] == "allow", "reason": d["reason"],
                        "terms": sorted("%s:%s" % (d["snapshot"], rule) for rule in d["active"])}
    return out


class _Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text, self.heading, self.headers, self.rows, self._row, self._tag = [], None, [], [], None, None

    def handle_starttag(self, tag, attrs):
        self._tag = tag
        if tag == "tr":
            self._row = []

    def handle_endtag(self, tag):
        if tag == "tr" and self._row is not None:
            if self.headers:
                self.rows.append(self._row)
            else:
                self.headers = self._row
            self._row = None
        self._tag = None

    def handle_data(self, data):
        if not data.strip():
            return
        if self._row is not None:
            self._row.append(data.strip())
        else:
            self.text.append(data.strip())
        if self._tag in ("h2", "h3") and self.heading is None:
            self.heading = data.strip()


PAGER = re.compile(r"Page (\d+) of (\d+)")


def check_listing(page, org, heading="Latest Tenders"):
    """B05.07 Accept listing rows only after status, prompts, heading, organisation and page controls all check."""
    if page["status"] != 200:
        raise Rejected("http-status", status=page["status"])
    parsed = _Page()
    parsed.feed(page["html"])
    prompt = _prompt(" ".join(parsed.text))
    if prompt:
        raise Rejected(prompt, rows_withheld=len(parsed.rows), url=page["url"])
    if parsed.heading is None or _key(parsed.heading) != _key(heading):
        raise Rejected("heading-missing", found=parsed.heading)
    shown = next((t.split(":", 1)[1].strip() for t in parsed.text if t.startswith("Organisation:")), None)
    if shown is None or _key(shown) != _key(org):
        raise Rejected("wrong-organisation", found=shown)
    pager = next(filter(None, (PAGER.search(t) for t in parsed.text)), None)
    if pager is None:
        raise Rejected("page-controls-missing")
    names = [_NAMES.get(_key(h)) for h in parsed.headers]
    if "raw_id" not in names or "title" not in names:
        raise Rejected("columns-unrecognised", headers=parsed.headers)
    rows = [{n: c for n, c in zip(names, r) if n} for r in parsed.rows]
    return {"status": "current", "org": shown, "page": int(pager.group(1)), "pages": int(pager.group(2)), "rows": rows}


def chain_records(records, codes):
    """B05.08 Key each reference by its full coded organisation path; resolve each level on its own code."""
    out, by_ref = {}, {}
    for r in records:
        levels = [{"name": n, "code": c, "resolved": codes.get(c)} for n, c in r["org_path"]]
        resolved = all(l["resolved"] for l in levels)
        issuer = levels[-1]["resolved"] if resolved else None
        anchor = ("issuer", issuer) if issuer else ("path", [c for _, c in r["org_path"]])
        key = scoped_key("cppp-ref", anchor, comparison(r["reference"]))
        row = out.setdefault(key, {"reference": r["reference"], "issuer": issuer, "tender_ids": [],
                                   "paths": [], "unresolved_levels": [l["code"] for l in levels if not l["resolved"]]})
        row["tender_ids"] = sorted(set(row["tender_ids"]) | {r["tender_id"]})
        path = [c for _, c in r["org_path"]]
        if path not in row["paths"]:
            row["paths"].append(path)
        by_ref.setdefault(comparison(r["reference"]), set()).add(key)
    repeated = {ref: sorted(keys) for ref, keys in by_ref.items() if len(keys) > 1}
    for keys in repeated.values():
        for k in keys:
            out[k]["status"] = "separate-until-reconciled"
    for row in out.values():
        row.setdefault("status", "single-chain")
    return {"records": out, "repeated": repeated}


TENDER_ID = re.compile(r"Tender ID\s*:\s*([0-9]{4}_[A-Z]+_[0-9]+_[0-9]+)")


def attach_detail(row, detail):
    """B05.09 Attach detail fields only when the detail body shows the selected listing's tender ID."""
    found = TENDER_ID.findall(detail["body"])
    if len(set(found)) != 1 or found[0] != row["raw_id"]:
        raise Rejected("detail-id-mismatch", listing=row["raw_id"], detail=sorted(set(found)),
                       redirected=detail["final"] != detail["requested"])
    return dict(row, detail_url=detail["final"], **detail["fields"])


SLOTS = ("enquiry", "corrigendum", "award")


def trace_events(tender_id, events):
    """B05.10 Three slots per tender ID, each filled only by an exact-ID event with its own dated citation."""
    seen = {}
    for e in events:
        if not e.get("citation") or not e.get("date"):
            raise Rejected("uncited-event", tender_id=e["tender_id"], kind=e["kind"])
        if e["kind"] not in SLOTS:
            raise Rejected("unknown-event", kind=e["kind"])
        other = seen.setdefault(e["citation"], e["kind"])
        if other != e["kind"]:
            raise Rejected("citation-reused", citation=e["citation"], kinds=sorted({other, e["kind"]}))
    mine = [e for e in events if e["tender_id"] == tender_id]
    slots = {"enquiry": None, "corrigendum": [], "award": None}
    for e in sorted(mine, key=lambda e: (e["date"], e["citation"])):
        cited = {"date": e["date"], "citation": e["citation"]}
        if e["kind"] == "corrigendum":
            slots["corrigendum"].append(cited)
        elif slots[e["kind"]] is None:
            slots[e["kind"]] = cited
        else:
            raise Rejected("second-%s" % e["kind"], tender_id=tender_id)
    titles = {e["title"] for e in mine if e["kind"] == "enquiry"}
    near = [{"tender_id": e["tender_id"], "kind": e["kind"], "reason": "different-tender-id"}
            for e in events if e["tender_id"] != tender_id and e["title"] in titles]
    missing = [k for k in ("enquiry", "award") if slots[k] is None]
    return {"tender_id": tender_id, "slots": slots, "unresolved": missing, "not_linked": near}


def chain_view(records, codes, details, events):
    """B05-2 Repeated references stay separate per organisation chain through detail matching and event slots."""
    chains = chain_records(records, codes)
    out = {}
    for key, rec in sorted(chains["records"].items()):
        row = out.setdefault(key, {"reference": rec["reference"], "issuer": rec["issuer"], "status": rec["status"],
                                   "tenders": {}})
        for tid in rec["tender_ids"]:
            detail = attach_detail({"raw_id": tid}, details[tid])
            row["tenders"][tid] = {"detail_url": detail["detail_url"], "slots": trace_events(tid, events)["slots"]}
    return {"chains": out, "repeated": chains["repeated"]}
