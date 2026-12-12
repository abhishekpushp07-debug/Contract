"""Recover named document occurrences from saved pages and reviewed lot extracts."""
from hashlib import sha256
import re
from urllib.parse import urlsplit

from adapter import Cell, Page, Row, Unreadable, replay
import detail
from identity.model import key
from lots.model import _BOQ, bounded, plain
from policy.model import require
from rights.schema import canonical_origin


HEADINGS = {"Notice Inviting Tender": "nit", "Corrigendum": "amendment",
            "Pre-bid responses": "pre_bid"}
ROLES = {
    "notice inviting tender": "nit", "nit": "nit", "boq": "boq",
    "bill of quantities": "boq", "drawing": "drawing", "drawings": "drawing",
    "departmental sbd": "sbd", "sbd": "sbd", "standard conditions": "sbd",
    "price schedule": "price_schedule", "financial price schedule": "price_schedule",
    "annexure": "annexure", "work item documents": "work_item",
    "corrigendum": "amendment", "replacement form": "form", "form": "form",
    "pre-bid replies": "clarification", "clarification": "clarification",
    "external reference": "external",
}


def _role(label):
    name = " ".join(label.lower().split()).removeprefix("see ")
    for token, role in ROLES.items():
        if name.startswith(token) and (len(name) == len(token) or name[len(token)] in " .-_"):
            return role
    return None


def qualifiers(parent):
    """Only the founding delivery may define the invitation's year and call."""
    return {name: parent[name] for name in ("financial_year", "round") if parent[name] is not None}


def _qualifier(label):
    compact = re.sub(r"[\W_]+", "", label.casefold())
    if compact in {"fy", "year", "financialyear", "fiscalyear", "financialyearfy",
                   "tenderyear", "tenderfinancialyear"}:
        return "financial_year"
    if re.fullmatch(r"(?:bid|tender)?(?:round|call)(?:no|number)?", compact):
        return "round"
    return None


def _check_scope(fields, expected, *, detail_rows=False):
    """Check exact raw values, including presence, independently of field order."""
    actual, other = {}, []
    for field in fields:
        name = _qualifier(field["label"])
        if name:
            require(name not in actual, "Repeated invitation qualifier")
            actual[name] = field["raw"]
        else:
            # A detail value must independently parse as a scoped descriptor.
            # Only exact qualifier headings are reserved in that layout.
            if not detail_rows:
                tokens = set(re.findall(r"[^\W_]+", field["label"].casefold()))
                require(not ({"year", "fy", "round", "call"} & tokens),
                        "Ambiguous invitation qualifier")
            other.append(field)
    require(actual == expected, "Different or incomplete invitation qualifiers")
    return other


class NoticeReader:
    """A paginated, line-oriented register embedded in a text notice."""

    name = "document-references"
    release = 2
    mime = "text/plain"
    operations = ("detail",)
    pagination = False

    def __init__(self, expected):
        self.expected = expected

    def parse(self, body, *, context, checkpoint):
        try:
            pages = body.decode("utf-8-sig").split("\f")
        except UnicodeError as error:
            raise Unreadable() from error
        if len(pages) > 128:
            raise Unreadable()
        heading = None
        cells = []
        for page, raw in enumerate(pages, 1):
            lines = raw.replace("\r\n", "\n").removesuffix("\n").split("\n")
            if (len(lines) < 2 or lines[0] not in HEADINGS or heading not in (None, lines[0])
                    or lines[1] != "Tender ID: " + context.official_id):
                raise Unreadable()
            if heading is None:
                heading = lines[0]
                cells.extend([Cell("Heading", heading, "title"),
                              Cell("Tender ID", context.official_id, "raw_id")])
            offset, headers = 2, []
            while offset < len(lines) and " | " not in lines[offset]:
                label, sep, value = lines[offset].partition(": ")
                if not sep or len(headers) == 2:
                    raise Unreadable()
                headers.append(dict(label=label, raw=value))
                offset += 1
            if _check_scope(headers, self.expected):
                raise Unreadable()
            for number, line in enumerate(lines[offset:], offset + 1):
                checkpoint()
                if len(cells) >= 514 or not 0 < len(line) <= 4096 or not line.isprintable():
                    raise Unreadable()
                cells.append(Cell(f"{page}/{number}", line))
        return Page((Row(1, tuple(cells)),), "document-references")


