"""Read bounded, normalized listing transcripts through the shared adapter."""
from base64 import b64encode
from datetime import date, timedelta
from hashlib import sha256
import json
import re

from adapter import Cell, Page, Row, replay
from policy.model import fields, require, rows, text
from validators.metadata import utc


MAX_INPUT = 4 * 1024 * 1024
DAY = timedelta(days=1)


def encode(value):
    """Canonical bytes for the normalized transcript, not an original HTTP body."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def digest(value):
    return sha256(encode(value)).hexdigest()


def number(value, low=0, high=2_147_483_647):
    require(type(value) is int and low <= value <= high, "Expected a bounded integer")
    return value


def _day(value):
    day = date.fromisoformat(text(value, "date"))
    require(day.isoformat() == value and day < date.max, "Expected a calendar day")
    return day


def _label(value, limit=128):
    text(value, "label")
    require(value.isprintable() and len(value) <= limit and "://" not in value,
            "Expected short, plain text")
    return value


def _token(value):
    if value is not None:
        return sha256(_label(value, 512).encode()).hexdigest()


def _total(value):
    if value is None:
        return dict(value=None, precision="unknown")
    if isinstance(value, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,9})\+", value):
        return dict(value=number(int(value[:-1])), precision="lower_bound")
    return dict(value=number(value), precision="exact")


class Transcript:
    """A reviewed data format for transcribed listings with native IDs."""

    name = "listing-transcript"
    release = 1
    operations = ("listing",)
    mime = "application/json"
    pagination = True

    def parse(self, body, *, context, checkpoint):
        item = json.loads(body)
        fields(item, "access start through partition_by snapshot status order total cap "
                     "base size number terminal mode token next_token rows")
        require(item["access"] == "public", "Only approved public listings are supported")
        require(item["partition_by"] in ("issue_date", None), "Unsupported partition key")
        require(item["status"] in ("all", "open", None), "Unexpected status filter")
        require(item["order"] in ("newest", "oldest"), "Missing sort direction")
        require(item["mode"] in ("number", "cursor"), "Unknown page mechanism")
        require(type(item["terminal"]) is bool, "Missing terminal evidence")
        if item["mode"] == "number":
            require(item["token"] is item["next_token"] is None, "Token on numbered page")
        if item["snapshot"] is not None:
            _label(item["snapshot"])
        if item["cap"] not in (None, "none"):
            number(item["cap"], 1)
        start = _day(item["start"])
        end = _day(item["through"]) + DAY
        require(1 <= (end - start).days <= 366, "Window must span 1 to 366 days")
        self.meta = dict(start=start.isoformat(), end=end.isoformat(),
                         base=number(item["base"], 0, 1), size=number(item["size"], 1, 1000),
                         number=number(item["number"]), total=_total(item["total"]),
                         token_sha256=_token(item["token"]), next_sha256=_token(item["next_token"]))
        for key in ("order", "partition_by", "cap", "status", "snapshot", "terminal", "mode"):
            self.meta[key] = item[key]

        data = rows(item["rows"], "rows")
        require(len(data) <= 1000, "Page too large")
        result = []
        for index, entry in enumerate(data, 1):
            checkpoint()
            fields(entry, "id issued title")
            when = utc(entry["issued"])
            require(start <= when.date() < end, "Out-of-window issue time")
            result.append(Row(index, (
                Cell("Native ID", _label(entry["id"]), "raw_id"),
                Cell("Title", _label(entry["title"], 500), "title"),
                # The transcript keeps the issue time as a separate source column.
                Cell("Issued UTC", entry["issued"]),
            )))
        return Page(tuple(result), "listing", empty=not result)


def check_panel(panel):
    fields(panel, "identity request window", "partitions previous checkpoint")
    require(len(encode(panel)) <= MAX_INPUT, "Oversize reconciliation")
    fields(panel["identity"], "candidates links")
    for name in ("candidates", "links"):
        require(len(rows(panel["identity"][name], name)) == 1, "Expected one cited tenant")
    require(len(encode(panel["identity"])) <= 8192, "Oversize identity")
    fields(panel["request"], "buyer source_id tenant selector operation")
    require(panel["request"]["operation"] == "listing", "Expected listing operation")
    require(len(rows(panel.get("partitions", []), "partitions")) <= 366, "Too many partitions")
    require(len(rows(panel.get("previous", []), "previous")) <= 2, "Too many older scans")
    if "checkpoint" in panel:
        fields(panel["checkpoint"], "page tests")
        number(panel["checkpoint"]["page"])
        rows(panel["checkpoint"]["tests"], "tests")
    groups = [panel["window"], *panel.get("previous", []), *panel.get("partitions", [])]
    count = sum(len(rows(group, "scan")) for group in groups)
    require(count + len(panel.get("checkpoint", {}).get("tests", [])) <= 512,
            "Too many captures")


def read(panel, capture):
    fields(capture, "source_key url observed_at fetched_at processed_at sha256 body")
    source = {key: value for key, value in capture.items() if key != "body"}
    source.update(mime=Transcript.mime, body_b64=b64encode(encode(capture["body"])).decode())
    reader = Transcript()
    receipt = replay(dict(request=panel["request"], identity=panel["identity"], capture=source),
                     reader=reader)
    require(receipt["status"] in ("parsed", "empty"), "Unusable capture")
    # Issued UTC is the one source-specific cell beyond the adapter vocabulary.
    require(all(w["code"] == "unknown_column" and w["label"] == "Issued UTC"
                for w in receipt["warnings"]), "Unexpected parser warning")
    found = []
    for entry in receipt["observations"]:
        issued = entry["fields"][2]["raw"]
        require(issued <= source["observed_at"], "Future issue timestamp")
        found.append(dict(id=entry["raw_id"], title=entry["title"], issued=issued,
                          reference=entry["reference"]))
    ids = [item["id"] for item in found]
    return dict(reader.meta, source=receipt["source"], actual=len(ids), fingerprint=digest(ids),
                first=ids[0] if ids else None, last=ids[-1] if ids else None,
                observations=found)
