"""B16 group 5 controls: department coverage, municipal pagination, rural aliases, file history and exceptions."""
from difflib import SequenceMatcher
from pathlib import Path

from v3.b16.common import Ledger, Rejected, after_days, fold, host, sha

BLOCKING = ("portal-register", "blocked-route", "local-count")
ALIAS_RATIO = 0.8  # B16.23 a label counts as an alias only when it is a close spelling of the destination district


def coverage(heading_texts, checks, routes, events):
    """B16.21 Left join checks onto every heading; a missing route or event is an explicit unobserved state."""
    known = set(heading_texts)
    cells = {h: {r: {e: "unobserved" for e in events} for r in routes} for h in heading_texts}
    for row in checks:
        if row["heading"] not in known:
            raise Rejected("check-without-heading", heading=row["heading"])
        cells[row["heading"]][row["route"]][row["event"]] = row["state"]
    rows = []
    for pos, heading in enumerate(heading_texts, 1):
        states = sorted({s for route in cells[heading].values() for s in route.values()})
        rows.append({"pos": pos, "heading": heading, "routes": cells[heading],
                     "summary": "observed" if "observed" in states else "no-observations",
                     "flags": [s for s in states if s in ("inaccessible", "inactive", "unresolved")]})
    return {"count": len(rows), "rows": rows,
            "unobserved_headings": [r["heading"] for r in rows if r["summary"] == "no-observations"]}


def reconcile_pages(pages):
    """B16.22 Check page numbering and stated totals, then group rows by district, local name and class."""
    numbers = [p["page"] for p in pages]
    of = {p["of"] for p in pages}
    stated = {p["stated_total"] for p in pages}
    rows = [dict(r, page=p["page"]) for p in pages for r in p["rows"]]
    keys, repeated, names = {}, [], {}
    for row in rows:
        key = (row["district"], fold(row["name"]), row["class"])
        if key in keys:
            repeated.append({"key": list(key), "pages": [keys[key], row["page"]]})
            continue
        keys[key] = row["page"]
        names.setdefault(fold(row["name"]), set()).add(row["district"])
    problems = []
    if len(of) != 1 or numbers != list(range(1, next(iter(of)) + 1)):
        problems.append("page-sequence")
    if len(stated) != 1 or next(iter(stated)) != len(rows):
        problems.append("stated-total")
    if repeated:
        problems.append("repeated-rows")
    return {"pages": len(pages), "rows": len(rows), "stated": sorted(stated), "distinct": len(keys),
            "repeated": repeated, "state": "reconciled" if not problems else "mismatch", "problems": problems,
            "shared_names": {n: sorted(d) for n, d in sorted(names.items()) if len(d) > 1}}


def check_rural_links(links, districts, lower_tier):
    """B16.23 Verify each rural link label against its destination's district code; lower tiers are separate checks."""
    by_code = {d["code"]: d["name"] for d in districts}
    by_name = {fold(d["name"]): d["name"] for d in districts}
    out, aliases = {}, {}
    for link in links:
        label = link["label"].replace("Zilla Parishad", "").strip()
        dest = link.get("destination")
        district = by_code.get(dest["district_code"]) if dest else None
        named = by_name.get(fold(label))
        if dest is None:
            verdict = "unverified"
        elif district is None or (named and named != district):
            verdict = "mismatch"
        elif named == district:
            verdict = "verified"
        elif SequenceMatcher(None, fold(label), fold(district)).ratio() >= ALIAS_RATIO:
            verdict = "verified-alias"
            aliases.setdefault(district, []).append(label)
        else:
            verdict = "label-unmatched-review"
        out[district or label] = {"label": link["label"], "destination": dest, "verdict": verdict}
    tiers = {}
    for name in sorted(out):
        got = lower_tier.get(name, {})
        tiers[name] = {t: "present" if got.get(t) else "unresolved" for t in ("panchayat_samiti", "villages")}
    return {"links": out, "aliases": aliases, "lower_tier": tiers,
            "unresolved_lower_tier": sum(v == "unresolved" for t in tiers.values() for v in t.values()),
            "verdicts": {v: sum(1 for x in out.values() if x["verdict"] == v)
                         for v in sorted({x["verdict"] for x in out.values()})}}


