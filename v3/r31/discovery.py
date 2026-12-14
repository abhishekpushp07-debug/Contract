"""R31 group 1 controls: read attachment rows, resolve annexure edges, key by lot, pair versions, keep a listing ledger."""
from datetime import datetime
from html.parser import HTMLParser
import json
import os
from pathlib import Path

from v3.r31.core import Rejected, digest
from v3.r31.grants import allowed

COLUMNS = {"type": "kind", "ref": "ref", "title": "title", "file": "filename",
           "revision": "revision", "published": "published", "link": "link"}


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.notice, self.lot, self.table = None, None, False
        self.headers, self.rows, self.cell, self.current, self.href = [], [], None, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h1" and "data-notice" in a:
            self.notice = a["data-notice"]
        elif tag == "section" and a.get("class") == "lot":
            self.lot = a.get("data-lot")
        elif tag == "table" and a.get("class") == "attachments":
            self.table, self.headers = True, []
        elif self.table and tag == "tr":
            self.current, self.href = [], None
        elif self.table and tag in ("td", "th"):
            self.cell = ""
        elif self.table and tag == "a" and self.cell is not None and a.get("href"):
            self.href = a["href"]

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "section":
            self.lot = None
        elif tag == "table":
            self.table = False
        elif self.table and tag == "th":
            self.headers.append(" ".join(self.cell.split()).casefold())
            self.cell = None
        elif self.table and tag == "td":
            self.current.append(" ".join(self.cell.split()))
            self.cell = None
        elif self.table and tag == "tr" and self.current:
            self.rows.append((self.lot, self.current, self.href))
            self.current = None


def read_attachments(page, decision):
    """R31.01 List every attachment row (link or not) from a page whose detail read is permitted."""
    if not allowed(decision, "detail"):
        raise Rejected("detail_not_permitted", grant=(decision or {}).get("reason"))
    parser = _Rows()
    parser.feed(page.decode("utf-8"))
    parser.close()
    if not parser.notice:
        raise Rejected("notice_id_missing")
    rows_seen = len(parser.rows)  # counted before any link filtering
    items, ordinal = [], {}
    for lot, cells, href in parser.rows:
        if not lot:
            raise Rejected("row_outside_lot")
        header = [COLUMNS.get(h) for h in parser.headers]
        if len(cells) != len(header) or None in header:
            raise Rejected("unexpected_columns")
        values = dict(zip(header, cells))
        ordinal[lot] = ordinal.get(lot, 0) + 1
        items.append({"notice": parser.notice, "lot": lot, "row": ordinal[lot],
                      "locator": f"{parser.notice}#lot={lot}&row={ordinal[lot]}",
                      "kind": values["kind"], "ref": values["ref"], "title": values["title"],
                      "filename": values["filename"], "revision": values["revision"],
                      "published": values["published"], "url": href,
                      "link": "present" if href else "absent"})
    if len(items) != rows_seen:
        raise Rejected("row_count_mismatch")
    return {"notice": parser.notice, "rows_seen": rows_seen, "items": items}


def resolve_annexure(edge, notices, decisions):
    """R31.02 Resolve a (notice, clause locator, annexure) edge only on a permitted route and within one notice."""
    notice = notices.get(edge["notice"])
    if notice is None or edge["annexure"] not in notice["annexures"]:
        raise Rejected("annexure_not_listed")
    annexure = notice["annexures"][edge["annexure"]]
    if not allowed(decisions.get((annexure["resource"], "link")), "link", annexure["resource"]):
        raise Rejected("route_not_permitted")
    if edge["clause"].split("#", 1)[0] != edge["notice"]:
        raise Rejected("clause_not_in_notice")
    clause = notice["clauses"].get(edge["clause"])
    if clause is None:
        raise Rejected("unknown_clause")
    if annexure["label"].casefold() not in clause.casefold():
        raise Rejected("clause_does_not_cite_annexure")
    return {"annexure": edge["annexure"], "path": annexure["path"],
            "referred_by": {"notice": edge["notice"], "clause": edge["clause"]}}


