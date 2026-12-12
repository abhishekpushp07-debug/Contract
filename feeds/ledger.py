"""Append versions only after a complete batch has passed all row and identity checks."""
from policy.model import require
from validators.metadata import utc

from .quality import compare


def read_history(report, source_key, supplier_id, lot):
    """Operator lookup for one supplier alias and lot, with predecessor verification."""
    for record in report["records"]:
        if (record["source_key"], record["supplier_id"], record["lot"]) != (source_key, supplier_id, lot):
            continue
        previous = None
        for version in record["versions"]:
            require("previous" in version and version["previous"] == previous, "Broken predecessor")
            previous = version["evidence"]["reference"]
        return record["versions"]
    return []


def read_delivery(report, sequence):
    """Reject contradictory operator decisions before exposing an import."""
    result = [d for d in report["deliveries"] if d["sequence"] == sequence]
    for delivery in result:
        if delivery["status"] == "applied":
            require(delivery.get("code") != "invalid_field", "Rejected field marked applied")
            require("code" not in delivery and delivery["changes"], "Invalid application")
    return result


def _version(scope, batch, row, observation, old):
    evidence = dict(sha256=batch["sha256"], sequence=batch["sequence"],
                    reference=observation["reference"], row=observation["fields"][0]["cell"]["row"],
                    received_at=batch["received_at"], observed_at=batch["observed_at"])
    origin = row["visible_at"] if scope["clock"] == "source_visibility" else batch["observed_at"]
    value = dict(title=observation["title"], amount=observation["amount"], emd=observation["emd"],
                 deadline=row["deadline"], visible_at=row["visible_at"], original_url=row["original_url"],
                 attachments=row["attachments"], withdrawn=row["action"] == "withdraw")
    if "zone" in row:
        value["zone"] = row["zone"]
    if old:
        comparable = {k: old[k] for k in value if k in old}
        if comparable == value and ("zone" in old) == ("zone" in value):
            return None
    return dict(value, evidence=evidence, previous=old["evidence"]["reference"] if old else None,
                action=row["action"], lag_seconds=int((utc(batch["received_at"]) - utc(origin)).total_seconds()))


class Ledger:
    def __init__(self, scope):
        self.scope = scope
        self.records = {}
        self.aliases = {}

    def apply(self, batch, rows, observations):
        staged, aliases = {}, {}
        for i, (row, obs) in enumerate(zip(rows, observations, strict=True), 1):
            supplier, official, lot = row["supplier_id"], obs["raw_id"], obs["lot"]
            key, alias = (supplier, lot), (official, lot)
            record = self.records.get(key)
            old = record["versions"][-1] if record else None
            if (key in staged or alias in aliases or self.aliases.get(alias, key) != key
                    or (record and record["official_id"] != official)):
                return dict(status="held", code="ambiguous_alias", row=i)
            if old and row["visible_at"] < old["visible_at"]:
                return dict(status="held", code="older_observation", row=i)
            if (not old and row["action"] != "upsert") or (
                    old and (row["action"] == "restore") != old["withdrawn"]
                    and row["action"] != "withdraw"):
                return dict(status="held", code="invalid_transition", row=i)
            version = _version(self.scope, batch, row, obs, old)
            if old and old["withdrawn"] and row["action"] == "withdraw" and version:
                return dict(status="held", code="conflicting_withdrawal", row=i)
            if not record:
                record = dict(source_key=self.scope["source_key"], supplier_id=supplier,
                              official_source=row["official_source"], issuer_tenant=row["issuer_tenant"],
                              official_id=official, lot=lot, versions=[])
            staged[key] = record, version
            aliases[alias] = key
        changes, warnings = [], []
        for key, (record, version) in staged.items():
            if version is None:
                continue
            self.records[key] = record
            record["versions"].append(version)
            ref = version["evidence"]["reference"]
            if version["original_url"] is None:
                warnings.append(dict(code="missing_original", reference=ref))
            if version["action"] == "upsert":
                kind = "corrected" if version["previous"] else "created"
            else:
                kind = version["action"]
            changes.append(dict(kind=kind, supplier_id=key[0], official_id=record["official_id"],
                                lot=key[1], reference=ref))
        self.aliases.update(aliases)
        return dict(status="applied" if changes else "unchanged", changes=changes, warnings=warnings)

    def project(self, report, panel):
        report["records"] = list(self.records.values())
        for record in report["records"]:
            version = record["versions"][-1]
            if not version["withdrawn"] and version["deadline"] and version["deadline"] < panel["as_of"]:
                report["warnings"].append(dict(code="stale_supplier_record",
                    supplier_id=record["supplier_id"], lot=record["lot"],
                    reference=version["evidence"]["reference"]))
        if "sample" in panel and report["status"] == "complete":
            report["quality"] = compare(panel["sample"], self.scope, report["records"], panel["as_of"])