def _file(value):
    require("/" not in value and "\\" not in value and value not in (".", ".."),
            "Invalid filename")
    return plain(value, 256)


def _descriptor(raw, label=None):
    """Split one full source line. Preserve exact labels, values and location."""
    parts = raw.split(" | ")
    minimum = 1 if label is not None else 3
    require(len(parts) >= minimum, "Incomplete reference")
    data = {}
    for pair in parts[minimum:]:
        name, sep, value = pair.partition("=")
        require(sep and name in ("file", "size", "url", "issuer", "replaces")
                and name not in data, "Invalid reference attribute")
        data[name] = value
    if label is None:
        data["clause"] = plain(parts[1], 256)
        label = parts[2]
    if "file" in data:
        _file(data["file"])
    if "size" in data:
        require(re.fullmatch(r"[0-9]{1,15}(?:\.[0-9]{1,6})? (?:[KMGT]i?)?B", data["size"]),
                "Unclear published size")
    for name in ("issuer", "replaces"):
        if name in data:
            plain(data[name], 512)
    return plain(parts[0], 1024), plain(label, 512), data


def _listing(parsed, binding, expected):
    matches = [row for row in parsed["observations"] if row["raw_id"] == binding["reference"]]
    require(matches, "Missing invitation row")
    identities = {}
    for row in matches:
        fields = _check_scope(row["fields"], expected)
        require(row["lot"], "Missing listing lot")
        # Several rows may carry the same identity and separate files. Veto
        # conflicting titles or unmapped identity columns, never deduplicate
        # the source coordinates themselves.
        identity = [(f["label"], f["raw"]) for f in fields if f["name"] in ("title", None)]
        require(identities.setdefault(row["lot"], identity) == identity,
                "Conflicting listing identity for the same lot")
        for field in fields:
            if field["name"] != "documents":
                continue
            links = [d["anchor"] for d in row["documents"] if d["cell"] == field["cell"]]
            cell = field["cell"]
            if not links and field["raw"].strip():
                yield row["lot"], plain(field["raw"], 512), {}, dict(cell=cell)
            if links:
                require("".join(field["raw"].split()) ==
                        "".join("".join(a["label"].split()) for a in links),
                        "Mixed text and links in listing")
            for anchor in links:
                data = {"url": anchor["url"]}
                locator = dict(cell=cell, anchor=anchor["ordinal"])
                if anchor["url"]:
                    name = urlsplit(anchor["url"]).path.split("/")[-1]
                    if "." in name:
                        data["file"] = _file(name)
                else:
                    locator["href_sha256"] = anchor["href_sha256"]
                yield row["lot"], plain(anchor["label"], 512), data, locator


