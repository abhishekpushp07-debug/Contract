"""Review configured state registers using the common adapter for ID-bearing pages."""
from dataclasses import replace
import re

from adapter import TableReader, Unreadable, replay
from policy.model import fields, require, rows, text
from rights.schema import canonical_origin
from sources.graph import _evidence
from sources.onboarding import evaluate
from .listings import listing_date


class RegisterReader(TableReader):
    name = "state-register"
    release = 1

    def __init__(self, bilingual):
        self.bilingual = bilingual

    def parse(self, body, *, context, checkpoint):
        page = super().parse(body, context=context, checkpoint=checkpoint)
        if page.base:
            raise Unreadable()
        mapping = {"Tender ID": "raw_id", "Title": "title", "Lot": "lot", "EMD": "emd",
                   "Corrigendum": "amendment", "Documents": "documents"}
        if self.bilingual:
            mapping.update({"निविदा संख्या": "raw_id", "शीर्षक": "title"})
        result = []
        for row in page.rows:
            checkpoint()
            cells = tuple(replace(c, name=mapping.get(c.label.strip())) for c in row.cells)
            if any(c.files and c.name != "documents" for c in cells):
                raise Unreadable()
            result.append(replace(row, cells=cells))
        return replace(page, rows=tuple(result))


def inspect_registers(panel):
    fields(panel, "layout portals")
    portals = rows(panel["portals"], "portals")
    require(0 < len(portals) <= 16, "Supply up to sixteen state portals")
    results, excluded = [], []
    for portal in portals:
        result = _inspect_portal(portal)
        if result["status"] == "excluded":
            excluded.append(result)
        else:
            results.append(result)
    scopes = [p["source_key"] for p in results]
    require(len(set(scopes)) == len(scopes), "Conflicting source profiles")
    records = [r for p in results for r in p["invitations"]]
    authorities = _index([r for r in records if r["authority"]], _scope_code)
    return dict(status="inspected", profiles=results, excluded=excluded, authorities=authorities,
                support=[_support(p) for p in results], coverage="supplied_samples_only",
                fetch_allowed=False)


def _support(profile):
    return {k: profile[k] for k in ("source_key", "tenant", "refresh_minutes", "archive", "outcomes")}


def find_invitation(report, source_key, official_id, lot):
    """Look up one exact sibling. A null lot matches only an unpartitioned record."""
    text(source_key, "source_key")
    require(isinstance(official_id, str) and official_id.strip(), "Exact ID required")
    require(lot is None or isinstance(lot, str) and lot.strip(), "Exact lot required")
    return next((r for p in report["profiles"] for r in p["invitations"]
                 if _identity(r) == (source_key, official_id, lot)), None)


def _public(environment, url):
    tokens = re.split(r"[^a-z0-9]+", url.casefold())
    excluded = r"(?:demo|test|testing|staging|stage|training|sandbox|uat|dev|qa|preprod)[0-9]*"
    return environment == "production" and not any(re.fullmatch(excluded, part) for part in tokens)


def _rules(rules):
    fields(rules, "evidence", "first_page default_status district_role city_role bilingual "
           "archive_route mirror_url refresh_minutes outcomes")
    require(_evidence(rules["evidence"])["kind"] == "official", "Need dated source rules")
    for key, choices in {
        "default_status": ("active", "all"),
        "district_role": ("buyer", "worksite"),
        "city_role": ("office", "worksite"),
        "bilingual": ("hi-en",),
        "archive_route": ("public", "unavailable"),
        "outcomes": ("unavailable",),
    }.items():
        if key in rules:
            require(rules[key] in choices, "Unrecognized state convention")
    if "first_page" in rules:
        require(type(rules["first_page"]) is int and rules["first_page"] in (0, 1), "Page basis")
    if "refresh_minutes" in rules:
        period = rules["refresh_minutes"]
        require(type(period) is int and 0 < period <= 525600, "Invalid refresh interval")
    if "mirror_url" in rules:
        canonical_origin(rules["mirror_url"])
        require(_public("production", rules["mirror_url"]), "Test mirror")
    return rules


