"""R34 Group 1 (experience): similar-work definition, counts, per-work minima, lookback anchor and OR paths.

`probe` evaluates a parsed rule against synthetic work records to test the rule's structure; it is an
internal fidelity check and is never rendered on a contractor card.
"""
from datetime import date
from decimal import Decimal
import re

from v3.r34.core import COUNT, MONEY, Rejected, amount, number, terms

DEFINITION = re.compile(r"[‘'\"“]similar works?[’'\"”]\s+means\s+(?P<body>.+)", re.I)
EXCLUDE = re.compile(r"\b(?:excluding|except|other than|but not including)\b", re.I)
PROVISO = re.compile(r"\bprovided that\b", re.I)
SHARED = re.compile(r"\bshall have (?P<verb>completed|executed)\b", re.I)
BRANCH = re.compile(rf"(?P<count>{COUNT})\s+(?:(?P<adj>completed|ongoing)\s+)?(?P<noun>similar works?|works?|"
                    rf"projects?)\s+(?P<each>each\s+)?of value not less than\s+(?P<token>{MONEY})", re.I)
WINDOW = re.compile(rf"\bin the (?P<years>{COUNT}) years before the date of (?P<anchor>[a-z ]+?)"
                    rf"(?: of the NIT)?(?=[,.])", re.I)
EVENT = re.compile(r"\bNIT (?P<kind>originally published|republished|published) on "
                   r"(?P<d>[0-9]{2})\.(?P<m>[0-9]{2})\.(?P<y>[0-9]{4})", re.I)
ANCHORS = {"original publication": "original_publication", "republication": "republication"}
EVENTS = {"originally published": "original_publication", "republished": "republication"}


def _items(text):
    return [i.strip(" ,.;") for i in re.split(r",|\s+and\s+|\s+or\s+", text) if i.strip(" ,.;")]


def similar_work(packet):
    """R34.01 Full definition span with exclusions and provisos indexed under the defined work type."""
    hits = [n for n in packet.numbers() if DEFINITION.search(packet.text(n))]
    if len(hits) != 1:
        raise Rejected("definition_not_found" if not hits else "ambiguous_definition", clauses=hits)
    n = hits[0]
    body = DEFINITION.search(packet.text(n))["body"]
    main, *provisos = PROVISO.split(body)
    parts = EXCLUDE.split(main, maxsplit=1)
    includes, exclusions = _items(parts[0]), _items(parts[1]) if len(parts) > 1 else []
    return {"id": f"exp.definition:{n}", "criterion": "experience", "work_type": "similar work",
            "includes": includes, "exclusions": exclusions, "provisos": [p.strip(" ,.;") for p in provisos],
            "index": {"similar work": {"includes": includes, "exclusions": exclusions}},
            "source": packet.cite(n, body)}


def title_note(definition, title):
    """R34.01 A project title can only point at the definition; an exclusion it matches always wins."""
    words = terms(title)
    excluded = [e for e in definition["exclusions"] if terms(e) and terms(e) <= words]
    resembles = [i for i in definition["includes"] if terms(i) and terms(i) <= words]
    note = "title_matches_exclusion" if excluded else "title_resembles_definition" if resembles else "no_title_match"
    return {"title": title, "resembles": resembles, "excluded_by": excluded, "note": note}


def branches(text, n):
    """R34.02/03/05 Bind each count to its noun, completion qualifier and per-work minimum, one branch per path."""
    completion = "completed" if SHARED.search(text) else None
    body = re.split(r"\beither\b", text, maxsplit=1, flags=re.I)[-1]
    out = []
    for i, part in enumerate(re.split(r"\s+or\s+", body), 1):
        m = BRANCH.search(part)
        if not m:
            raise Rejected("unparsed_branch", clause=n, branch=i)
        count = number(m["count"])
        scope = "per_work" if m["each"] or count == 1 else (
            "aggregate" if re.search(r"\b(?:aggregate|total|combined)\b", part, re.I) else "unclear")
        out.append({"id": f"P{i}", "count": count, "noun": m["noun"],
                    "completion": (m["adj"] or "").casefold() or completion, "phrase": m[0],
                    "per_work": dict(amount(m["token"]), scope=scope)})
    return out


def experience_rule(packet, n):
    """R34.02/03/05 One experience rule per clause: a shared OR node over its own branches."""
    paths = branches(packet.text(n), n)
    return {"id": f"exp.paths:{n}", "criterion": "experience", "op": "OR" if len(paths) > 1 else "ONE",
            "branches": paths, "source": packet.cite(n)}


def _iso(m):
    return date(int(m["y"]), int(m["m"]), int(m["d"])).isoformat()


def events(packet):
    """R34.04 Dated notice events, each with its own citation."""
    out = {}
    for n in packet.numbers():
        for m in EVENT.finditer(packet.text(n)):
            kind = EVENTS.get(m["kind"].casefold(), "publication")
            out[kind] = {"date": _iso(m), "source": packet.cite(n, m[0])}
    return out


def _years_before(day, years):
    d = date.fromisoformat(day)
    try:
        return d.replace(year=d.year - years).isoformat()
    except ValueError:  # 29 February
        return d.replace(year=d.year - years, day=28).isoformat()


def lookback(packet, n, notice_events):
    """R34.04 Resolve the window from the event the clause names, never from the latest publication."""
    m = WINDOW.search(packet.text(n))
    if not m:
        return {"state": "unknown", "reason": "no_lookback_phrase", "source": packet.cite(n)}
    key = ANCHORS.get(" ".join(m["anchor"].casefold().split()))
    if key is None or key not in notice_events:
        return {"state": "unknown", "reason": "anchor_unresolved", "anchor_phrase": m["anchor"],
                "source": packet.cite(n, m[0])}
    anchor = notice_events[key]
    years = number(m["years"])
    return {"state": "resolved", "years": years, "anchor": key, "anchor_phrase": m["anchor"],
            "start": _years_before(anchor["date"], years), "end": anchor["date"],
            "anchor_source": anchor["source"], "source": packet.cite(n, m[0])}


def _reason(work, branch, definition, window):
    if definition is not None:
        words = terms(work["type"])
        if any(terms(e) <= words for e in definition["exclusions"]):
            return "excluded_type"
        if not any(terms(i) <= words for i in definition["includes"]):
            return "type_not_in_definition"
    if branch["completion"] and work["status"] != branch["completion"]:
        return "completion"
    if window is not None:
        if window["state"] != "resolved" or not work.get("completed_on"):
            return "window_unknown"
        if not window["start"] <= work["completed_on"] <= window["end"]:
            return "outside_window"
    if branch["per_work"]["scope"] != "per_work":
        return "scope_unclear"
    if Decimal(amount(work["value"])["decimal"]) < Decimal(branch["per_work"]["decimal"]):
        return "below_per_work_minimum"
    return None


def probe(rule, works, definition=None, window=None):
    """R34.02-05 Evaluate every branch on its own: each contract is compared separately and never pooled."""
    branches = {}
    for branch in rule["branches"]:
        counted, excluded = [], {}
        for work in works:
            reason = _reason(work, branch, definition, window)
            if reason:
                excluded[work["id"]] = reason
            else:
                counted.append(work["id"])
        branches[branch["id"]] = {"counted": counted, "excluded": excluded, "required": branch["count"],
                                  "reached": len(counted) >= branch["count"]}
    return {"rule": rule["id"], "branches": branches,
            "paths_reached": [b for b, r in branches.items() if r["reached"]]}