def _page(kind, panel, binding, origin, expected):
    if kind == "details":
        require(isinstance(panel, dict) and "nit" not in panel, "Separate notice required")
        parsed = detail.inspect(panel)
    elif kind == "notices":
        parsed = replay(panel, reader=NoticeReader(expected))
    else:
        parsed = replay(panel)
        require(parsed["operation"] == "listing", "Expected a listing")
    require(parsed["status"] == "parsed", "Unreadable document source")
    source = parsed["source"]
    plain(source["evidence"]["source"])
    require(canonical_origin(source["url"]) == origin, "Different source origin")
    require(all(source[k] == binding[k] for k in ("source_key", "selector")),
            "Document source outside invitation")
    if kind != "listings":
        require(panel["request"]["official_id"] == binding["reference"],
                "Different invitation reference")
    if kind == "listings":
        for record in _listing(parsed, binding, expected):
            yield "listing", source, record
    elif kind == "details":
        reference = parsed["fields"].get("reference")
        require(not reference or reference["raw"] == binding["reference"],
                "Different detail reference")
        for item in _check_scope(parsed["unmapped"], expected, detail_rows=True):
            label = item["label"]
            group, label, data = _descriptor(item["raw"], label)
            yield "detail", source, (group, label, data, dict(cell=item["evidence"]["cell"]))
    else:
        cells = parsed["observations"][0]["fields"]
        for cell in cells[2:]:
            page, line = map(int, cell["label"].split("/"))
            group, label, data = _descriptor(cell["raw"])
            location = dict(page=page, line=line, clause=data.pop("clause"))
            yield HEADINGS[cells[0]["raw"]], source, (group, label, data, location)


def occurrences(panel, tree):
    """Expand shared references only for C033 lots that actually inherit them."""
    parent = tree["parent"]
    binding = parent["scope"]
    expected = qualifiers(parent)
    origin = canonical_origin(parent["profile"]["url"])
    units = {lot["label"]: lot for lot in tree["lots"]}
    for doc in tree["documents"]:
        receipt = tree["evidence"][doc["event"]]
        source = {k: receipt[k] for k in ("url", "sha256", "observed_at")}
        source.update({k: parent["profile"][k] for k in
                       ("source_key", "buyer", "source_id", "tenant", "selector")})
        for lot in units.values():
            if doc["id"] in lot["available_documents"]:
                location = dict(event=doc["event"], citation=doc["citation"], document=doc["id"])
                role = "amendment" if doc["role"] == "corrigendum" else doc["role"]
                data = dict(url=doc["url"], access=doc["access"])
                yield lot, role, None, data, "lot_event", source, location
    for kind in ("listings", "details", "notices"):
        for page in bounded(panel.get(kind, []), kind, 16):
            for via, source, (label, name, data, location) in _page(kind, page, binding, origin, expected):
                require(label in units, "Expected exact printed lot label")
                role = _role(name)
                require("replaces" not in data or via == "amendment", "Missing amendment evidence")
                if role == "external" or "issuer" in data:
                    require(role == "external" and data.get("issuer") and data.get("url"),
                            "Incomplete external reference")
                url = data.get("url")
                if url is not None:
                    try:
                        target = canonical_origin(url)
                        require(len(url) <= 2048 and urlsplit(url).path.strip("/")
                                and (target == origin or role == "external"), "Unsafe locator")
                    except ValueError:
                        # A rejected link must not erase the named expectation.
                        location["href_sha256"] = sha256(url.encode()).hexdigest()
                        data["url"] = None
                for filename in (data.get("file"), (data.get("url") or "").split("/")[-1]):
                    match = _BOQ.fullmatch(filename or "")
                    require(not match or (role == "boq" and units[label]["id"] == match[1]),
                            "Conflicting BOQ filename")
                yield units[label], role, name, data, via, source, location


def references(panel, tree):
    """Identity of an occurrence includes the receipt, lot and printed coordinate."""
    seen = set()
    for lot, role, label, data, via, source, location in occurrences(panel, tree):
        source = dict(source, qualifiers=qualifiers(tree["parent"]))
        sid = key("source", via, source)
        ref = key("reference", sid, lot["lot_id"], location)
        require(len(seen) < 512 and ref not in seen, "Repeated or excessive reference")
        seen.add(ref)
        occurrence = dict(reference_id=ref, label=label, filename=data.get("file"),
                          published_size=data.get("size"), issuer=data.get("issuer"),
                          replaces=data.get("replaces"), access=data.get("access"),
                          evidence=dict(source_id=sid, **location))
        yield lot, role, data.get("url"), occurrence, dict(source, kind=via)
