"""Bihar eproc2 edition exporter: the L06.02 state as a source edition for the site (L06.03).

    python3 -m live.eproc2_export --state-dir S --editions-dir E [--now ISO]

It reads the sealed S/bihar.json that live.eproc2_fetch wrote and never opens a socket. Every row
still open at `now` (default: the current UTC second; --now takes an ISO instant with an offset)
becomes one Tender record shaped like data/sample.json, exactly as gepnic_export.to_tender shapes
one, and the records go to the directory E/bihar/ (created when E exists) as bihar-<16 hex>.json
plus E/bihar/current.json, with the same atomic write, manifest and KEEP pruning as gepnic_export
(live/edition_files.py). live.editions merges that source with others into E.

Map: id "bihar-<currenttenderid>"; reference = the portal reference; the chain of the row's
department (root first) gives buyer = chain[-1] and no division, or, with more than two levels,
buyer = chain[1] and division = chain[-1]; a department that is only the root is its own buyer;
category from gepnic_export.categorize; source is the public listing page, because the portal has
no stable link to one tender; issued is the publish date in IST; checked is the fetch instant; one
lot "notice" with the closing time in IST (timeZone "IST"), no evidence or changes, a note naming
the tender ID and reference, and aliases [ID, reference]. A stored detail (L08.01) adds lot.estimate and its note, and division = the last office when the
office chain has more than two levels and its second office is the buyer. L09.01: a stored detail's
payments add lot.emd (0 included) and one note of the tender and processing fees (with a sentence
when the EMD may be exempted; that sentence alone when no fee is known), and its documents one
note listing each by name, kind and size,
LAST; a document's stored ref is never exported. The notes go: tender ID and reference, estimate,
fees, documents, then (L10.10) the district note. The state is Bihar; a city is never set; a district only as
L10.10 and L10.22 below say.
Select: a row is exported only when it is not cancelled, has the open status (3), has a department
chain, was published by `now`, not after it closes, and closes after `now`. Each excluded row is
counted under its first reason, in that order; rows the fetch already refused are counted as
parse-<reason>. A record the site would refuse for its id or buyer is excluded alone.
Freshness: the edition is refused when the state was fetched after `now` or at least 6 h before it.
current.json carries generated_at = the fetch instant and stale_after = that + 6 h, so a stopped fetcher never leaves a
tender served for longer than six hours after it was last seen on the portal.

Exit codes: 0 written or unchanged; 2 refused with nothing written (E or S missing, no or corrupt
state, stale state, a record failing validate()); 3 I/O error. stdout is one JSON line of counts:
status, exported, excluded (by reason), edition (sha256 or null), changed, and the reasons of a
refusal. It never holds tender text.
"""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

from live import bihar_ulbs
from live import edition_files as files
from live import eproc2 as p
from live import eproc2_fetch as fetch
from live import gepnic_export as ex
from live import gepnic_store as st

# L10.10 District: when the tender's title names exactly one of Bihar's 38 districts, whole words, case
# ignored, lot.district is that district's directory label, with a note that names its basis.
# A title naming none or several falls to the issuing division (the last office of a stored detail's office
# chain with more than one office, else the last name of the department chain when it has more than one
# level, never the root alone); exactly one district there gives the district and its own note; none or
# several give no district. A record without a district is byte-identical to before.
# L10.22 Urban local bodies: when neither of those gives a district and the issuing division is exactly an urban local
# body of Bihar (a nagar nigam / municipal corporation, nagar parishad / municipal council or nagar panchayat, its name
# alone before or after the kind words, from live/bihar_ulbs.py), lot.district is that body's district, with
# DISTRICT_BODY_NOTE. A name two districts share, a longer name, or a division that is not a body gives none, and a record
# without a district is byte-identical to before. Body names and districts: English Wikipedia, "List of urban local
# bodies in Bihar", CC BY-SA 4.0 (credit in live/bihar_ulbs.py and docs/REUSE.md).
# L10.27 One campus: failing all of those, a buyer that is an institution with a single campus in Bihar (CAMPUSES, each
# entry with the public source that places it) gives that campus's district, with DISTRICT_CAMPUS_NOTE. The buyer must
# equal the entry's name word for word (case and punctuation ignored); a body with premises in more than one district is
# never listed (the Vaishali-Patliputra milk union serves two districts: not listed).

SOURCE = "https://eproc2.bihar.gov.in/EPSV2Web/openarea/tenderListingPage.action"
NOTE = ("Bihar eProcurement tender ID {}, reference {}. Open Latest Tenders on the portal and search the "
        "reference; the portal has no stable public link to one tender.")
