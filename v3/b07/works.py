"""B07 group 3 controls: civil work sections, signalling packages, station sequences, cross-state spans, deadlines."""
import re

from v3.b07.common import Rejected, comparison, local

_SECTION = re.compile(r"([A-Z][A-Za-z. ]*?)\s*[–-]\s*([A-Z][A-Za-z. ]*?) section")
_KM = re.compile(r"Km (\d+/\d+)")
_WHEN = re.compile(r"(\d{2}:\d{2}) hrs on (\d{2}\.\d{2}\.\d{4})")
_SUBMIT = re.compile(r"\b(submission|closing|receipt)\b", re.I)
_OPEN = re.compile(r"\bopen(ed|ing)?\b", re.I)


def _section(text):
    s, km = _SECTION.search(text), _KM.findall(text)
    return ([s.group(1).strip(), s.group(2).strip()] if s else None), (km[:2] if len(km) >= 2 else None)


def civil_location(notice):
    """B07.11 Location is the stated work section and kilometre limits; the advertising office city is only an attribute."""
    found = {}
    for c in notice["clauses"]:
        section, km = _section(c["text"])
        if section and km:
            found[c["id"]] = (section, km, c["text"].lower().startswith("location of work"))
    stated = {(tuple(s), tuple(k)) for s, k, _ in found.values()}
    if len(stated) > 1:
        raise Rejected("location-conflict", ref=notice["ref"], clauses=sorted(found))
    office = notice["advertising_office"]
    out = {"ref": comparison(notice["ref"]), "advertised_by": office["name"], "advertised_city": office["city"]}
    if not stated:
        out.update(section=None, km=None, cited=None, location=None, reason="work-section-not-stated")
        return out
    (section, km), = stated
    cited = sorted(cid for cid, v in found.items() if v[2]) or sorted(found)
    out.update(section=list(section), km=list(km), cited=cited[0],
               location="%s-%s Km %s to Km %s" % (section[0], section[1], km[0], km[1]), reason=None)
    return out


def signalling_packages(packages):
    """B07.12 Signalling and electrical scope is keyed by package code under its corridor; a shared station merges nothing."""
    out, home, by_station = {}, {}, {}
    for p in packages:
        code = p.get("package")
        if not code:
            raise Rejected("unpackaged-item", corridor=p["corridor"])
        if home.setdefault(code, p["corridor"]) != p["corridor"]:
            raise Rejected("package-corridor-conflict", package=code, corridors=sorted([home[code], p["corridor"]]))
        scope, seen = [], set()
        for item in p["items"]:
            if item["item"] in seen:
                raise Rejected("duplicate-item", package=code, item=item["item"])
            seen.add(item["item"])
            scope.append({"item": item["item"], "station": item["station"], "component": item["component"]})
            by_station.setdefault(item["station"], [])
            if code not in by_station[item["station"]]:
                by_station[item["station"]].append(code)
        out.setdefault(p["corridor"], {})[code] = {"kind": p["kind"], "scope": scope}
    return {"corridors": out, "by_station": {s: sorted(v) for s, v in sorted(by_station.items())}}


def station_sections(notice, aliases):
    """B07.13 Ordered station and section mentions keep raw spellings and resolved codes under one tender reference."""
    mentions, sections, unresolved = [], [], []
    for leg_text in notice["stations_text"].split(";"):
        leg, _, chain = leg_text.partition(":")
        names = [n.strip() for n in chain.split(" - ") if n.strip()]
        for raw in names:
            code = aliases.get(raw)
            if code is None:
                unresolved.append(raw)
            mentions.append({"order": len(mentions) + 1, "leg": leg.strip().lower(), "raw": raw, "code": code})
        if len(names) >= 2:
            sections.append({"leg": leg.strip().lower(), "from": aliases.get(names[0]), "to": aliases.get(names[-1]),
                             "raw": [names[0], names[-1]]})
    stations = []
    for m in mentions:
        if m["code"] and m["code"] not in stations:
            stations.append(m["code"])
    return {"ref": comparison(notice["ref"]), "mentions": mentions, "stations": stations, "sections": sections,
            "unresolved": unresolved}


def cross_border(spans, filters):
    """B07.14 Verified spans join every evidenced state; any state filter returns distinct tenders, counted once."""
    index, unverified, tenders = {}, [], set()
    for span in spans:
        tenders.add(span["tender"])
        for s in span["states"]:
            if not s["verified"]:
                unverified.append("%s@%s" % (span["tender"], s["state"]))
                continue
            index.setdefault(s["state"], set()).add(span["tender"])
    results = []
    for states in filters:
        hits = sorted(set().union(*(index.get(s, set()) for s in states)))
        results.append({"states": sorted(states), "tenders": hits, "count": len(hits)})
    return {"index": {k: sorted(v) for k, v in sorted(index.items())}, "national": len(tenders),
            "results": results, "unverified": sorted(unverified)}


def service_deadline(notice):
    """B07.15 The service deadline is the submission clause's exact time in the source zone, never the opening time."""
    submit, opening = [], []
    for c in notice["clauses"]:
        when = _WHEN.search(c["text"])
        if not when:
            continue
        instant = local(when.group(2), when.group(1)).isoformat()
        if _SUBMIT.search(c["text"]):
            submit.append((c["id"], instant))
        elif _OPEN.search(c["text"]):
            opening.append((c["id"], instant))
    if not submit:
        raise Rejected("no-submission-clause", ref=notice["ref"])
    if len({t for _, t in submit}) > 1:
        raise Rejected("conflicting-submission", ref=notice["ref"], clauses=[c for c, _ in submit])
    return {"ref": comparison(notice["ref"]), "zone": notice["zone"], "deadline": submit[0][1],
            "deadline_clause": submit[0][0], "opening": opening[0][1] if opening else None,
            "opening_clause": opening[0][0] if opening else None}


def multi_station(copies, aliases, packages, spans):
    """B07-3 One rail reference with many stations stays one tender whose sites, packages and states hang under it."""
    out = {}
    for copy in copies:
        stations = station_sections(copy, aliases)
        located = civil_location(copy)
        deadline = service_deadline(copy)
        ref = stations["ref"]
        entry = out.setdefault(ref, {"sites": [], "section": located["section"], "km": located["km"],
                                     "deadline": deadline["deadline"], "copies": []})
        if (entry["section"], entry["km"], entry["deadline"]) != (located["section"], located["km"],
                                                                 deadline["deadline"]):
            raise Rejected("copy-conflict", ref=ref, copy=copy["copy"])
        for code in stations["stations"]:
            if code not in entry["sites"]:
                entry["sites"].append(code)
        entry["copies"].append(copy["copy"])
    mapped = signalling_packages(packages)
    spread = cross_border(spans, [["MH"], ["GJ"], ["GJ", "MH"]])
    for ref, entry in out.items():
        entry["packages"] = sorted(code for corridor in mapped["corridors"].values() for code, p in corridor.items()
                                   if {s["station"] for s in p["scope"]} & set(entry["sites"]))
        entry["states"] = sorted(state for state, tenders in spread["index"].items() if ref in tenders)
    return {"tenders": out, "count": len(out), "national": spread["national"], "filters": spread["results"]}