def by_lot(listing):
    """R31.03 Key each occurrence by notice, enclosing lot and file reference; the filename stays display text."""
    inventory = {}
    for item in listing["items"]:
        key = f'{item["notice"]}|{item["lot"]}|{item["ref"]}'
        if key in inventory:
            raise Rejected("duplicate_file_reference", key=key)
        inventory[key] = {"lot": item["lot"], "ref": item["ref"], "display_name": item["filename"],
                          "locator": item["locator"], "url": item["url"]}
    return inventory


def named(inventory, filename):
    return sorted((v["lot"], v["ref"]) for v in inventory.values() if v["display_name"] == filename)


def _printed_date(text):
    try:
        return datetime.strptime(text, "%d-%m-%Y").date().isoformat()
    except ValueError:
        raise Rejected("unreadable_printed_date", text=text) from None


def version_pairs(listing, retrieved_at):
    """R31.04 Pair each printed revision with its printed publication date; the retrieval time stays separate."""
    return [{"locator": i["locator"], "ref": i["ref"], "revision": i["revision"],
             "published": i["published"], "published_on": _printed_date(i["published"]) if i["published"] else None,
             "retrieved_at": retrieved_at} for i in listing["items"]]


def verify_pairs(records, listing):
    """R31.04 Reject any record whose revision or publication date differs from the printed listing row."""
    printed = {i["locator"]: i for i in listing["items"]}
    for record in records:
        item = printed.get(record["locator"])
        if item is None:
            raise Rejected("unknown_locator", locator=record["locator"])
        if record["revision"] != item["revision"]:
            raise Rejected("revision_mismatch", locator=record["locator"])
        expected = _printed_date(item["published"]) if item["published"] else None
        if record["published"] != item["published"] or record["published_on"] != expected:
            raise Rejected("publication_date_mismatch", locator=record["locator"])
    return len(records)


PERMITTED_FIELDS = ("lot", "row", "kind", "ref", "title", "filename", "revision", "published", "link")


class ListingLedger:
    """R31.05 Append-only JSONL of dated listing manifests, each hashed over its ordered permitted entries."""

    def __init__(self, path):
        self.path = Path(path)

    def entries(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text("utf-8").splitlines()]

    def append(self, captured_at, listing):
        rows = [{f: i[f] for f in PERMITTED_FIELDS}
                for i in sorted(listing["items"], key=lambda i: (i["lot"], i["row"]))]
        current = self.entries()
        sha = digest(rows)
        if current and current[-1]["sha256"] == sha:
            return current[-1]  # identical capture: no duplicate record
        entry = {"seq": len(current) + 1, "captured_at": captured_at, "notice": listing["notice"],
                 "fields": list(PERMITTED_FIELDS), "entries": rows, "sha256": sha,
                 "prev": current[-1]["sha256"] if current else None}
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            out.flush()
            os.fsync(out.fileno())
        return entry

    def verify(self):
        prev = None
        for entry in self.entries():
            if digest(entry["entries"]) != entry["sha256"] or entry["prev"] != prev:
                raise Rejected("ledger_entry_altered", seq=entry["seq"])
            prev = entry["sha256"]
        return prev

    def diff(self, first, second):
        a, b = (self.entries()[n - 1]["entries"] for n in (first, second))
        key = lambda r: (r["lot"], r["ref"])
        left, right = {key(r): r for r in a}, {key(r): r for r in b}
        changes = []
        for k in sorted(left.keys() | right.keys()):
            old, new = left.get(k, {}), right.get(k, {})
            for field in PERMITTED_FIELDS:
                if old.get(field) != new.get(field):
                    changes.append({"lot": k[0], "ref": k[1], "field": field,
                                    "before": old.get(field), "after": new.get(field)})
        return changes
