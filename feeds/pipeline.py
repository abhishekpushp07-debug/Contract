"""Reconstruct an approved local supplier stream in receipt order, without external state."""
from base64 import b64decode, b64encode
from hashlib import sha256
import json
import re

from adapter import replay
from adapter.contract import MAX_BYTES
from policy.model import require

from .access import SCOPE, bind, permissions
from .ledger import Ledger
from .reader import DeliveryReader

PANEL_LIMIT = 2 * 1024 * 1024


def _ingest(panel, scope, item, receipt, ledger, sequence, seen):
    encoded = item["body_b64"]
    require(isinstance(encoded, str) and 0 < len(encoded) <= 4 * ((MAX_BYTES + 2) // 3),
            "Unsupported delivery size")
    body = b64decode(encoded, validate=True)
    require(len(body) <= MAX_BYTES and b64encode(body).decode() == encoded, "Invalid delivery bytes")
    require(isinstance(item["sha256"], str) and re.fullmatch("[a-f0-9]{64}", item["sha256"]),
            "Missing supplier checksum")
    receipt["actual_sha256"] = digest = sha256(body).hexdigest()
    if digest != item["sha256"]:
        return dict(status="held", code="checksum")
    number = item["sequence"]
    signature = tuple(item[k] for k in ("sha256", "schema", "format", "encoding", "count", "observed_at"))
    if number in seen:
        if seen[number] == signature:
            return dict(status="duplicate")
        return dict(status="held", code="sequence_conflict")
    if number != sequence:
        if number < sequence:
            return dict(status="held", code="prior_sequence")
        return dict(status="held", code="sequence_gap", missing=dict(first=sequence, last=number - 1))
    if seen and item["observed_at"] < seen[number - 1][-1]:
        return dict(status="held", code="older_batch")
    request = {k: scope[k] for k in SCOPE.split()}
    reader = DeliveryReader(scope, item)
    capture = dict(source_key=scope["source_key"], url=scope["url"], mime=reader.mime,
                   body_b64=encoded, sha256=digest, observed_at=item["observed_at"],
                   fetched_at=item["received_at"], processed_at=panel["as_of"])
    report = replay(dict(identity=panel["identity"], request=dict(request, operation="listing"),
                         capture=capture), reader=reader)
    receipt.update(reader.facts)
    if reader.error:
        return reader.error
    if report["status"] not in ("parsed", "empty") or report["warnings"]:
        return dict(status="held", code=report["status"] if not report["warnings"] else "adapter_warning")
    receipt["parser"] = report["source"]["parser_version"]
    outcome = ledger.apply(item, reader.rows, report["observations"])
    if outcome["status"] in ("applied", "unchanged"):
        seen[number] = signature
    return outcome


def import_batches(panel):
    """Replay a bounded history. A fresh call uses only the supplied evidence."""
    encoded = json.dumps(panel, ensure_ascii=False, sort_keys=True, allow_nan=False,
                         separators=(",", ":")).encode("utf-8")
    require(len(encoded) <= PANEL_LIMIT, "Panel too large")
    scope = bind(panel)
    sequence = panel["first_sequence"]
    receipts = []
    report = dict(panel_sha256=sha256(encoded).hexdigest(), scope=scope, as_of=panel["as_of"],
                  fetch_allowed=False, redistribution=False,
                  status="complete", deliveries=receipts, next_sequence=sequence,
                  records=[], quality=None, warnings=[])
    for item in panel["deliveries"]:
        receipts.append(dict(sequence=item["sequence"], access=permissions(panel, scope, item),
                             status="blocked", changes=[]))
    # Never release a partial history assembled from unauthorized deliveries.
    if not all(r["access"]["permitted"] for r in receipts):
        report["status"] = "blocked"
        report["warnings"].append(dict(code="internal_rights_required"))
        return report
    report["retain_until"] = min(d["access"]["retain_until"] for d in receipts)
    ledger = Ledger(scope)
    seen = {}
    for item, receipt in zip(panel["deliveries"], receipts):
        receipt.update({k: v for k, v in item.items() if k != "body_b64"})
        receipt.update(_ingest(panel, scope, item, receipt, ledger, sequence, seen))
        if receipt["status"] in ("applied", "unchanged"):
            sequence += 1
        elif receipt["status"] != "duplicate":
            report["status"] = "review"
    report["next_sequence"] = sequence
    ledger.project(report, panel)
    return report