STATE = "Bihar"  # L10.01: the issuing state, so the site's state filter finds these tenders
ESTIMATE_NOTE = "Estimated value as published on Bihar eProcurement."
FEES_NOTE = "{}, as published on Bihar eProcurement."
EXEMPT_NOTE = " EMD exemption is allowed for eligible bidders; check the NIT."
DOCS_NOTE = ("Documents published with this tender on Bihar eProcurement: {}. Download them from the tender's page on "
             "the portal.")
MIB = 1024 * 1024
PREFIX = "bihar"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)

# L10.10 Districts. Bihar's 38 districts, as geo/data/directory.json lists them at its snapshot: the label,
# then every alias in Latin script. The Devanagari spellings are left out on purpose: the portal publishes
# English titles and office names, and a word boundary is not well defined across Devanagari marks. The live
# job vendors only live/*.py, so this is a copy; a test fails when the directory and this table differ.
DISTRICTS = {
    "Araria": ("Araria",),
    "Arwal": ("Arwal",),
    "Aurangabad": ("Aurangabad",),
    "Banka": ("Banka",),
    "Begusarai": ("Begusarai",),
    "Bhagalpur": ("Bhagalpur",),
    "Bhojpur": ("Bhojpur",),
    "Buxar": ("Buxar",),
    "Darbhanga": ("Darbhanga",),
    "East Champaran": ("East Champaran", "Purbi Champaran"),
    "Gaya": ("Gaya",),
    "Gopalganj": ("Gopalganj",),
    "Jamui": ("Jamui",),
    "Jehanabad": ("Jehanabad", "Jahanabad"),
    "Kaimur": ("Kaimur", "Kaimur (Bhabua)"),
    "Katihar": ("Katihar",),
    "Khagaria": ("Khagaria",),
    "Kishanganj": ("Kishanganj",),
    "Lakhisarai": ("Lakhisarai", "Lakhisaray"),
    "Madhepura": ("Madhepura",),
    "Madhubani": ("Madhubani",),
    "Munger": ("Munger", "Monghyr"),
    "Muzaffarpur": ("Muzaffarpur",),
    "Nalanda": ("Nalanda",),
    "Nawada": ("Nawada",),
    "Patna": ("Patna",),
    "Purnia": ("Purnia", "Purnea"),
    "Rohtas": ("Rohtas",),
    "Saharsa": ("Saharsa",),
    "Samastipur": ("Samastipur",),
    "Saran": ("Saran",),
    "Sheikhpura": ("Sheikhpura",),
    "Sheohar": ("Sheohar", "Shivhar"),
    "Sitamarhi": ("Sitamarhi",),
    "Siwan": ("Siwan",),
    "Supaul": ("Supaul",),
    "Vaishali": ("Vaishali",),
    "West Champaran": ("West Champaran", "Pashchim Champaran", "Paschim Champaran"),
}
DISTRICT_TITLE_NOTE = ex.DISTRICT_TITLE_NOTE  # defined in gepnic_export (L10.18), which this module already imports
DISTRICT_OFFICE_NOTE = ex.DISTRICT_OFFICE_NOTE
DISTRICT_BODY_NOTE = "District {0}: the issuing office {1} is an urban local body in {0} district."
DISTRICT_CAMPUS_NOTE = "District {0}: the issuing body {1} has one campus, in {0} district."
CAMPUSES = {  # L10.27 buyer name -> district of its only campus
    # Ministry of Education, university compendium (Bihar), Indira-Gandhi-Institute-of-Medical-Sciences-Patna.pdf on
    # education.gov.in: "Sheikhpura, Patna 800 014"
    "Indira Gandhi Institute of Medical Sciences": "Patna",
    # https://cnlu.ac.in/ (official site): "Nyaya Nagar, Mithapur, Patna-800001"; the same compendium: Mithapur, Patna
    "Chanakya National Law University": "Patna",
}
_words = ex.words
_TABLE = {_words(spelling): label for label, spellings in DISTRICTS.items() for spelling in spellings}
_CAMPUS = {_words(name): label for name, label in CAMPUSES.items()}


def districts_in(text):
    """The set of district labels any spelling of which occurs in `text` as whole words, case ignored."""
    return ex.names_in(text, _TABLE)


