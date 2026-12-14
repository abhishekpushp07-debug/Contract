"""R27.06-10 query parsing: text normalization, limits, ranges, legacy buyer links and shared URLs."""
from datetime import date
from decimal import Decimal
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from indexing.model import tokens as index_tokens

from .contract import amount
from .model import EDITIONS

TEXT_LIMIT, PAGE_LIMIT, DEFAULT_PAGE, DISTRICT_LIMIT = 160, 50, 12, 8
KEYS = ("q", "department", "buyer", "district", "published_from", "published_to",
        "estimate_min", "estimate_max", "sort", "page_size", "edition", "cursor")
# Shared links: validated filters only, in a fixed order. No cursor, tracking or legacy key.
SHARED = ("q", "department", "district", "published_from", "published_to",
          "estimate_min", "estimate_max", "sort", "page_size", "edition")
RUPEES = re.compile(r"\d{1,13}(?:\.\d{1,2})?")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def normalize_text(value):
    """R27.06 NFC, outer trim and single internal spaces before any check or token."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def _problem(field, code, message):
    return {"field": field, "code": code, "message": message}


def _day(raw, field, problems):
    try:
        if DAY.fullmatch(raw) and not raw.startswith("0000"):
            return date.fromisoformat(raw)
    except ValueError:
        pass
    problems.append(_problem(field, "invalid_date", field + " must be a calendar date as YYYY-MM-DD."))
    return None


def _rupees(raw, field, problems):
    if RUPEES.fullmatch(raw):
        return Decimal(raw)
    problems.append(_problem(field, "invalid_amount",
                             field + " must be rupees with up to 13 digits and two decimal places."))
    return None


def department_of(values, directory, problems):
    """R27.09 map a legacy buyer label or slug to its canonical department ID."""
    chosen = values.get("department")
    if chosen is not None and chosen not in directory:
        problems.append(_problem("department", "unknown_department", "Choose a listed department."))
        return None
    legacy = values.get("buyer")
    if legacy is not None:
        found = [key for key, row in directory.items() if legacy in row["legacy"]]
        if len(found) != 1:
            problems.append(_problem("buyer", "unknown_department", "This buyer link has no listed department."))
            return None
        if chosen is not None and chosen != found[0]:
            problems.append(_problem("buyer", "conflicting_department", "The buyer link names another department."))
            return None
        chosen = found[0]
    return chosen


def parse(pairs, directory, strict=True):
    """R27.06-09 return (canonical query, field problems); all problems are collected, none short-circuit."""
    problems, values, districts = [], {}, []
    for key, raw in pairs:
        if key not in KEYS:
            if strict:
                problems.append(_problem(key[:32], "unknown_parameter", "This parameter is not supported."))
            continue
        if key == "district":
            districts.append(raw)
        elif key in values:
            problems.append(_problem(key, "repeated_parameter", key + " may appear once."))
        else:
            values[key] = raw
    query = {"sort": values.get("sort", "closing"), "edition": values.get("edition", "current")}
    if query["sort"] != "closing":
        problems.append(_problem("sort", "invalid_choice", "sort must be closing."))
    if query["edition"] not in EDITIONS:
        problems.append(_problem("edition", "invalid_choice", "edition must be current or archive."))
    if "q" in values:
        text = normalize_text(values["q"])
        if any(unicodedata.category(c) == "Cc" for c in text):
            problems.append(_problem("q", "invalid_text", "q contains control characters."))
        elif len(text) > TEXT_LIMIT:
            problems.append(_problem("q", "too_long", f"q must be at most {TEXT_LIMIT} characters."))
        elif text:
            query["q"] = text
    size = values.get("page_size", str(DEFAULT_PAGE))
    if re.fullmatch(r"[0-9]{1,4}", size) and 1 <= int(size) <= PAGE_LIMIT:
        query["page_size"] = int(size)
    else:
        problems.append(_problem("page_size", "out_of_range", f"page_size must be between 1 and {PAGE_LIMIT}."))
    clean = sorted({normalize_text(d) for d in districts})
    if len(districts) > DISTRICT_LIMIT or "" in clean:
        problems.append(_problem("district", "invalid_choice", f"Give 1 to {DISTRICT_LIMIT} nonempty districts."))
    elif clean:
        query["districts"] = clean
    department = department_of(values, directory, problems)
    if department:
        query["department"] = department
    bounds = {}
    for field in ("published_from", "published_to"):
        if field in values:
            bounds[field] = _day(values[field], field, problems)
    for field in ("estimate_min", "estimate_max"):
        if field in values:
            bounds[field] = _rupees(values[field], field, problems)
    for low, high, what in (("published_from", "published_to", "on or after"),
                            ("estimate_min", "estimate_max", "at least")):
        lo, hi = bounds.get(low), bounds.get(high)
        if lo is not None and hi is not None and lo > hi:
            problems.append(_problem(high, "reversed_range",
                                     f"{high} ({values[high]}) must be {what} {low} ({values[low]})."))
    for field, value in bounds.items():
        if value is not None:
            query[field] = value.isoformat() if field.startswith("published") else amount(str(value))
    if "cursor" in values:
        query["cursor"] = values["cursor"]
    return query, problems


def tokens(text):
    """R27.06 tokens over normalized text; letters, marks and digits survive (Devanagari intact)."""
    return index_tokens(normalize_text(text))


def query_string(query):
    """R27.14 a URL query from canonical filters, never carrying a cursor."""
    pairs = []
    for key in SHARED:
        if key == "district":
            pairs += [("district", d) for d in query.get("districts", [])]
        elif key in query:
            pairs.append((key, str(query[key])))
    return urlencode(pairs)


def share_link(url, directory):
    """R27.10 keep validated, allowlisted filters (repeated districts in order); drop everything else."""
    parts = urlsplit(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    query, problems = parse(pairs, directory, strict=False)
    bad = {p["field"] for p in problems}
    kept = []
    for key in SHARED:
        if key in bad or (key == "department" and "buyer" in bad):
            continue
        if key == "district":
            kept += [(k, normalize_text(v)) for k, v in pairs if k == "district"]
        elif key == "department" and "department" in query:
            kept.append((key, query[key]))
        elif key == "q" and "q" in query:
            kept.append((key, query["q"]))
        else:
            kept += [(k, v) for k, v in pairs if k == key][:1]
    return parts.path + ("?" + urlencode(kept) if kept else "")
