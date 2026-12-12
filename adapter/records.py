"""Map ordered cells to JSON observations without overwriting unfamiliar labels."""
from hashlib import sha256
import json
import re
from urllib.parse import urljoin

from policy.model import require
from rights.schema import canonical_origin
from .model import Unreadable


_OPTIONAL = ("city", "amount", "emd", "lot", "amendment")
_MONEY = re.compile(r"(?:₹\s*|INR\s+)?([0-9]{1,15})(?:\.([0-9]{1,2}))?")


def _resolve(base, href):
    if (not re.fullmatch(r"(?:https://[a-z0-9.-]+/)?[a-zA-Z0-9._~/-]{1,2048}", href)
            or href.startswith("//") or len(href) > 2048):
        raise ValueError("Unsupported link")
    url = urljoin(base, href)
    require(canonical_origin(url) == canonical_origin(base), "Changed origin")
    return url


def _anchor(base, link, warnings):
    item = dict(ordinal=link.ordinal, label=link.label)
    try:
        item.update(href=link.href, url=_resolve(base, link.href))
    except ValueError:
        # Do not export credentials or query parameters even as an unresolved URL.
        item.update(url=None, href_sha256=sha256(link.href.encode()).hexdigest())
        warnings.append(dict(code="unsupported_link", field="href", anchor=link.ordinal))
    return item


def _value(name, raw, cell, warnings):
    value = raw.strip()
    if not value:
        return None
    if name in ("amount", "emd"):
        match = _MONEY.fullmatch(value)
        if not match:
            warnings.append(dict(code="invalid_amount", field=name, raw=raw, cell=cell))
            return None
        paise = int(match[1]) * 100 + int((match[2] or "").ljust(2, "0"))
        return dict(currency="INR", paise=paise)
    return raw if name in ("raw_id", "lot", "amendment") else value


def _observation(row, table, operation, source, base, warnings, checkpoint):
    values, original, documents = {}, [], []
    for column, field in enumerate(row.cells, start=1):
        checkpoint()
        name = field.name
        where = dict(table=table, row=row.index, column=column)
        original.append(dict(name=name, label=field.label, raw=field.raw, cell=where))
        if name is None:
            warnings.append(dict(code="unknown_column", field=None, label=field.label, cell=where))
        elif name != "documents":
            if name in values or name not in ("raw_id", "title", *_OPTIONAL):
                raise Unreadable()
            values[name] = _value(name, field.raw, where, warnings)
        for link in field.files:
            checkpoint()
            anchor = _anchor(base, link, warnings)
            if name == "documents":
                role = "SBD" if re.search(r"\bSBD\b", link.label, re.I) else None
                documents.append(dict(role=role, anchor=anchor, cell=where))
            else:
                original[-1].setdefault("links", []).append(anchor)
    if not values.get("raw_id") or not values.get("title"):
        raise Unreadable()
    for name in _OPTIONAL:
        values.setdefault(name, None)
    kind = "amendment" if values["amendment"] else operation
    key = [source[k] for k in ("source_key", "url", "sha256", "observed_at")]
    key.extend([operation, table, row.index])
    reference = sha256(json.dumps(key, separators=(",", ":")).encode()).hexdigest()
    return dict(reference=reference, source_key=source["source_key"], tenant=source["tenant"],
                kind=kind, **values, fields=original, documents=documents)


def project(page, operation, official_id, source, pagination, checkpoint):
    """Stage a complete page. An ambiguous or partial parse yields no observations."""
    if page.empty:
        if operation != "listing" or page.rows or page.next_page:
            raise Unreadable()
    elif not page.rows or (operation == "detail" and len(page.rows) != 1):
        raise Unreadable()
    base = source["url"]
    if page.base is not None:
        try:
            base = _resolve(base, page.base)
        except ValueError as error:
            raise Unreadable() from error
    observations, warnings, positions = [], [], set()
    for row in page.rows:
        checkpoint()
        if type(row.index) is not int or row.index <= 0 or row.index in positions:
            raise Unreadable()
        positions.add(row.index)
        item = _observation(row, page.table, operation, source, base, warnings, checkpoint)
        if operation == "detail" and item["raw_id"] != official_id:
            raise Unreadable()
        observations.append(item)
    intent = None
    if page.next_page:
        if not pagination or operation != "listing":
            raise Unreadable()
        anchor = _anchor(base, page.next_page, warnings)
        if anchor["url"] and anchor["url"] != source["url"]:
            intent = dict(operation="listing", source_key=source["source_key"],
                          page=page.next_page.page, anchor=anchor)
        elif anchor["url"]:
            warnings.append(dict(code="self_link", field="href", anchor=anchor["ordinal"]))
    return dict(status="empty" if page.empty else "parsed", document_base=base,
                observations=observations, warnings=warnings, next_page=intent)


def amendments_for(report, source_key, official_id, lot):
    """Find amendments with exactly the requested tenant key, ID and lot."""
    for value in (source_key, official_id, lot):
        require(isinstance(value, str) and value.strip(), "Missing scope")
    return [r for r in report["observations"]
            if r["kind"] == "amendment" and r["source_key"] == source_key
            and r["raw_id"] == official_id and r["lot"] == lot]


def decode_v1(item):
    """A downstream v1 consumer understands only these required fields."""
    require(isinstance(item, dict), "Expected an observation")
    names = ("reference", "source_key", "kind", "raw_id", "title")
    for name in names:
        require(isinstance(item.get(name), str) and item[name].strip(), "Missing required field")
    return {name: item[name] for name in names}
