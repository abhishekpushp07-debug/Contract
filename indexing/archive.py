"""Reconstruct a Next archive from accepted editions of the bundled public traces."""
from pathlib import Path
from urllib.parse import urlsplit

from gazetteer.cli import _read
from identity.model import encode
from policy.model import require, rows
from sources.onboarding import _source_key

from .model import integer, project, scope, string

_ROOT = Path(__file__).resolve().parents[1]


def _public():
    return (_read(_ROOT / "data/sample.json"),
            _read(_ROOT / "sources/data/traces.json"),
            _read(_ROOT / "sources/data/originals.json"))


def _trace(source, tender_id, lot):
    records, traces, originals = source
    require(string(tender_id) in traces and tender_id in originals, "No public trace")
    string(lot)
    tender, = [t for t in records if t["id"] == tender_id]
    trace, original = traces[tender_id], originals[tender_id]
    require(tender["source"] == trace["noticeUrl"] and tender["reference"] == trace["reference"]
            and tender.get("issued", trace["issuedOn"]) == trace["issuedOn"]
            and [x["id"] for x in tender["lots"]] == original["lots"]
            and lot in original["lots"], "Archive identity mismatch")
    unit, = [x for x in tender["lots"] if x["id"] == lot]
    require("status" not in unit and unit["evidence"][0]["url"] == original["originalUrl"],
            "Unexpected founding record")
    issuer = urlsplit(trace["noticeUrl"])
    changes = [c for c in trace["changes"] if c["lot"] == lot]
    deadline = original["submissionIST"]
    for c, printed in zip(changes, unit["changes"], strict=True):
        require(c["from"] == printed["from"] == deadline and c["to"] == printed["to"]
                and c["url"] == printed["evidence"]["url"], "Broken citation chain")
        deadline = c["to"]
    require(unit["deadline"] == deadline, "Unverified sample deadline")
    for url in [original["originalUrl"], trace["noticeUrl"], *[c["url"] for c in changes]]:
        pointer = urlsplit(url)
        require(pointer.scheme == "https" and not pointer.username and pointer.netloc == issuer.netloc,
                "Unexpected citation origin")
    return unit, trace, original, changes


def _revision(source, tender_id, lot, version):
    unit, trace, original, changes = _trace(source, tender_id, lot)
    integer(version, 1, len(changes)+1)
    latest = changes[version-2] if version > 1 else None
    # The sample has no reviewed registry profile. Keep these archive-local
    # identifiers distinct from real publisher and tenant credentials.
    buyer = "host-" + urlsplit(trace["noticeUrl"]).hostname.replace(".", "-")
    source_id, tenant = "public_sample", "archive"
    row = dict(buyer=buyer, source_id=source_id, tenant=tenant,
               source_key=_source_key((buyer, source_id, tenant)), selector="notice",
               tender_id=tender_id, lot=lot, revision=version, title=unit["title"],
               reference=trace["reference"], estimate_inr=unit.get("estimate"),
               observed_at=latest["observedAt"] if latest else trace["instructionsObservedAt"],
               deadline=latest["to"] if latest else original["submissionIST"],
               warnings=[trace["qualification"]])
    row["evidence"] = dict(scope=scope(row), revision=version,
                           citation=latest["url"] if latest else original["originalUrl"])
    return row


def archive_revision(tender_id, lot, revision):
    """Version one is the founding notice, then one version per cited change."""
    return _revision(_public(), tender_id, lot, revision)


def archive(report):
    """Generate a detached Tender[] for the existing archive routes.

    Accept only complete latest corrections independently reproduced from the
    public sample. No arbitrary caller fields are copied into the website.
    """
    require(type(report) is dict and report.get("mode") == "offline" and
            report.get("tombstones") == [], "Expected an offline public sample projection")
    documents = rows(report.get("documents"), "documents")
    n = len(documents)
    require(n and report.get("counts") == dict(database=n, index=n, gap=0, outbox=n,
                                              pending=0, withheld=0), "Incomplete index")
    source = _public()
    seen = set()
    for doc in documents:
        require(type(doc) is dict, "Expected indexed document")
        tender_id, lot = doc.get("tender_id"), doc.get("lot")
        unit, _, original, changes = _trace(source, tender_id, lot)
        expected = project(_revision(source, tender_id, lot, len(changes)+1))
        require(encode(doc) == encode(expected) and expected["key"] not in seen,
                "Unrecognized, stale or duplicate public projection")
        seen.add(expected["key"])
        # Regenerate dates from the accepted ordered trace. The public labels
        # and notes are retained only from the checked-in editorial sample.
        labels = [c["evidence"] for c in unit["changes"]]
        unit["changes"] = []
        unit["deadline"] = original["submissionIST"]
        for change, label in zip(changes[:doc["revision"]-1], labels, strict=True):
            unit["changes"].append({"from": unit["deadline"], "to": change["to"], "evidence": label})
            unit["deadline"] = change["to"]
        require(unit["deadline"] == doc["deadline"], "Inconsistent reconstructed deadline")
    return source[0]
