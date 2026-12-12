"""Compare an independent, scoped sample with active lots in the same visibility window."""
from policy.model import fields, require, rows
from validators.metadata import utc

from .access import ISSUER, STREAM, bounded, label
from .reader import roles


def _version_at(record, cutoff):
    """Use the latest version known at the audit, including an effective withdrawal."""
    for version in reversed(record["versions"]):
        evidence = version["evidence"]
        if evidence["observed_at"] <= evidence["received_at"] <= cutoff:
            return version
    return None


def compare(sample, scope, records, as_of):
    match_fields = f"{STREAM} {ISSUER} coverage"
    fields(sample, f"{match_fields} start end evidence observed_at notices")
    require(all(sample[k] == scope[k] for k in match_fields.split()), "Sample scope mismatch")
    require(utc(sample["start"]) < utc(sample["end"]) <= utc(sample["observed_at"])
            <= utc(as_of), "Invalid sample interval")
    label(sample["evidence"], "sample evidence", 512)
    lots = {}
    for record in records:
        version = _version_at(record, sample["observed_at"])
        if version is None or version["withdrawn"]:
            continue
        if sample["start"] <= version["visible_at"] < sample["end"]:
            lots[record["official_id"], record["lot"]] = version["attachments"]
    notices = rows(sample["notices"], "notices")
    bounded(len(notices), 1, 512)
    expected, gaps, unknown = set(), [], []
    for item in notices:
        fields(item, "official_id lot attachments")
        key = label(item["official_id"], "official_id"), label(item["lot"], "lot")
        require(key not in expected, "Repeated reference lot")
        expected.add(key)
        wanted = roles(item["attachments"])
        location = dict(official_id=key[0], lot=key[1])
        if wanted is None or (wanted and key in lots and lots[key] is None):
            unknown.append(location)
            continue
        for role in sorted(set(wanted) - set(lots.get(key) or [])):
            gaps.append(dict(location, role=role))
    issuer_ids = {k[0] for k in expected}
    feed_ids = {k[0] for k in lots}
    return dict(scope={k: scope[k] for k in match_fields.split()},
                window=dict(start=sample["start"], end=sample["end"], basis="visible_at"),
                evidence=sample["evidence"], observed_at=sample["observed_at"],
                reference_count=len(issuer_ids), feed_count=len(feed_ids),
                missing_ids=sorted(issuer_ids - feed_ids), intersection=len(issuer_ids & feed_ids),
                union=len(issuer_ids | feed_ids), missing_files=gaps,
                missing_file_count=None if unknown else len(gaps), unknown_attachments=unknown)
