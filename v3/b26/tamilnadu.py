"""B26 group 1 (Tamil Nadu): enterprise coverage, highway chainage, sector buyers, district copies, Tamil amendments."""
import re

from v3.b26.common import Rejected, crore, digest, fold, fold_digits, ref_key, scoped_key


# ---------------------------------------------------------------- B26.01
def name_index(roster):
    """B26.01 Map each folded legal name to exactly one roster ID."""
    index = {}
    for entity_id, entity in sorted(roster.items()):
        name = fold(entity["legal_name"])
        if name in index:
            raise Rejected("legal-name-shared", ids=sorted([index[name], entity_id]))
        index[name] = entity_id
    return index


def coverage(observations, roster):
    """B26.01 Credit each observation only to the entity named on the bid; a department never covers its enterprises."""
    index = name_index(roster)
    seen = {entity_id: [] for entity_id in roster}
    unmatched = []
    for obs in sorted(observations, key=lambda o: o["id"]):
        entity_id = index.get(fold(obs["named_on_bid"]))
        if entity_id is None:
            unmatched.append(obs["id"])
        else:
            seen[entity_id].append(obs["id"])
    rows = {}
    for entity_id, entity in sorted(roster.items()):
        rows[entity_id] = {"kind": entity["kind"], "parent": entity["parent"], "postings": seen[entity_id],
                           "status": "covered" if seen[entity_id] else "no-own-posting"}
    return {"entities": rows, "unmatched": unmatched,
            "gaps": sorted(e for e, r in rows.items() if r["status"] != "covered")}


# ---------------------------------------------------------------- B26.02
CHAINAGE = re.compile(r"Km\s*(\d{1,4})\s*/\s*(\d{3})")


def chainage_m(text):
    """B26.02 Read a printed `Km 12/400` marker as metres; any other unit is refused."""
    match = CHAINAGE.fullmatch(fold_digits(text).strip())
    if not match:
        raise Rejected("chainage-unreadable", marker=text)
    return int(match.group(1)) * 1000 + int(match.group(2))


def read_highway(doc, districts):
    """B26.02 Keep the division and printed chainage per row; attach every district the span crosses."""
    if not doc.get("division"):
        raise Rejected("division-missing", ref=doc["ref"])
    rows = []
    for number, row in enumerate(doc["schedule"], 1):
        start, end = chainage_m(row["from"]), chainage_m(row["to"])
        if end <= start:
            raise Rejected("chainage-reversed", ref=doc["ref"], row=number)
        crossed = [d["district"] for d in districts if d["from_m"] < end and start < d["to_m"]]
        if not crossed or start < districts[0]["from_m"] or end > districts[-1]["to_m"]:
            raise Rejected("chainage-off-route", ref=doc["ref"], row=number)
        rows.append({"row": number, "item": row["item"], "printed": [row["from"], row["to"]], "unit": "km/m",
                     "from_m": start, "to_m": end, "length_m": end - start, "districts": crossed})
    return {"ref": ref_key(doc["ref"]), "division": doc["division"], "route_id": doc["route_id"], "rows": rows,
            "locations": sorted({d for r in rows for d in r["districts"]})}


# ---------------------------------------------------------------- B26.03
def sector_buyers(notices):
    """B26.03 One buyer per legal name on the bid; publishers are recorded once and never become buyers."""
    buyers, publishers = {}, {}
    for notice in sorted(notices, key=lambda n: n["id"]):
        if not notice.get("legal_name"):
            raise Rejected("legal-name-missing", notice=notice["id"])
        buyer_id = scoped_key("B26-TNBUYER", fold(notice["legal_name"]))[:28]
        entry = buyers.setdefault(buyer_id, {"legal_name": notice["legal_name"], "sectors": [], "notices": []})
        entry["sectors"] = sorted(set(entry["sectors"]) | {notice["sector"]})
        entry["notices"].append(notice["id"])
        publishers.setdefault(notice["publisher"], []).append(notice["id"])
    return {"buyers": buyers, "buyer_count": len(buyers),
            "publishers": [{"url": u, "notices": n} for u, n in sorted(publishers.items())]}


# ---------------------------------------------------------------- B26.04
def match_key(reference, issued_on, lot):
    """B26.04 Opportunity key from the board reference, issue date and lot."""
    return scoped_key("B26-TNOPP", ref_key(reference), issued_on, fold(lot))


def board_opportunities(notices):
    """B26.04 Seed one opportunity per Chennai board notice."""
    out = {}
    for n in notices:
        out[match_key(n["board_ref"], n["issued_on"], n["lot"])] = {
            "board_ref": n["board_ref"], "issued_on": n["issued_on"], "lot": n["lot"], "title": n["title"],
            "sources": [{"url": n["source"], "printed_ref": n["board_ref"], "role": "board"}]}
    return out


