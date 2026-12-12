"""Validate work locations in trusted offline extracts at the register observation.

The directory checks the supplied place names, never the geographic scope of a
buyer's remit. An observation identifies what a register reported on that day.
It does not project present administrative boundaries back to the issue date.
"""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if not __package__:  # Also support python3 scripts/import_archive.py from outside the project.
    sys.path.insert(0, str(ROOT))

from geo import Directory
from geo.directory import normalized

if __package__:
    from . import district_phrases
else:
    import district_phrases


DIRECTORY = Directory(json.loads((ROOT / "geo/data/directory.json").read_text(encoding="utf-8")))
IST = timezone(timedelta(hours=5, minutes=30))
DIGEST = re.compile(r"[a-f0-9]{64}")
DISTRICT = r"(?:district|distt?\.?|जिला|ज़िला)"
SEPARATOR = r"[\s:.,–-]+"
REVIEW = "Work location withheld. The register evidence needs review."
CONFLICT = "District withheld. The work description and the recorded district do not agree."
UNMAPPED = "District withheld. The directory has no unique verified match in the reported state or territory."


def _text(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def _place(name, day, parent=None):
    """Only one verified match at the requested level is safe to publish."""
    if not _text(name):
        return None
    matches = DIRECTORY.search(name, day, parent=parent)
    levels = ("district",) if parent else ("state", "ut")
    matches = [m for m in matches if m["kind"] in levels]
    return matches[0] if len(matches) == 1 and matches[0]["verified"] else None


def _same_place(match, name, day, parent=None):
    other = _place(name, day, parent)
    return other is not None and other["key"] == match["key"]


def _observation(tender, row):
    stamp = tender.get("checked")
    digest = row.get("source_body_sha256")
    source = tender.get("source")
    ref = tender.get("reference")
    if not (source and ref and stamp and row.get("source_url") == source
            and row.get("observed_at") == stamp and row.get("reference") == ref
            and _text(row.get("title")) == tender.get("title")
            and isinstance(digest, str) and DIGEST.fullmatch(digest)):
        return None
    receipts = row.get("listing_evidence")
    if not isinstance(receipts, list) or not any(
        isinstance(r, dict) and r.get("url") == source and r.get("sha256") == digest
        and r.get("fetched_at") == stamp for r in receipts
    ):
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return moment.astimezone(IST).date().isoformat() if moment.tzinfo else None


def _document_district(tender, row, evidence, district):
    """The work table can be the only source of a district, even on a register."""
    url, _, page = _text(evidence.get("url")).partition("#page=")
    basis = _text(evidence.get("basis"))
    if not (district and re.fullmatch(r"[1-9]\d*", page) and basis.startswith("Work table ")
            and evidence.get("quote") == district
            and any(d["url"] == url for d in tender["lots"][0]["evidence"])):
        return False
    return any(
        fact.get("url") == url and str(fact.get("physical_page")) == page
        and fact.get("district") == district and fact.get("location_note") == basis
        and fact.get("reference") == tender["reference"] and doc.get("url") == url
        and DIGEST.fullmatch(_text(doc.get("sha256"))) and doc["sha256"] == fact.get("sha256")
        for fact in row.get("verified_page_facts", []) for doc in row.get("documents", [])
    )


def _matches_work_field(site, tender, evidence):
    if not isinstance(site, dict) or site.get("role", "worksite") != "worksite":
        return False
    quote = _text(site.get("quote"))
    if not quote or site.get("url") != tender["source"] or evidence.get("url") != tender["source"]:
        return False
    # One adapter summarizes the subject. Another retains the complete printed title.
    # Both explicitly distinguish the work location from the source jurisdiction.
    if site.get("basis") == "Published work subject, named site or district":
        return (site.get("row_reference") == evidence.get("row_reference") == tender["reference"]
                and _text(evidence.get("basis")).startswith("Explicit location in official work subject"))
    return (site.get("basis") == "Explicit place in official work description"
            and site == evidence and quote in tender["title"])


def _explicit_district(quote, name):
    """Require the district marker and complete place name for partial claims."""
    label = re.escape(normalized(name))
    return re.fullmatch(
        rf"(?:{label}{SEPARATOR}{DISTRICT}|{DISTRICT}{SEPARATOR}{label})",
        normalized(quote),
    )


def _conflicts(title, district, day, state_key):
    # A substring such as 'West Khasi Hills' can be part of a different district.
    # Reading the title may veto a match, never supply a worksite.
    name = normalized(district)
    for match in re.finditer(rf"([\w -]+?){SEPARATOR}{DISTRICT}\b", normalized(title)):
        phrase = match[1].strip()
        if not phrase.endswith(" " + name):
            continue
        words = phrase.split()
        for start in range(len(words) - len(name.split())):
            larger = _place(" ".join(words[start:]), day, state_key)
            if larger and normalized(larger["label"]) != name:
                return True
    return False


def _contradicts_single_site(title, place, day):
    """A unique, contrary work clause can block one supplied district.

    A reference to another district on a multi-site notice is not enough.
    Keep both original fields in the source extract for human review.
    """
    if len(district_phrases.DISTRICT.findall(title)) != 1:
        return False
    candidate = next(district_phrases.candidates(title, DIRECTORY, day), None)
    if not candidate or candidate["nameCollision"] or candidate["options"][0]["key"] == place["key"]:
        return False
    return not any(
        re.search(rf"(?<!\w){re.escape(normalized(name))}(?!\w)", normalized(title))
        for name in [place["label"], *place["aliases"]]
    )


def _resolve(tender, row, supplied):
    day = _observation(tender, row)
    state = day and _place(supplied.get("state"), day)
    evidence = row.get("geo_evidence")
    if (not state or not isinstance(evidence, dict)
            or row.get("geography_evidence", evidence) != evidence
            or evidence.get("role", "worksite") != "worksite"):
        return {}, REVIEW

    district, city = supplied.get("district"), supplied.get("city")
    state_only = {"state": state["label"]}
    sites = row.get("work_locations")
    if not sites:
        match = _place(district, day, state["key"])
        if match and _document_district(tender, row, evidence, district):
            if _contradicts_single_site(tender["title"], match, day):
                return state_only, CONFLICT
            return dict(state_only, district=district), "The issuer’s work table specifies the district."
        return {}, REVIEW
    if not isinstance(sites, list) or not all(_matches_work_field(s, tender, evidence) for s in sites):
        return {}, REVIEW
    if " / ".join(_text(s.get("quote")) for s in sites) != evidence.get("quote"):
        return {}, REVIEW
    if any(not _same_place(state, s.get("state"), day) for s in sites):
        return {}, REVIEW

    confirmed = set()
    for site in sites:
        name, quote = _text(site.get("district")), site["quote"]
        if not name:
            if district:
                return state_only, CONFLICT
            continue
        if (not re.search(rf"(?<!\w){re.escape(normalized(name))}(?!\w)", normalized(quote))
                or _conflicts(tender["title"], name, day, state["key"])):
            return state_only, CONFLICT
        match = _place(name, day, state["key"])
        if not match:
            return state_only, UNMAPPED
        if len(sites) == 1 and _contradicts_single_site(tender["title"], match, day):
            return state_only, CONFLICT
        if district:
            if not _same_place(match, district, day, state["key"]):
                return state_only, CONFLICT
        elif _explicit_district(quote, name):
            confirmed.add(match["label"])

    if district:
        # Keep the register's own spelling on a single supported site.
        state_only["district"] = district
    if city and all(s.get("city") == city and city in s["quote"] for s in sites):
        state_only["city"] = city
    if confirmed:
        names = sorted(confirmed)
        state_only["workDistricts"] = names
        return state_only, (
            f"The register names work in {', '.join(names)}. "
            "Other sites may be involved. Check the notice for the scope of each work."
        )
    return state_only, "The register gives the work location. Other sites may be involved."


def enrich(tender, row=None):
    """Amend only imported notice-level records. Never assign one site to all lots."""
    lots = tender.get("lots", [])
    if row is None or len(lots) != 1 or lots[0].get("id") != "notice":
        return tender
    lot = lots[0]
    fields = ("state", "district", "city", "workDistricts")
    supplied = {k: lot[k] for k in fields if k in lot}
    if not supplied:
        return tender
    resolved, note = _resolve(tender, row, supplied)
    for field in fields:
        lot.pop(field, None)
    lot.update(resolved)
    if note not in lot["notes"]:
        lot["notes"].append(note)
    return tender