def district_of(title, office, buyer=None):
    """(district, note) or (None, None). The title decides when it names exactly one district; one that
    names several falls to `office`, the issuing division (None when the chain is only the root), which
    decides the same way; failing both, an `office` that is an urban local body (L10.22) gives that body's district;
    failing that, a `buyer` that is exactly a single-campus institution of CAMPUSES (L10.27) gives its campus's district,
    but only when neither the title nor the office names any district."""
    named = districts_in(title)
    if len(named) == 1:
        (label,) = named
        return label, DISTRICT_TITLE_NOTE.format(label)
    if office is not None:
        found = districts_in(office)
        if len(found) == 1:
            (label,) = found
            return label, DISTRICT_OFFICE_NOTE.format(label, office)
        label, _ = bihar_ulbs.district_of_body(office)
        if label is not None:
            return label, DISTRICT_BODY_NOTE.format(label, office)
    if buyer is None or named or (office is not None and districts_in(office)):
        return None, None  # a title or an office that names districts is never overruled
    label = _CAMPUS.get(_words(buyer))
    if label is not None:
        return label, DISTRICT_CAMPUS_NOTE.format(label, buyer)
    return None, None


def valid(record):
    """gepnic_export.valid, which does not know district, plus: a lot's district is one of DISTRICTS and
    only with state Bihar."""
    if not isinstance(record, dict) or not isinstance(record.get("lots"), list):
        return False
    lots = []
    for lot in record["lots"]:
        if isinstance(lot, dict) and "district" in lot:
            if not isinstance(lot["district"], str) or lot["district"] not in DISTRICTS or lot.get("state") != STATE:
                return False
            lot = {k: v for k, v in lot.items() if k != "district"}
        lots.append(lot)
    return ex.valid(record | {"lots": lots})


def render(records):
    """gepnic_export.render with this valid()."""
    if len({r["id"] for r in records}) != len(records) or not all(map(valid, records)):
        raise ex.Refused("record-invalid")
    payload = st.canon(records)
    if len(payload) > ex.LIMIT:
        raise ex.Refused("edition-too-large")
    return payload


def moment(ms):
    """An epoch-millisecond instant as an aware UTC datetime."""
    return EPOCH + timedelta(milliseconds=ms)


# L09.01 Notes.

def indian(amount):
    """A whole number of rupees with Indian digit grouping: 999, 5,000, 1,00,000, 12,34,567."""
    digits = str(amount)
    head, tail = digits[:-3], digits[-3:]
    return ",".join([head[max(0, end - 2):end] for end in range(len(head), 0, -2)][::-1] + [tail])


def fees_note(pay):
    """The one note of the tender and processing fees. A missing fee is left out (a processing fee
    alone starts with a capital); exempt adds EXEMPT_NOTE, which is the whole note when neither fee
    is known. None when there is nothing to say."""
    parts = [f"{label} ₹{indian(pay[key])}" for key, label in (("fee", "tender fee"), ("processing", "processing fee"))
             if pay[key] is not None]
    if not parts:
        return EXEMPT_NOTE.strip() if pay["exempt"] is True else None
    text = " and ".join(parts)
    return FEES_NOTE.format(text[0].upper() + text[1:]) + (EXEMPT_NOTE if pay["exempt"] is True else "")


def size_text(size):
    """Bytes as the note shows them: whole KB rounded up below 1 MiB, else MB to one decimal
    rounded half up; "size not stated" for None."""
    if size is None:
        return "size not stated"
    if size < MIB:
        return f"{-(-size // 1024)} KB"
    tenths = (size * 20 + MIB) // (2 * MIB)  # floor(size / MIB * 10 + 1/2), in whole numbers
    return f"{tenths // 10}.{tenths % 10} MB"


def docs_note(docs):
    """The one note listing the stored documents [name, kind, size, ref] in their order. ref is
    never read here."""
    return DOCS_NOTE.format("; ".join(f"{name} ({kind.upper()}, {size_text(size)})" for name, kind, size, _ in docs))


# L06.03 Map.

