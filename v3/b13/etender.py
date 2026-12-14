"""B13 group 2 controls: organisation view, homepage EOI links, GeM joins, referrals and purchasing-office ownership."""
import re

from nic.reader import _prompt  # reuse the repository's session-expiry and access-prompt wording rules
from v3.b13.common import Rejected, fold, host, ref

LISTED = ("listed", "verified-empty")
EMPTY = re.compile(r"\bno (?:records?|organi[sz]ations?|data|tenders?) (?:found|available)\b", re.I)


def read_org_view(page, expected_headers):
    """B13.06 Check the expiry/access message first, then headers; zero counts only with an explicit empty notice."""
    prompt = _prompt([page.get("text", "")])
    if prompt:
        state = "stale-session" if prompt == "stale_session" else "access-limited"
    elif page["status"] != 200:
        state = "http-%d" % page["status"]
    elif page["headers"] != list(expected_headers):
        state = "unexpected-headers"
    else:
        orgs = {}
        for _, name, count in page["rows"]:
            if name in orgs:
                raise Rejected("duplicate-organisation", name=name)
            orgs[name] = int(count)
        if orgs or EMPTY.search(page.get("text", "")):
            return {"state": "listed" if orgs else "verified-empty", "status": page["status"], "count": len(orgs),
                    "organisations": orgs}
        state = "unconfirmed-empty"  # zero rows without the portal's own empty-state notice prove nothing
    return {"state": state, "status": page["status"], "count": None, "organisations": None}


def refresh_organisations(register, view, seen_at):
    """B13-2 Apply a clean view; a stale or unreadable view leaves every active record in place and logs a gap."""
    records = {k: dict(v) for k, v in register["records"].items()}
    gaps = list(register["gaps"])
    if view["state"] not in LISTED:
        gaps.append({"at": seen_at, "reason": view["state"], "kept_active": sorted(
            k for k, v in records.items() if v["state"] == "active")})
        return {"records": records, "gaps": gaps, "applied": False}
    for name, count in view["organisations"].items():
        records[name] = {"state": "active", "tenders": count, "last_seen": seen_at}
    for name, row in records.items():
        if name not in view["organisations"] and row["state"] == "active":
            records[name] = dict(row, state="not-listed", not_listed_since=seen_at)
    return {"records": records, "gaps": gaps, "applied": True}


FIELDS = ("issuer", "scope", "reference")


def _agree(extract, record):
    return {"issuer": fold(extract["issuer"]) == fold(record["issuer"]),
            "scope": fold(extract["scope"]) == fold(record["scope"]),
            "reference": ref(extract["reference"]) == ref(record["reference"])}


def link_homepage_pdfs(links, extracts, records):
    """B13.07 Link a homepage PDF only when issuer, works scope and reference all agree with one official record."""
    out = {}
    for link in sorted(links, key=lambda r: r["id"]):
        extract = extracts.get(link["href"])
        if extract is None:
            out[link["id"]] = {"state": "unread", "pdf": link["href"], "tender_id": None, "mismatch": list(FIELDS)}
            continue
        scored = sorted(((sum(_agree(extract, r).values()), r["tender_id"], r) for r in records),
                        key=lambda t: (-t[0], t[1]))
        full = [r for score, _, r in scored if score == len(FIELDS)]
        if len(full) == 1:
            out[link["id"]] = {"state": "linked", "pdf": link["href"], "tender_id": full[0]["tender_id"],
                               "mismatch": []}
            continue
        best = scored[0][2]
        agree = _agree(extract, best)
        out[link["id"]] = {"state": "held", "pdf": link["href"], "tender_id": None, "closest": best["tender_id"],
                           "mismatch": [f for f in FIELDS if not agree[f]] if not full else ["ambiguous"]}
    return out


def join_gem(docs, records):
    """B13.08 Join a document to GeM on the exact bid ID; organisation and office are checks, not join keys."""
    index = {}
    for record in records:
        index.setdefault(ref(record["bid_id"]), []).append(record)
    out = {}
    for doc in sorted(docs, key=lambda d: d["doc"]):
        hits = index.get(ref(doc["bid_id"]), [])
        if len(hits) != 1:
            out[doc["doc"]] = {"state": "unmatched" if not hits else "ambiguous", "bid_id": ref(doc["bid_id"])}
            continue
        record = hits[0]
        checks = {}
        for field in ("organisation", "office"):
            mine = (doc.get(field) or "").strip()
            checks[field] = ("missing-in-document" if not mine else
                             "confirmed" if fold(mine) == fold(record[field]) else "conflict")
        out[doc["doc"]] = {"state": "held" if "conflict" in checks.values() else "matched",
                           "bid_id": record["bid_id"], "checks": checks, "office": record["office"]}
    return out


URL = re.compile(r"https?://[^\s,;]+")


def route_referral(item, issuers):
    """B13.09 Route a referred notice by its signed issuer and submission platform; the hosting page is context only."""
    doc = item["document"]
    found = URL.findall(doc["submission"])
    platform = host(found[0].rstrip(".")) if found else None
    kind = issuers.get(doc["issuer_code"])
    scope = {"up-state": "up-state-buyer", "central-psu": "central-buyer"}.get(kind, "unresolved-issuer")
    return {"id": item["id"], "issuer": doc["issuer_code"], "issuer_kind": kind, "platform": platform,
            "scope": scope if platform else "unresolved-platform", "referring_page": item["referring_page"],
            "referring_host": host(item["referring_page"])}


def ownership(listings, roster):
    """B13.10 Take ownership from the dated purchasing-office roster; delivery district is stored but never decides."""
    rows = {}
    for item in sorted(listings, key=lambda r: r["id"]):
        office = roster["offices"].get(item["office"])
        rows[item["id"]] = {"source": item["source"], "office": item["office"],
                            "owner": office["owner"] if office else "unresolved",
                            "citation": roster["edition"] if office else None, "delivery_district": item["delivery"]}
    by_owner = {}
    for key, row in rows.items():
        by_owner.setdefault(row["owner"], []).append(key)
    return {"rows": rows, "by_owner": by_owner}
