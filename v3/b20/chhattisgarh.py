"""B20 group 4 (Chhattisgarh): access and formats, works schedule, state rosters, municipal reposts, amendment route."""
from html.parser import HTMLParser

from values.fields import normalize
from v3.b20.common import Rejected, comparison, fold

_EXPECTED = {"pdf": "pdf", "xlsx": "ooxml-zip", "xls": "ole2", "zip": "zip"}


class _Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.password, self.headers, self.rows, self._row, self._cell = False, [], 0, None, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "input" and a.get("type") == "password":
            self.password = True
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = [tag, ""]

    def handle_data(self, data):
        if self._cell is not None:
            self._cell[1] += data

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append((self._cell[0], self._cell[1].strip()))
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row and all(k == "th" for k, _ in self._row):
                self.headers = [t for _, t in self._row]
            elif self._row:
                self.rows += 1
            self._row = None


def signature(body):
    if body.startswith(b"%PDF-"):
        return "pdf"
    if body.startswith(b"PK\x03\x04"):
        return "ooxml-zip" if b"[Content_Types].xml" in body else "zip"
    if body.startswith(b"\xd0\xcf\x11\xe0"):
        return "ole2"
    head = body[:2048].decode("utf-8", "replace").lower()
    if "<html" in head or "<form" in head:
        return "html-login" if 'type="password"' in head else "html"
    return "unknown"


def access_formats(pages, files):
    """B20.16 Listing access needs a rendered tender table without a login form; formats need matching file bytes."""
    redirects, evidence = {}, []
    for p in sorted(pages, key=lambda p: p["requested"]):
        redirects[p["requested"]] = p["final"]
        page = _Page(p["body"].decode("utf-8"))
        kind = "login" if page.password else (
            "listing" if any("tender" in h.lower() for h in page.headers) and page.rows else "other")
        evidence.append({"final": p["final"], "kind": kind, "rows": page.rows})
    listing = any(e["kind"] == "listing" for e in evidence)
    seen, formats = {}, {}
    for f in sorted(files, key=lambda f: f["url"]):
        ext = f["url"].rsplit(".", 1)[-1].lower()
        sig = signature(f["body"]) if f["status"] == 200 else "unavailable"
        match = _EXPECTED.get(ext) == sig
        seen[f["url"]] = {"extension": ext, "signature": sig, "match": match}
        if match:
            formats[ext] = "established"
        else:
            formats.setdefault(ext, "not-established")
    return {"redirects": redirects, "pages": evidence,
            "listing_access": "established" if listing else "not-established",
            "files": seen, "formats": dict(sorted(formats.items()))}


def _office(text):
    return frozenset(w for w in fold(text.replace(".", "")).split()
                     if w not in {"executive", "engineer", "office", "of", "the", "b", "r"})


def works_schedule(packages):
    """B20.17 Division, package and value come from the works schedule; the portal summary only confirms or differs."""
    out = {}
    for p in sorted(packages, key=lambda p: p["schedule"]["package"]):
        s, summary = p["schedule"], p["summary"]
        value = normalize(s["value"], "estimate", "en-IN")
        portal_value = normalize(summary["value"], "estimate", "en-IN")
        if value["state"] != "number":
            raise Rejected("unreadable-schedule-value", package=s["package"])
        fields = {"division": _office(s["division"]) == _office(summary["division"]),
                  "package": comparison(s["package"]) == comparison(summary["package"]),
                  "value": value["amount"] == portal_value.get("amount")}
        out[comparison(s["package"])] = {
            "division": s["division"], "value_rupees": value["amount"], "value_raw": s["value"], "page": s["page"],
            "fields": {k: "confirmed" if ok else "portal-differs" for k, ok in fields.items()},
            "portal_value_rupees": portal_value.get("amount")}
    return out


def state_rosters(bodies, as_of, state="CG"):
    """B20.18 Rosters list bodies controlled by the state on dated evidence; a worksite in the state never qualifies."""
    rosters, excluded = {"electricity": [], "mineral": []}, []
    for b in sorted(bodies, key=lambda b: b["id"]):
        ev = b.get("ownership_evidence")
        if not ev or not ev.get("dated") or ev["dated"] > as_of:
            excluded.append({"id": b["id"], "reason": "no-dated-ownership-evidence", "site": b["site_state"]})
        elif b["controller"] != f"state:{state}":
            excluded.append({"id": b["id"], "reason": f'controller-{b["controller"].split(":")[0]}',
                             "site": b["site_state"]})
        else:
            rosters[b["sector"]].append(b["id"])
    return {"state": state, "as_of": as_of, "rosters": rosters, "excluded": excluded}


def link_copies(notices, offices):
    """B20.19 Link copies by reference and signing office; the signer stays buyer and each host-date is one event."""
    tenders = {}
    for n in sorted(notices, key=lambda n: (n["posted"], n["host"])):
        office = fold(n["signing_office"])
        if office not in offices:
            raise Rejected("unknown-signing-office", office=n["signing_office"])
        k = f'{comparison(n["ref"])}|{office}'
        t = tenders.setdefault(k, {"ref": n["ref"], "buyer": offices[office], "publications": []})
        event = {"host": n["host"], "posted": n["posted"]}
        if event not in t["publications"]:
            t["publications"].append(event)
    return tenders


def amendment_route(buyer_board, state_changes, state_invitations, start, end):
    """B20.20 A buyer amendment for a visible invitation that is absent from the state change list is a route gap."""
    listed = {(comparison(c["id"]), comparison(c["invitation"])) for c in state_changes if start <= c["date"] <= end}
    visible = {comparison(i) for i in state_invitations}
    matched, gaps = [], []
    for a in sorted(buyer_board, key=lambda a: a["id"]):
        if not start <= a["date"] <= end:
            continue
        k = (comparison(a["id"]), comparison(a["invitation"]))
        if k in listed:
            matched.append(a["id"])
        else:
            gaps.append({"amendment": a["id"], "invitation": a["invitation"], "date": a["date"],
                         "kind": "state-route-gap" if k[1] in visible else "invitation-missing"})
    return {"window": [start, end], "matched": matched, "gaps": gaps, "state_route_complete": not gaps}


def classify_buyers(tenders, bodies, as_of, state="CG"):
    """B20-4 A tender's buyer level follows its issuer's controller; the worksite is kept separately."""
    roster = state_rosters(bodies, as_of, state)
    by_id = {b["id"]: b for b in bodies}
    out = {}
    for t in sorted(tenders, key=lambda t: t["id"]):
        b = by_id.get(t["issuer"])
        if b is None:
            raise Rejected("unknown-issuer", tender=t["id"])
        level = b["controller"].split(":")[0]
        out[t["id"]] = {"buyer": b["id"], "level": level, "worksite_state": t["worksite_state"],
                        "on_state_roster": b["id"] in roster["rosters"].get(b["sector"], [])}
    return {"tenders": out, "roster": roster["rosters"]}
