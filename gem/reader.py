"""Read a caller's tabular JSON export through the common offline adapter."""
import json
import re

from adapter import Cell, Page, Row, Unreadable
from policy.model import fields, require, rows, text


PANEL_LIMIT = 2 * 1024 * 1024
NUMBER = re.compile(r"GEM/[0-9]{4}/(B|R|RA)/[0-9]{1,24}")
BUYER = ("ministry", "department", "organization", "office", "worksite")
TIMES = ("closes_at", "opens_at", "issuer_published_at", "search_visible_at", "listed_at")
EXTRA = (*BUYER, *TIMES, "status", "consignees", "documents", "specification", "pdf_closing")


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True)


def _unique(pairs):
    item = dict(pairs)
    require(len(item) == len(pairs), "Duplicate JSON field")
    return item


def _unsupported(value):
    raise ValueError("Unsupported JSON number")


def decode(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                      parse_constant=_unsupported, parse_float=_unsupported)


def label(value):
    text(value, "label")
    require(len(value) <= 512 and value.isprintable() and "://" not in value,
            "Expected a short plain label")
    return value


def kind(number):
    match = NUMBER.fullmatch(text(number, "GeM number"))
    require(match, "Expected a full supported GeM number")
    return "bid" if match[1] == "B" else "reverse_auction"


class GemReader:
    """One numbered row per source appearance. Keep field coordinates."""
    name = "gem-register"
    release = 1
    mime = "application/json"
    operations = ("listing", "detail")
    pagination = False

    def parse(self, body, *, context, checkpoint):
        try:
            sheet = decode(body)
            fields(sheet, "rows")
            items = rows(sheet["rows"], "rows")
            require(1 <= len(items) <= 256, "Expected 1–256 appearances")
            result = []
            for pos, item in enumerate(items, 1):
                checkpoint()
                fields(item, "number title listing_class", " ".join(EXTRA))
                kind(item["number"])
                cells = [Cell("number", item["number"], "raw_id"),
                         Cell("title", label(item["title"]), "title")]
                # The adapter keeps unfamiliar columns intact. GeM owns their
                # interpretation. Sort keys to assign stable logical columns.
                for key in sorted(item.keys() - {"number", "title"}):
                    checkpoint()
                    cells.append(Cell(key, encode(item[key])))
                result.append(Row(pos, tuple(cells)))
            return Page(tuple(result), "gem")
        except (ValueError, RecursionError) as error:
            raise Unreadable() from error