class NoticeHistory:
    """B16.24 File versions by notice and URL in append-only ledgers; each confirmed revision alerts once."""

    def __init__(self, folder, permitted_hosts):
        folder = Path(folder)
        self.versions = Ledger(folder / "versions.jsonl")
        self.reviews = Ledger(folder / "reviews.jsonl")
        self.alerts = Ledger(folder / "alerts.jsonl")
        self.permitted = set(permitted_hosts)

    def _versions(self, notice, url):
        return [r["record"] for r in self.versions.rows()
                if r["record"]["notice"] == notice and r["record"]["url"] == url]

    def observe(self, files):
        out = {"new": [], "revised": [], "unchanged": [], "skipped": [], "alerts": 0}
        for item in files:
            if host(item["url"]) not in self.permitted:
                out["skipped"].append({"url": item["url"], "reason": "not-permitted"})
                continue
            digest_ = sha(item["data"])
            versions = self._versions(item["notice"], item["url"])
            if versions and versions[-1]["sha"] == digest_:
                out["unchanged"].append(item["url"])
                continue
            number = len(versions) + 1
            record = {"notice": item["notice"], "url": item["url"], "sha": digest_, "version": number,
                      "state": "first-seen" if number == 1 else "pending-review"}
            self.versions.put("%s|%s|v%d" % (item["notice"], item["url"], number), record)
            if number == 1:
                out["new"].append(item["url"])
                if self.alerts.put("new|%s|%s" % (item["notice"], item["url"]), record) == "written":
                    out["alerts"] += 1
            else:
                out["revised"].append({"url": item["url"], "version": number, "state": "pending-review"})
        return out

    def confirm(self, notice, url, version, reviewer_role):
        """Record a review of one version; the revision alert is written once."""
        match = [v for v in self._versions(notice, url) if v["version"] == version]
        if not match or version < 2:
            raise Rejected("no-reviewable-version", notice=notice, url=url, version=version)
        key = "%s|%s|v%d" % (notice, url, version)
        self.reviews.put(key, {"by": reviewer_role, "sha": match[0]["sha"]})
        return self.alerts.put("revision|" + key, dict(match[0], state="confirmed-revision"))

    def queue(self):
        done = {r["key"] for r in self.reviews.rows()}
        return [{"notice": v["notice"], "url": v["url"], "version": v["version"]}
                for v in (r["record"] for r in self.versions.rows())
                if v["version"] > 1 and "%s|%s|v%d" % (v["notice"], v["url"], v["version"]) not in done]


def exceptions(items, today, days=14):
    """B16.25 Every exception carries evidence, an owner role and a retest date; open items stay flagged."""
    out = []
    for item in sorted(items, key=lambda i: i["id"]):
        if not item.get("evidence") or not item.get("owner"):
            raise Rejected("exception-incomplete", id=item["id"])
        out.append({"id": item["id"], "kind": item["kind"], "evidence": item["evidence"], "owner": item["owner"],
                    "retest": item.get("retest") or after_days(today, days), "open": item.get("open", True),
                    "resolution": item.get("resolution"), "detail": item.get("detail")})
    return {"items": out, "open": [i["id"] for i in out if i["open"]]}


def resolve(register, item_id, evidence):
    """B16.25 Close one exception only with its own resolution evidence."""
    if not evidence:
        raise Rejected("resolution-without-evidence", id=item_id)
    items = [dict(i, open=False, resolution=evidence) if i["id"] == item_id else dict(i) for i in register["items"]]
    if items == register["items"]:
        raise Rejected("unknown-exception", id=item_id)
    return {"items": items, "open": [i["id"] for i in items if i["open"]]}


def completeness_claim(register, scope="statewide", kinds=BLOCKING):
    """B16.25 Withhold the claim while any portal register, blocked route or local count item stays open."""
    blocking = sorted({i["kind"] for i in register["items"] if i["open"] and i["kind"] in kinds})
    return {"scope": scope, "claim": "withheld" if blocking else "allowed", "blocking": blocking,
            "open": [i["id"] for i in register["items"] if i["open"] and i["kind"] in kinds]}


def local_count_items(registers_cmp, pages_cmp, rural_cmp, owner, evidence):
    """B16-5 Turn unexplained local totals into owned exception items."""
    items = []
    for name in registers_cmp["flags"]:
        entry = registers_cmp[name]
        items.append({"id": "EX-COUNT-%s" % name.upper(), "kind": "local-count", "owner": owner, "evidence": evidence,
                      "detail": "register %d vs overview %s" % (entry["register"], entry["stated"])})
    if pages_cmp["state"] != "reconciled":
        items.append({"id": "EX-COUNT-MUNICIPAL-PAGES", "kind": "local-count", "owner": owner, "evidence": evidence,
                      "detail": ",".join(pages_cmp["problems"])})
    if rural_cmp["unresolved_lower_tier"]:
        items.append({"id": "EX-COUNT-LOWER-TIER", "kind": "local-count", "owner": owner, "evidence": evidence,
                      "detail": "%d lower-tier registers unresolved" % rural_cmp["unresolved_lower_tier"]})
    return items