def _profile(portal):
    fields(portal, "environment identity rules pages")
    environment = text(portal["environment"], "environment")
    sources = evaluate(portal["identity"])["profiles"]
    require(len(sources) == 1, "Exactly one cited source required")
    source = sources[0]
    url = source["url"]
    canonical_origin(url)
    require(len(url) <= 2048, "Portal URL too long")
    if not _public(environment, url):
        return dict(status="excluded", url=url, reason="nonproduction")
    rules = _rules(portal["rules"])
    channels = [dict(role="procurement", url=url)]
    if "mirror_url" in rules:
        require(rules["mirror_url"] != url, "Mirror must be distinct")
        channels.append(dict(role="department_mirror", url=rules["mirror_url"], mirror_of=url))
    return dict(status="inspected", source_key=source["source_key"], tenant=source["tenant"],
                selector=source["selector"], production_url=url, evidence=source["evidence"],
                rules=rules, channels=channels, pages=[], invitations=[], history=[], amendments=[],
                details=[], warnings=[], archive="unverified", outcomes=rules.get("outcomes", "unverified"),
                closed_requires_partition=True if rules.get("default_status") == "active" else None,
                refresh_minutes=rules.get("refresh_minutes"), fetch_allowed=False)


def _read_page(sample, profile, identity):
    fields(sample, "request capture section",
           "identity filter page last_page authorized_documents max_bytes budget_ms")
    section = text(sample["section"], "section")
    require(section in ("listing", "corrigenda", "detail", "closed", "history"), "Unknown section")
    fields(sample["request"], "operation buyer source_id tenant selector", "official_id")
    op = "detail" if section == "detail" else "listing"
    require(sample["request"]["operation"] == op, "Wrong section operation")
    allowed = rows(sample.get("authorized_documents", []), "authorized_documents")
    require(not allowed or section == "detail", "Document links need a detail sample")
    root = canonical_origin(profile["production_url"])
    for url in allowed:
        require(canonical_origin(url) == root and _public("production", url), "Not a public source link")
    inputs = {k: sample[k] for k in ("request", "capture", "max_bytes", "budget_ms") if k in sample}
    inputs["identity"] = sample.get("identity", identity)
    result = replay(inputs, reader=RegisterReader(profile["rules"].get("bilingual") == "hi-en"))
    source = result["source"]
    require(source and source["source_key"] == profile["source_key"]
            and source["selector"] == profile["selector"]
            and canonical_origin(source["url"]) == root and _public("production", source["url"]),
            "Sample outside portal")
    require(result["status"] in ("parsed", "empty"), "Could not read complete page")
    filter_name = text(sample["filter"], "filter") if "filter" in sample else None
    if filter_name:
        require(len(filter_name) <= 128 and filter_name.isprintable() and "://" not in filter_name,
                "Expected a short filter label")
    meta = dict(section=section, filter=filter_name, status=result["status"], source=source,
                next_page=result["next_page"], rows=len(result["observations"]))
    printed = set()
    for row in result["observations"]:
        cells = {c["label"].strip(): c["raw"].strip() for c in row["fields"]}
        if "Page" in cells or "Last Page" in cells:
            require(all(re.fullmatch("[0-9]{1,5}", cells.get(k, "")) for k in ("Page", "Last Page")),
                    "Incomplete printed range")
            printed.add((int(cells["Page"]), int(cells["Last Page"])))
    require(len(printed) <= 1, "Inconsistent printed range")
    if printed or "page" in sample or "last_page" in sample:
        first = profile["rules"].get("first_page")
        index, last = sample.get("page"), sample.get("last_page")
        if printed:
            pair, = printed
            require(("page" not in sample and "last_page" not in sample) or pair == (index, last)
                    and type(index) is type(last) is int, "Conflicting printed range")
            index, last = pair
            meta.update(page_basis="printed")
        else:
            meta.update(page_basis="caller")
        require(section != "detail" and first is not None and type(index) is type(last) is int
                and first <= index <= last < 100000, "Invalid pagination")
        if result["next_page"]:
            require(index < last and result["next_page"]["page"] in (None, index + 1),
                    "Conflicting next page")
        meta.update(page=index, last_page=last)
    return meta, result, set(allowed)


def _check_pages(pages, rules):
    groups = {}
    for page in pages:
        if page["section"] != "detail":
            groups.setdefault((page["section"], page["filter"]), []).append(page)
    for group in groups.values():
        if any("page" in p for p in group):
            require(all("page" in p for p in group), "Missing page index")
            last = group[0]["last_page"]
            require(all(p["last_page"] == last for p in group), "Changed final page")
            first = rules["first_page"]
            require(len(group) == last - first + 1 and len(set(p["page"] for p in group)) == len(group),
                    "Duplicate or absent page in sampled range")


