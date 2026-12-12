"""Build the private, offline search index from normalized public notice extracts."""

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit


if __package__:
    from .worksites import enrich
else:
    from worksites import enrich


DATA = Path(__file__).resolve().parents[1] / "data"
SOURCES = {
    "india_v3": "notices",
    "field_v4": "notices",
    "bihar_backfill_v3": "notices",
    "packs_v3": "packs",
}
BIHAR = "bsbccl.bihar.gov.in"
IITK = "www.iitk.ac.in"
ISRO = "www.isro.gov.in"
LISTINGS = {
    BIHAR, IITK, ISRO, "www.nls.ac.in", "meghalaya.gov.in", "dumka.nic.in",
    "diu.gov.in", "karaikal.gov.in", "tripura.gov.in", "www.lkouniv.ac.in",
    "nsoc.nitsri.ac.in", "khagaria.nic.in", "bhagalpur.nic.in",
}
DOCUMENTS = LISTINGS | {"cdn.s3waas.gov.in", "megpwd.gov.in", "meghealth.gov.in"}
QUERIES = {
    (BIHAR, "/new_v/NewTenderDetails.aspx", "TenderD=NewTenderDetails.aspx"),
    ("nsoc.nitsri.ac.in", "/Pages/Tenders.aspx", "lang=en"),
}
BUYERS = {
    BIHAR: "Bihar State Building Construction Corporation Ltd.",
    IITK: "Indian Institute of Technology Kanpur",
    ISRO: "Indian Space Research Organisation",
    "diu.gov.in": "Public Works Department, Diu",
    "karaikal.gov.in": "Public Works Department, Buildings and Roads, Karaikal",
}
LABELS = {
    "Waste management services": (r"\b(?:waste|refuse|garbage|sludge)\b", "अपशिष्ट प्रबंधन"),
    "Road works": (r"\b(road|blacktopping|metalling)\b", "सड़क निर्माण"),
    "Architectural services": (r"\b(architect|design|consultancy|consultant)\b", "वास्तुकार परामर्श"),
    "Electrical works": (r"\b(electrical|transformer|substation|solar|wiring)\b", "विद्युत कार्य"),
    "Water systems": (r"\b(water|sprinkler|sewerage|pipeline)\b", "जल आपूर्ति"),
    "Transport services": (r"\b(vehicles?|travel|transport)\b", "वाहन परिवहन"),
    "Furniture": (r"\b(furniture|chairs?|desks?)\b", "फर्नीचर"),
    "Technology": (r"\b(equipment|software|computers?|desktop|laptop|laser)\b", "उपकरण"),
    "Staffing": (r"\b(manpower|staffing|recruitment)\b", "कर्मचारी"),
    "Building works": (r"\b(construction|buildings?|court|school|hostel|boundary|stadium|renovation|sports)\b", "भवन निर्माण"),
}
DISPOSAL = re.compile(r"\b(?:auction|sale of|sale notice|disposal of (?:damaged |old |surplus |obsolete |unserviceable )?(?:boats?|vehicles?|equipment|scrap|machinery|assets?))\b|नीलामी", re.I)
INVITATION = re.compile(r"\b(?:NIT|RFP|EOI|tenders?|notice inviting|expression of interest|request for proposal)\b", re.I)
CONTACT = re.compile(
    r"@|https?://|\b(?:mobile|phone|contact|tel)\s*[:+0-9]|(?<!\d)[6-9]\d{9}(?!\d)"
    r"|\b(?:Mrs|Mr|Ms|Shri|Smt)\.?\s+(?!Office\b)[A-Za-z]", re.I,
)


def official(value, *, document=False):
    """Accept fixed public hosts and published file formats, with no arbitrary queries."""
    if not isinstance(value, str) or not value.startswith("https://") or len(value) > 1500:
        return None
    try:
        u = urlsplit(value)
    except ValueError:
        return None
    if u.netloc not in (DOCUMENTS if document else LISTINGS):
        return None
    if u.query and (u.netloc, u.path, u.query) not in QUERIES:
        return None
    if u.fragment and not re.fullmatch(r"page=[1-9]\d*", u.fragment):
        return None
    path = unquote(u.path)
    if re.search(r"[\x00-\x1f\x7f\\?#@]|(?:^|/)\.\.?(?:/|$)|%[a-f0-9]{2}", path, re.I):
        return None
    if re.search(r"\b(?:Mrs|Mr|Ms|Shri|Smt)\.?\s+(?!Office\b)[A-Za-z]", path, re.I):
        return None
    if document and not path.lower().endswith((".pdf", ".xls", ".xlsx", ".docx", ".jpeg", ".jpg", ".zip")):
        return None
    return value


def text(value, limit=400):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    if len(value) > limit or CONTACT.search(value) or re.search(r"[<>\x00-\x1f\u202a-\u202e]", value):
        return ""
    return value


def checked(value):
    if isinstance(value, str):
        try:
            if datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo:
                return value
        except ValueError:
            pass
    return None


def buyer_name(host, row, ref):
    if host == "tripura.gov.in":
        if ref.startswith("F.1(55)-PTG/"):
            return "Tripura General Administration, Printing and Stationery Department"
        if ref.startswith("F.76(106)-ICA/"):
            return "Tripura Information and Cultural Affairs Department"
    if host == "dumka.nic.in" and ref == "PR NO 394945":
        return "Office of the District Commandant, Jharkhand Home Guards, Dumka"
    return BUYERS.get(host) or text(row.get("detail_issuer") or row.get("source"), 125)


