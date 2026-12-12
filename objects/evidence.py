"""Check object provenance and evaluate scoped C005 permissions."""
from datetime import datetime, timedelta
from hashlib import sha256
import re

from budget.model import code, digest, fields
from policy.model import require
from rights import evaluate
from transfers import verify
from transfers.stream import CAP, unpack
from validators.metadata import stamp

MIME = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "zip": "application/zip",
    "bin": "application/octet-stream",
}


def checksum(data):
    return sha256(data).hexdigest()


def object_key(value):
    require(isinstance(value, str) and re.fullmatch("sha256:[0-9a-f]{64}", value), "Invalid key")
    return value


def _review(snapshots):
    require(isinstance(snapshots, list) and len(snapshots) <= 8, "Oversized history")
    for s in snapshots:
        require(isinstance(s["rules"], list) and len(s["rules"]) <= 16
                and len(s.get("robots", {}).get("disallow", [])) <= 32
                and len(s["id"]) <= 128, "Oversized policy")
        for rule in s["rules"]:
            require(len(rule["id"]) <= 128 and len(rule["path"]) <= 2048, "Invalid rule")


class Evidence:
    """An immutable transfer, a private name and reference-specific grant history."""

    def __init__(self, row):
        fields(row, "id name transfer url kind body_b64 digest policy", "algorithm")
        self.ref = row["id"]
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", self.ref)
                and row["kind"] in ("original", "extracted") and len(row["url"]) <= 2048, "Invalid reference")
        self.body = unpack(row["body_b64"], CAP)
        self.expected = checksum(self.body)
        self.key = "sha256:" + self.expected
        self.claim = row["digest"]
        object_key("sha256:" + self.claim)
        self.algorithm = row.get("algorithm")
        require(self.algorithm is None or self.algorithm == "sha256", "Unsupported algorithm")

        result = verify(row["transfer"])
        require(result["state"] == "verified" and result["manifest"]
                and result["route"]["url_sha256"] == checksum(row["url"].encode()),
                "Verified source and metadata required")
        receipt = result["history"][-1]
        require(receipt["sha256"] == self.expected and receipt["bytes"] == len(self.body)
                and receipt["reference"] == result["attempts"][-1]["reference"],
                "Transfer does not match object")
        self.binding = result["binding"]
        self.transfer_expires = row["transfer"]["grant"]["expires"]
        self.policy = row["policy"]
        fields(self.policy, "binding kind transfer_id snapshots", "operator_review")
        self.operator = code(self.policy["operator_review"]) if "operator_review" in self.policy else None
        require(self.policy["binding"] == self.binding and self.policy["kind"] == row["kind"]
                and self.policy["transfer_id"] == receipt["reference"], "Unbound policy")
        self.snapshots = self.policy["snapshots"]
        _review(self.snapshots)
        scope = result["route"]["scope"]
        identity = row["transfer"]["locator"]["history"][-1]["detail"]["request"]
        source = {k: code(identity[k]) for k in ("source_id", "tenant", "buyer")}
        # C005 timestamps have second precision. Round down for retention,
        # preserving exact transfer completion separately in the ledger.
        last = result["attempts"][-1]
        self.completed = datetime.fromisoformat(last["at"]) + timedelta(milliseconds=last["end_ms"])
        self.captured = datetime.fromisoformat(receipt["captured_at"])
        capture = stamp(self.captured.replace(microsecond=0))
        self.resource = dict(id=self.ref, owner=source["buyer"], url=row["url"], captured_at=capture)
        self.resource["class"] = scope["role"]
        self.kind = row["kind"]
        self.action = "mirror" if self.kind == "original" else "extract"
        at_capture = self.decisions(capture)
        mirror = at_capture["mirror"]
        if self.kind == "original" and mirror["status"] == "allow":
            self.resource["copy"] = dict(id=self.ref, captured_at=capture,
                                         snapshot=mirror["snapshot"], rule=mirror["active"][0])
        name = code(row["name"])
        claimed = MIME.get(name.rpartition(".")[2].lower()) if "." in name else None
        detected = MIME.get(receipt["detected"])
        capture_role = at_capture[self.action]
        self.reviewed = capture_role["status"] == "allow"
        self.matches = claimed == receipt["mime"]
        self.metadata = dict(id=self.ref, key=self.key, algorithm="sha256", digest=self.expected,
                             bytes=len(self.body), name=name, claimed_mime=claimed,
                             transfer_mime=receipt["mime"], detected=receipt["detected"],
                             detected_mime=detected,
                             kind=self.kind, scope=scope, **source, binding=self.binding,
                             transfer_id=receipt["reference"], captured_at=receipt["captured_at"],
                             policy_sha256=digest(self.policy), transfer_grant=result["grant_id"],
                             capture_grant=capture_role["snapshot"] if self.reviewed else None,
                             capture_rules=capture_role["active"])

    def decisions(self, now):
        requests = [dict(id=a, resource=self.ref, action=a, at=now)
                    for a in ("retain", "mirror", "extract", "link")]
        result = evaluate(dict(resources=[self.resource], snapshots=self.snapshots, requests=requests))
        return {row["action"]: row for row in result["decisions"]}

    def admission(self, now):
        if self.claim != self.expected:
            return "checksum_mismatch"
        if not self.algorithm:
            return "algorithm_required"
        d = self.decisions(now)
        if d["retain"]["status"] != "allow":
            return "retention_blocked"
        if self.kind == "extracted" and (not self.reviewed or d["extract"]["status"] != "allow"):
            return "extraction_blocked"
        return "eligible"

    def access(self, now, audience, review=None):
        d = self.decisions(now)
        role = d[self.action]
        if d["retain"]["status"] != "allow":
            reason = "retention_blocked"
        elif self.kind == "extracted" and audience != "operator":
            reason = "private_evidence"
        elif audience == "operator" and (not self.operator or review != self.operator):
            reason = "operator_review_required"
        elif not self.matches:
            reason = "mime_unresolved"
        elif role["status"] != "allow":
            reason = role["reason"]
        elif self.action == "mirror" and not role["manifest"]["local_url"]:
            reason = "missing_capture_grant"
        else:
            reason = "granted"
        # Bound signed access at each relevant known policy transition.
        transitions = [d["retain"]["retain_until"]]
        for s in self.snapshots:
            transitions.append(s["observed_at"])
            for rule in s["rules"]:
                if rule["action"] in ("retain", self.action):
                    transitions.extend([rule["start"], rule["end"], rule.get("withdrawn_at")])
        until = min((t for t in transitions if t and t > now), default=None)
        return dict(reason=reason, grant_version=role["snapshot"], rules=role["rules"],
                    action=self.action, purge_required=bool(role["purge"]), retain_rules=d["retain"]["active"],
                    link_allowed=d["link"]["status"] == "allow", limit=until)