def _inspect_portal(portal):
    profile = _profile(portal)
    if profile["status"] == "excluded":
        return profile
    samples = rows(portal["pages"], "pages")
    require(0 < len(samples) <= 32, "Supply one to 32 samples per portal")
    rules = profile["rules"]
    for sample in samples:
        meta, result, allowed = _read_page(sample, profile, portal["identity"])
        pos = len(profile["pages"])
        profile["pages"].append(meta)
        for warning in result["warnings"]:
            if warning["code"] != "unknown_column" or not _recognized(warning["label"].strip()):
                profile["warnings"].append(dict(warning, sample=pos))
        for row in result["observations"]:
            _record(profile, pos, row, allowed)
    _check_pages(profile["pages"], rules)
    _reconcile(profile)
    if rules.get("archive_route") == "unavailable":
        profile["warnings"].append(dict(code="archive_unavailable"))
    if rules.get("default_status") == "active" and not any(
            p["section"] == "closed" for p in profile["pages"]):
        profile["warnings"].append(dict(code="closed_partition_missing"))
    return profile


_EXTRA = {"Page", "Last Page", "Authority", "Division", "District", "City", "Status", "NIT", "Deadline",
          "Tender Fee", "Processing Fee", "EMD Exemption", "Estimate (lakh)", "Drawings"}


def _recognized(label):
    return label in _EXTRA or re.fullmatch(r"(?:Town|Quantity) [1-9][0-9]?", label)


def _amount(raw, scale):
    match = re.fullmatch(r"([0-9]{1,15})(?:\.([0-9]{1,2}))?", raw.strip())
    if match:
        return (int(match[1]) * 100 + int((match[2] or "").ljust(2, "0"))) * scale
    return None


def _charges(cells):
    return [dict(label=k, paise=_amount(cells[k], 1), currency="INR")
            for k in ("Tender Fee", "Processing Fee") if k in cells]


def _deliveries(cells):
    locations = sorted({int(label.split()[1]) for label in cells
                        if re.fullmatch(r"(?:Town|Quantity) [1-9][0-9]?", label)})
    return [dict(index=i, town=cells.get(f"Town {i}") or None,
                 quantity=cells.get(f"Quantity {i}") or None) for i in locations]