def to_tender(row, depts, checked, detail=None):
    """One row as a Tender record (lib/catalogue.ts). It never carries a district or city; the state is
    Bihar, the issuing state (L10.01), with a note that names its basis. A stored detail
    (L08.01) adds the estimated value, and the division when its office chain has more than two
    levels and its second office is the buyer (the department): an issuing office is no worksite.
    L09.01: its payments add lot.emd and the fees note, its documents the documents note, last."""
    names = p.chain(depts, row.dept)
    deadline = moment(row.end).astimezone(ex.IST).strftime("%Y-%m-%dT%H:%M")
    lot = {"id": "notice", "title": row.title, "deadline": deadline, "timeZone": "IST", "evidence": [],
           "changes": [], "notes": [NOTE.format(row.id, row.ref), ex.PORTAL_STATE_NOTE.format(STATE)],
           "aliases": list(dict.fromkeys((str(row.id), row.ref))), "state": STATE}
    record = {"id": f"bihar-{row.id}", "reference": row.ref, "title": row.title, "buyer": names[-1] if len(names) < 3 else names[1],
              "category": ex.categorize(row.title), "source": SOURCE, "checked": checked.isoformat(),
              "issued": moment(row.published).astimezone(ex.IST).date().isoformat(), "lots": [lot]}
    if len(names) > 2:
        record["division"] = names[-1]
    if detail is not None:
        if detail["estimate"] is not None:
            lot["estimate"] = detail["estimate"]
            lot["notes"].append(ESTIMATE_NOTE)
        offices = detail["offices"]
        if len(offices) > 2 and offices[1] == record["buyer"]:
            record["division"] = offices[-1]
        pay = detail.get("pay")  # a detail stored before L09.01 has no payments and no documents
        if pay is not None:
            if pay["emd"] is not None:
                lot["emd"] = pay["emd"]
            note = fees_note(pay)
            if note is not None:
                lot["notes"].append(note)
        if detail.get("docs"):
            lot["notes"].append(docs_note(detail["docs"]))
    # L10.10: the issuing division is the last office of a stored detail's chain, else of the department's;
    # never a chain of one name, which is the root (the state's seat may be in its name).
    offices = detail["offices"] if detail is not None else []
    office = offices[-1] if len(offices) > 1 else names[-1] if len(names) > 1 else None
    district, note = district_of(row.title, office, record["buyer"])
    if district is not None:
        lot["district"] = district
        lot["notes"].append(note)
    return record


# L06.03 Select.

def exclusion(row, depts, now):
    """Why a row is not exported at `now`, or None. Precision beats recall."""
    if row.cancelled:
        return "cancelled"
    if row.status != p.OPEN_STATUS:
        return "not-open"
    try:
        p.chain(depts, row.dept)
    except p.Refused:
        return "no-department"
    published, end = moment(row.published), moment(row.end)
    if published > now:
        return "published-in-future"
    if end < published:
        return "closes-before-published"
    return "closed" if end <= now else None


def select(data, now):
    """(records sorted by (deadline, id), {reason: count}) for the rows open at `now`."""
    depts = {int(k): (v[0], v[1]) for k, v in data["departments"].items()}
    checked, details = ex._instant(data["fetched_at"]), data.get("details", {})
    records, excluded = [], Counter({"parse-" + k: v for k, v in data["refused"].items()})
    for fields in data["rows"]:
        row = p.Row(**fields)
        reason = exclusion(row, depts, now)
        record = None if reason else to_tender(row, depts, checked, details.get(str(row.id)))
        reason = reason or ex._row_refusal(record)
        if reason:
            excluded[reason] += 1
        else:
            records.append(record)
    records.sort(key=lambda r: (r["lots"][0]["deadline"], r["id"]))
    return records, dict(sorted(excluded.items()))


# L06.03 Write.

def export(state_dir, editions_dir, now):
    """Export once. Returns (exit code, summary of counts)."""
    summary = dict(status="refused", exported=0, excluded={}, edition=None, changed=False)
    try:
        root, state = Path(editions_dir), Path(state_dir)
        if not root.is_dir():
            raise ex.Refused("editions-dir-missing")
        if not state.is_dir():
            raise ex.Refused("state-dir-missing")
        try:
            data = fetch.load_state(state / fetch.STATE)
        except st.Corrupt:
            raise ex.Refused("state-corrupt") from None
        if data is None:
            raise ex.Refused("state-missing")
        fetched = ex._instant(data["fetched_at"])
        if fetched > now:
            raise ex.Refused("state-in-future")
        if now >= fetched + ex.CAP:
            raise ex.Refused("state-stale")
        records, summary["excluded"] = select(data, now)
        payload = render(records)
        (root / PREFIX).mkdir(exist_ok=True)
        summary["edition"], summary["changed"] = files.publish(root / PREFIX, PREFIX, payload, len(records), fetched,
                                                               ex.stale_after(fetched))
    except ex.Refused as refused:
        return 2, summary | {"reasons": [refused.args[0]]}
    except OverflowError:
        return 2, summary | {"reasons": ["date-out-of-range"]}
    except OSError:
        return 3, summary | {"status": "io-error"}
    return 0, summary | {"status": "written" if summary["changed"] else "unchanged", "exported": len(records)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="eproc2_export", description="Export open Bihar eproc2 tenders as a source edition.")
    ap.add_argument("--state-dir", required=True, help="the directory holding bihar.json (read only)")
    ap.add_argument("--editions-dir", required=True, help="the editions directory E; the edition goes to E/bihar")
    ap.add_argument("--now", type=ex._now, help="the export instant, ISO with an offset (default: now)")
    args = ap.parse_args(argv)
    now = args.now or datetime.now(timezone.utc).replace(microsecond=0)
    code, summary = export(args.state_dir, args.editions_dir, now)
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