def add_district_copy(opportunities, copy):
    """B26.04 A district copy joins only when its cited board reference, issue date and lot all match."""
    key = match_key(copy["cites"], copy["issued_on"], copy["lot"])
    if key not in opportunities:
        raise Rejected("copy-does-not-match-board", cites=copy["cites"], issued_on=copy["issued_on"])
    out = {k: dict(v, sources=list(v["sources"])) for k, v in opportunities.items()}
    target = out[key]
    if not any(s["url"] == copy["source"] for s in target["sources"]):
        target["sources"].append({"url": copy["source"], "printed_ref": copy["file_no"], "role": "district-copy"})
    return out


def opportunity_view(opportunities):
    """B26.04 Count and list the held opportunities in board-reference order."""
    return {"count": len(opportunities),
            "rows": [dict(v, key=k) for k, v in sorted(opportunities.items(), key=lambda kv: kv[1]["board_ref"])]}


# ---------------------------------------------------------------- B26.05
TURNOVER = {"en": r"Rs\.?", "ta": r"ரூ\.?"}


def align(clauses):
    """B26.05 Pair Tamil and English clauses by section ID; a section lacking either language is refused."""
    sections = {}
    for clause in clauses:
        sections.setdefault(clause["section"], {})[clause["lang"]] = clause
    for section, langs in sorted(sections.items()):
        if set(langs) != {"en", "ta"}:
            raise Rejected("unaligned-section", section=section, langs=sorted(langs))
    return sections


def apply_corrigendum(clauses, corrigendum):
    """B26.05 A Tamil eligibility change supersedes both language versions of the section; every version is kept."""
    sections = align(clauses)
    section = sections.get(corrigendum["section"])
    if section is None:
        raise Rejected("section-unknown", section=corrigendum["section"])
    marker = TURNOVER[corrigendum["lang"]]
    before = {lang: crore(c["text"], TURNOVER[lang]) for lang, c in section.items()}
    if before["en"] != before["ta"]:
        raise Rejected("language-versions-disagree", section=corrigendum["section"])
    after = crore(corrigendum["text"], marker)
    history = [{"version": c["version"], "lang": c["lang"], "section": c["section"], "text": c["text"],
                "digest": digest(c["text"])} for c in sorted(clauses, key=lambda c: (c["section"], c["lang"]))]
    current = {s: {"version": langs["en"]["version"], "lang": "en", "turnover": crore(langs["en"]["text"], TURNOVER["en"])}
               for s, langs in sorted(sections.items())}
    if fold(corrigendum["text"]) == fold(section[corrigendum["lang"]]["text"]):
        return {"outcome": "no-material-change", "section": corrigendum["section"], "current": current,
                "history": history, "superseded": {}}
    version = "%s-%s-v2" % (corrigendum["lang"].upper(), corrigendum["section"])
    history.append({"version": version, "lang": corrigendum["lang"], "section": corrigendum["section"],
                    "text": corrigendum["text"], "digest": digest(corrigendum["text"]), "source": corrigendum["id"],
                    "issued_on": corrigendum["issued_on"],
                    "supersedes": sorted(c["version"] for c in section.values())})
    current[corrigendum["section"]] = {"version": version, "lang": corrigendum["lang"], "turnover": after}
    return {"outcome": "eligibility-amended", "section": corrigendum["section"], "current": current,
            "history": history,
            "superseded": {c["version"]: version for c in sorted(section.values(), key=lambda c: c["lang"])}}


# ---------------------------------------------------------------- B26-1
def credit_posting(observation, claimed, roster):
    """B26-1 A posting may be credited only to the entity printed on it, never to its parent or child."""
    named = name_index(roster).get(fold(observation["named_on_bid"]))
    if named != claimed:
        raise Rejected("entity-not-interchangeable", observation=observation["id"], named=named, claimed=claimed)
    return {"observation": observation["id"], "entity": claimed}


def group_check(observations, roster, notices):
    """B26-1 Enterprises and their supervising departments keep separate coverage, buyer identity and credit."""
    cov = coverage(observations, roster)
    buyers = sector_buyers(notices)
    names = {e["legal_name"] for e in buyers["buyers"].values()}
    pairs, refused = [], []
    for entity_id, entity in sorted(roster.items()):
        if entity["kind"] != "enterprise" or entity["parent"] not in roster:
            continue
        parent = entity["parent"]
        pairs.append({"enterprise": entity_id, "department": parent,
                      "enterprise_status": cov["entities"][entity_id]["status"],
                      "department_status": cov["entities"][parent]["status"],
                      "department_is_buyer": roster[parent]["legal_name"] in names})
        for obs in observations:
            if obs["id"] in cov["entities"][parent]["postings"]:
                try:
                    credit_posting(obs, entity_id, roster)
                except Rejected as err:
                    refused.append({"observation": obs["id"], "claimed": entity_id, "reason": err.reason})
    return {"coverage": cov, "buyer_count": buyers["buyer_count"], "publishers": buyers["publishers"],
            "pairs": pairs, "refused_substitutions": refused}