def categorize(title, row, host):
    material = title + " " + " ".join(text(t, 50) for t in row.get("tags", []))
    for category, (pattern, alias) in LABELS.items():
        if re.search(pattern, material, re.I):
            return category, [alias]
    if host == ISRO:
        return "Institutional procurement", ["ISRO", "इसरो"]
    return text(row.get("category"), 60) or "Other procurement", []


def prepare(row):
    source = official(row.get("source_url") or row.get("url"))
    ref = text(row.get("reference") or row.get("tender_reference") or row.get("source_reference"), 125)
    title = text(row.get("title"))
    if not source or not ref or not title or row.get("primary_type", "invitation") != "invitation":
        return None
    description = title + " " + ref
    disposal = DISPOSAL.search(description) if not re.search(r"\breverse[ -]auction\b", description, re.I) else None
    if disposal and not INVITATION.search(description):
        return None
    host = urlsplit(source).netloc
    buyer = buyer_name(host, row, ref)
    if not buyer:
        return None
    if disposal:
        category, aliases = "Disposal and auction", ["नीलामी", "निपटान"]
    else:
        category, aliases = categorize(title, row, host)
    evidence = []
    seen = set()
    for file in row.get("documents", row.get("files", [])):
        link = official(file.get("url"), document=True)
        if not link or link in seen:
            continue
        seen.add(link)
        evidence.append({"label": text(file.get("role"), 65) or "Issuer attachment", "url": link})
    if disposal and not evidence:
        return None
    notes = ["Historical listing. Check the issuer for the applicable documents and submission time."]
    # Keep the issuer register in source, separate from declared files.
    page, ordinal = row.get("page"), row.get("ordinal")
    if isinstance(page, int) and isinstance(ordinal, int):
        notes.append(f"At capture this notice appeared on register page {page}, row {ordinal}.")
    if not evidence:
        notes.insert(0, "No document link was confirmed. See the issuer register.")
    if any(e["label"] == "Cancellation order" for e in evidence):
        notes.insert(0, "The register lists a cancellation order. Its exact scope requires review.")
    if any(w.get("calendar_conflict") for w in row.get("published_windows", [])):
        notes.insert(0, "The register contains conflicting calendar information.")
    # Issuer address, posting window and document-sale period never supply work location or due date.
    lot = {"id": "notice", "title": title, "evidence": evidence, "changes": [], "notes": notes}
    if aliases:
        lot["aliases"] = aliases
    for key in ("state", "district", "city"):
        place = text(row.get(key), 90)
        if place:
            lot[key] = place
    date = text(row.get("issue_date"), 10)
    # Keep reused references from separate departments, days or works distinct.
    identity = (host, text(row.get("source_unit")), ref, date, title.casefold())
    key = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[:24]
    item = {
        "id": "archive-" + key, "reference": ref, "buyer": buyer, "title": title,
        "source": source, "category": category, "lots": [lot],
    }
    stamp = checked(row.get("observed_at"))
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        try:
            item["issued"] = datetime.strptime(date, "%Y-%m-%d").date().isoformat()
        except ValueError:
            pass
        else:
            notes.append(f"The register gives {date} as the issue date.")
    if stamp:
        item["checked"] = stamp
    if host == BIHAR:
        item["aliases"] = ["BSBCCL", "बिहार राज्य भवन निर्माण निगम"]
    return enrich(item, row)


def load_archive(root):
    records = json.loads((DATA / "sample.json").read_text(encoding="utf-8"))
    curated = {(urlsplit(r["source"]).netloc, r["reference"]) for r in records}
    imported = {}
    totals = Counter()
    for group, section in SOURCES.items():
        file = root / group / "explorer.json"
        if not file.is_file():
            continue
        rows = json.loads(file.read_text(encoding="utf-8"))[section]
        if not isinstance(rows, list):
            raise ValueError(f"Expected a list of {section} in {group}")
        totals["read"] += len(rows)
        for row in rows:
            item = prepare(row)
            if not item:
                totals["excluded"] += 1
                continue
            if (urlsplit(item["source"]).netloc, item["reference"]) in curated:
                totals["curated"] += 1
                continue
            key = item["id"]
            if key in imported:
                # Two indistinguishable historical rows can have different attachment sets.
                # Withhold both until the issuer identifies the correct parent.
                imported[key] = None
                totals["ambiguous"] += 1
            else:
                imported[key] = item
    if not totals["read"]:
        raise ValueError("No supported explorer exports were found")
    records.extend(t for t in imported.values() if t)
    return records, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="Directory containing the normalized archive folders")
    args = parser.parse_args()
    try:
        records, totals = load_archive(args.root)
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as error:
        parser.error(str(error))
    destination = DATA / "archive.local.json"
    # Replace the local index only once the full input parsed and serialized successfully.
    content = json.dumps(records, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    with NamedTemporaryFile("w", dir=DATA, encoding="utf-8", suffix=".local.json", delete=False) as output:
        output.write(content + "\n")
    Path(output.name).replace(destination)
    print(f"{len(records)} records including the public sample written to {destination.name}")
    print(f"{totals['read']} source rows, {totals['curated']} covered by the sample, "
          f"{totals['excluded']} excluded, {totals['ambiguous']} duplicate encounters")


if __name__ == "__main__":
    main()
