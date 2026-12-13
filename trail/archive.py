"""Read the public archive without fabricating capture bytes or site publication times."""

from datetime import date
from pathlib import Path
import re

from access.checks import time
from gazetteer.cli import _read
from identity.model import key
from indexing import archive_revision
from policy.model import require
from provenance import parse_time
from revisions.model import digest
from sources.trace import run


def _streams():
    archive = run()
    require(archive["result"] == "pass", "Archive disagreement")
    records = _read(Path(__file__).resolve().parents[1] / "data/sample.json")
    for item in archive["traces"]:
        tender_id = item["id"]
        trace = item["citations"]
        tender, = [r for r in records if r["id"] == tender_id]
        for lot in tender["lots"]:
            rows = []
            dates = [trace["issuedOn"]] + [
                c["issuedOn"] for c in trace["changes"] if c["lot"] == lot["id"]]
            citations = [lot["evidence"][0]] + [c["evidence"] for c in lot["changes"]]
            for version, (issued, label) in enumerate(zip(dates, citations, strict=True), 1):
                change = archive_revision(tender_id, lot["id"], version)
                pointer = change["evidence"]
                url = pointer["citation"]
                page = re.search(r"#page=([1-9][0-9]*)$", url)
                seen = change["observed_at"]
                require(page and url == label["url"] and date.fromisoformat(issued) <= time(seen).date(),
                        "Invalid archive citation")
                issuer_local = parse_time(change["deadline"])
                require(issuer_local["date"] and issuer_local["time"], "Missing deadline")
                rows.append(dict(revision=version, observed_at=seen, issued_on=issued,
                                 observation_id=key("citation", pointer["scope"], url, seen),
                                 previous=rows[-1]["deadline"] if rows else None,
                                 deadline=change["deadline"], issuer_local=issuer_local,
                                 url=url, page=int(page[1]), note=label["note"]))
            yield pointer["scope"], trace, rows


def archive_ids(tender_id, lot):
    """List bundled citation identifiers in issuer revision order for a selected lot."""
    for scope, _, rows in _streams():
        if (tender_id, lot) == (scope["tender_id"], scope["lot"]):
            return [r["observation_id"] for r in rows]
    raise ValueError("No reviewed archive lot")


def historical(observation_id, at):
    """Second-resolution archive checks are usable after their recorded second."""
    time(at)
    for scope, trace, rows in _streams():
        known = [r for r in rows if r["observed_at"] < at]
        if not any(row["observation_id"] == observation_id for row in known):
            continue
        sources = {name: dict(url=trace[name + "Url"], observed_at=trace[name + "ObservedAt"])
                   for name in ("notice", "instructions", "amendment")
                   if trace[name + "ObservedAt"] < at}
        full = [row["revision"] for row in known] == list(range(1, len(known) + 1))
        continuous = full and "notice" in sources and ("amendment" in sources or len(known) == 1)
        view = None
        if continuous:
            view = dict(tender_id=scope["tender_id"], lot=scope["lot"], revision=known[-1]["revision"],
                        fields=dict(deadline=known[-1]["deadline"]))
        return dict(status="archive" if continuous else "incomplete", scope=scope, as_of=at,
                    reference=trace["reference"], history=known, sources=sources,
                    observation_order=[r["revision"] for r in sorted(known, key=lambda r: r["observed_at"])],
                    snapshot=view, projection_sha256=digest([scope, known, view]),
                    warnings=["Archive citation seconds only. Actual site display time unknown.",
                              "Document bytes, signatures and historical software versions unavailable.",
                              "Issuer-local civil times. No UTC conversion or live bidding status."])
    return dict(status="unknown-observation")