def _record(profile, pos, row, allowed):
    page = profile["pages"][pos]
    section = page["section"]
    cells = {c["label"].strip(): c["raw"] for c in row["fields"]}
    require(len(cells) == len(row["fields"]), "Duplicate register column")
    rules = profile["rules"]
    native, lot = row["raw_id"], row["lot"]
    require(("Lot" not in cells or lot) and native.strip(), "Blank identifier")
    item = dict(official_id=native, lot=lot, nit=cells.get("NIT") or None, title=row["title"],
                source_key=row["source_key"], authority=cells.get("Authority") or None,
                division=cells.get("Division") or None, status=cells.get("Status") or None,
                observations=[dict(sample=pos, reference=row["reference"], fields=row["fields"])],
                filters=[page["filter"]] if page["filter"] else [], documents=[],
                work_city=None, work_district=None, district_role=rules.get("district_role"),
                city_role=rules.get("city_role"), fees=_charges(cells), emd=row["emd"],
                emd_exemption=cells.get("EMD Exemption"), deliveries=_deliveries(cells),
                deadline=listing_date(cells.get("Deadline", "").strip()),
                amendment=row["amendment"], manual_boundaries=[])

    def warn(code):
        profile["warnings"].append(dict(code=code, sample=pos, reference=row["reference"]))

    if "Deadline" in cells and not item["deadline"]:
        warn("invalid_deadline")
    if any(f["paise"] is None for f in item["fees"]):
        warn("invalid_fee")
    if any(not d["town"] or not d["quantity"] for d in item["deliveries"]):
        warn("incomplete_delivery")
    if "Estimate (lakh)" in cells:
        field = next(c for c in row["fields"] if c["label"].strip() == "Estimate (lakh)")
        literal = field["raw"]
        item["estimate"] = dict(currency="INR", paise=_amount(literal, 100000), raw=literal,
                                unit="lakh", sample=pos, label=field["label"], cell=field["cell"].copy(),
                                reference=row["reference"])
        if item["estimate"]["paise"] is None:
            warn("invalid_estimate")
    if "District" in cells:
        role = rules.get("district_role")
        key = {"buyer": "buyer_district", "worksite": "work_district"}.get(role)
        if key:
            item[key] = cells["District"] or None
        else:
            warn("unverified_district_role")
    if "City" in cells:
        role = rules.get("city_role")
        key = {"office": "office_city", "worksite": "work_city"}.get(role)
        if key:
            item[key] = cells["City"] or None
        else:
            warn("unverified_city_role")
    if cells.get("Drawings"):
        if cells["Drawings"].strip().casefold() in ("login required", "bidder only", "captcha"):
            item["manual_boundaries"].append(dict(field="Drawings", reason=cells["Drawings"],
                                                  fetch_allowed=False))
        else:
            warn("drawing_access_unverified")
    for doc in row["documents"]:
        anchor = doc["anchor"]
        if anchor["url"] in allowed:
            item["documents"].append(dict(url=anchor["url"], label=anchor["label"], cell=doc["cell"],
                                          anchor=anchor["ordinal"], fetch_allowed=False))
        else:
            warn("document_not_authorized")
    if section == "corrigenda":
        require(item["amendment"], "Missing corrigendum identifier")
        profile["amendments"].append(item)
    else:
        require(not item["amendment"], "Separate the amendment sample")
        if section == "detail":
            profile["details"].append(item)
        elif section == "history":
            profile["history"].append(item)
        else:
            if section == "closed":
                require(item["status"] == "closed", "Archive needs printed closing state")
                if rules.get("archive_route") == "public":
                    profile["archive"] = "sampled"
            elif rules.get("default_status") == "active":
                require(item["status"] in (None, "active"), "Use a separate closed partition")
            profile["invitations"].append(item)


def _identity(row):
    return row["source_key"], row["official_id"], row["lot"]


def _scope_code(row):
    return [row["source_key"], row["authority"]]


def _scope_division(row):
    return [*_scope_code(row), row["division"]]


def _index(items, key):
    return list({tuple(key(item)): key(item) for item in items}.values())


def _predecessor_target(primary, prior):
    return primary.get(_identity(prior))


def _amendment_target(primary, key):
    return primary[key]


def _content(item):
    return [(c["label"], c["raw"]) for c in item["observations"][0]["fields"]
            if c["label"].strip() not in ("Page", "Last Page")]


def _reconcile(profile):
    primary = {}
    for item in profile["invitations"]:
        key = _identity(item)
        if key in primary:
            other = primary[key]
            require(_content(other) == _content(item),
                    "Conflicting invitation samples")
            other["observations"].extend(item["observations"])
            other["filters"] = list(dict.fromkeys(other["filters"] + item["filters"]))
        else:
            primary[key] = item
    profile["invitations"] = list(primary.values())
    profile["authorities"] = _index([i for i in primary.values() if i["authority"]], _scope_code)
    profile["divisions"] = _index([i for i in primary.values() if i["division"]], _scope_division)
    profile["identities"] = [list(k) for k in primary]

    def observed(item):
        return profile["pages"][item["observations"][0]["sample"]]["source"]["observed_at"]

    for prior in profile["history"]:
        record = _predecessor_target(primary, prior)
        if record and observed(prior) < observed(record):
            record.setdefault("predecessors", []).append(prior["observations"][0]["reference"])
        else:
            profile["warnings"].append(dict(code="unmatched_history", reference=prior["observations"][0]["reference"]))
    amended = set()
    for change in profile["amendments"]:
        key = _identity(change)
        if key not in primary or not change["lot"] or not change["deadline"]:
            profile["warnings"].append(dict(code="unapplied_amendment", amendment=change["amendment"]))
            continue
        target = _amendment_target(primary, key)
        require(key not in amended and observed(change) >= observed(target), "Review amendment order")
        require(target["status"] in ("active", None), "Cannot amend an inactive sample")
        amended.add(key)
        target.update(original_deadline=target["deadline"], deadline=change["deadline"],
                      deadline_reference=change["observations"][0]["reference"])
