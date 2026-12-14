"""GePNIC edition exporter: the L03 tender store as a live edition for the site (L04).

It never opens a socket. Map: id "gepnic-<portal code>-<tenderId>"; buyer and division are the
first and last parts of the organisation chain; source is the portal origin + "/", because GePNIC
has no stable public link to one tender; one lot "notice" has the closing time in IST as its
deadline. State, district and city are never set: an issuer's office is not a worksite.
Select: a row is exported only when it is still listed, not withdrawn, has a title, a buyer and a
closing time, and closes after `now`. Each excluded row is counted under its first reason.
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
import re

IST = timezone(timedelta(hours=5, minutes=30))  # India Standard Time has no DST
BUYER_LIMIT = 256  # buyerNameLimit in lib/catalogue.ts, in UTF-16 code units as JS counts
NOTE = "Portal tender ID {}. Search this ID on the portal; it has no stable public link to one tender."
_ID = re.compile(r"[a-zA-Z0-9._-]{1,128}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_JS_SPACE = ("\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
             "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")  # what JS trim() removes
_WITHDRAWN = re.compile(r"withdraw|cancel", re.I)

# The patterns and fallback of categorize() in scripts/import_archive.py for a row with no tags
# and no category, in the same order: the first match wins. A test keeps the two in step.
LABELS = (
    ("Waste management services", r"\b(?:waste|refuse|garbage|sludge)\b"),
    ("Road works", r"\b(road|blacktopping|metalling)\b"),
    ("Architectural services", r"\b(architect|design|consultancy|consultant)\b"),
    ("Electrical works", r"\b(electrical|transformer|substation|solar|wiring)\b"),
    ("Water systems", r"\b(water|sprinkler|sewerage|pipeline)\b"),
    ("Transport services", r"\b(vehicles?|travel|transport)\b"),
    ("Furniture", r"\b(furniture|chairs?|desks?)\b"),
    ("Technology", r"\b(equipment|software|computers?|desktop|laptop|laser)\b"),
    ("Staffing", r"\b(manpower|staffing|recruitment)\b"),
    ("Building works", r"\b(construction|buildings?|court|school|hostel|boundary|stadium|renovation|sports)\b"),
)
OTHER = "Other procurement"


def categorize(title):
    material = title + " "
    return next((label for label, pattern in LABELS if re.search(pattern, material, re.I)), OTHER)


def _instant(stamp):
    """A store stamp "2026-12-22T03:30:00Z" as an aware UTC datetime, or None."""
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def merged(entry):
    """The listing's (page) fields over the detail's, as gepnic_store.org_of prefers: the page is
    read again every round, the detail only once."""
    fields = entry["fields"]
    return fields.get("detail", {}) | fields.get("page", {})


# L04.01 Map.

def to_tender(code, origin, tender_id, entry):
    """One stored row as a Tender record (lib/catalogue.ts). It never carries a worksite."""
    f = merged(entry)
    title, chain, reference = f["title"], f["org_chain"], f.get("reference") or tender_id
    deadline = _instant(f["closing"]).astimezone(IST).strftime("%Y-%m-%dT%H:%M")
    lot = {"id": "notice", "title": title, "deadline": deadline,
           "timeZone": "IST", "evidence": [], "changes": [], "notes": [NOTE.format(tender_id)],
           "aliases": list(dict.fromkeys((tender_id, reference)))}
    record = {"id": f"gepnic-{code}-{tender_id}", "reference": reference, "title": title, "buyer": chain[0],
              "category": categorize(title), "source": origin + "/",
              "checked": _instant(entry["last_seen"]).isoformat(), "lots": [lot]}
    if len(chain) > 1:
        record["division"] = chain[-1]
    if f.get("published"):
        record["issued"] = _instant(f["published"]).astimezone(IST).date().isoformat()
    return record


def _buyer(value):
    return (isinstance(value, str) and value != "" and value == value.strip(_JS_SPACE) == value.strip()
            and len(value.encode("utf-16-le")) // 2 <= BUYER_LIMIT and not _CONTROL.search(value))


def _row_refusal(record):
    """A mapped row the site would refuse for its id or buyer is refused alone."""
    return "id-invalid" if not _ID.fullmatch(record["id"]) else None if _buyer(record["buyer"]) else "buyer-invalid"


# L04.02 Select.

def exclusion(entry, origin, now):
    """Why a stored row is not exported at `now`, or None. Precision beats recall."""
    f = merged(entry)
    if entry["not_listed_since"] is not None:
        return "absent"
    if any(_WITHDRAWN.search(f.get(key) or "") for key in ("status", "stage")):
        return "withdrawn"
    if (f.get("status") or "Published").strip().casefold() != "published":
        return "not-published"
    if not (f.get("title") or "").strip():
        return "missing-title"
    if not f.get("org_chain"):
        return "missing-buyer"
    if not f.get("closing"):
        return "missing-closing"
    for key in ("closing", "published"):
        if f.get(key) is not None and _instant(f[key]) is None:
            return key + "-invalid"
    if _instant(f["closing"]) <= now:
        return "closed"
    return "no-origin" if origin is None else None


def select(store, origins, now):
    """(records sorted by (deadline, id), {reason: count}) for the rows open at `now`."""
    records, excluded = [], Counter()
    for code in sorted(store):
        for tender_id, entry in sorted(store[code].items()):
            reason = exclusion(entry, origins.get(code), now)
            record = None if reason else to_tender(code, origins[code], tender_id, entry)
            reason = reason or _row_refusal(record)
            if reason:
                excluded[reason] += 1
            else:
                records.append(record)
    records.sort(key=lambda r: (r["lots"][0]["deadline"], r["id"]))
    return records, dict(sorted(excluded.items()))
