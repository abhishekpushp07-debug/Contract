"""Join dated manifests and file receipts by exact lot, revision and document."""
from collections import defaultdict

from policy.model import fields, require, rows
from telemetry.evidence import BOUNDARY, elapsed, token
from .evidence import distinct, failed

LOT = ("notice", "lot", "revision")
DOC = LOT + ("document",)


def _key(row):
    return tuple(token(row[name]) for name in LOT)


def _role(value):
    require(value in ("boq", "drawing", "sbd", "other", "unknown"), "Unknown document class")
    return value


def _reason(job):
    if job["outcome"] in BOUNDARY:
        return "gated"
    if job["status"] == 404:
        return "missing"
    if job.get("expired_link_review"):
        return "expired_link"
    if job["outcome"] in ("parsed", "confirmed_empty"):
        return "unverified"
    return "failed"


class Inventory:
    def __init__(self, evidence):
        self.scope = evidence
        self.roles = {}
        self.missing = {}
        self.manifests = {}
        self.attempts = defaultdict(list)
        self.failed = defaultdict(list)
        for manifest in evidence.items("manifests", 128):
            self._manifest(manifest)
        seen = set()
        for check in evidence.items("checks", 256):
            evidence.scoped(check, "trace_id notice lot revision document role", "receipt expired_link_review consent_gate_review")
            job = evidence.job(check["trace_id"], "documents")
            require(job["trace_id"] not in seen, "File trace reused")
            seen.add(job["trace_id"])
            key = _key(check) + (token(check["document"]),)
            self._register(key, check["role"])
            job["file"] = dict(zip(DOC, key), role=check["role"])
            if "consent_gate_review" in check:
                require(job["outcome"] == "access_boundary", "Conflicting consent review")
                job["consent_gate_review"] = token(check["consent_gate_review"])
            if "expired_link_review" in check:
                require(job["status"] == 410, "Conflicting expiry review")
                job["expired_link_review"] = token(check["expired_link_review"])
            if "receipt" in check:
                receipt = check["receipt"]
                fields(receipt, "citation sha256")
                require(job["outcome"] == "parsed" and job["rows"] == 1
                        and job["sha256"] == receipt["sha256"], "Unverified receipt")
                job["receipt"] = token(receipt["citation"])
                require(job["receipt"] not in seen, "Reused file receipt")
                seen.add(job["receipt"])
            else:
                # A page, an empty response or a parsed record alone is not a receipt.
                job["ok"] = False
                if failed(job):
                    self.failed[key].append((job["at"], _reason(job), job["trace_id"]))
            self.attempts[key].append(job)
        for key in self.roles:
            manifest = self.manifests.get(key[:3])
            if manifest:
                require(key[3] in manifest["published"], "File outside supplied manifest")
        self.unknown_extent = any(failed(job) and job["feed"] == "documents" and "file" not in job
                                  for job in evidence.events.values())

    def _register(self, key, role):
        require(self.roles.setdefault(key, _role(role)) == role, "File role conflict")
        require(len(self.roles) <= 256, "Too many files")

    def _manifest(self, item):
        self.scope.scoped(item, "notice lot revision observed_at citation published held")
        lot = _key(item)
        require(lot not in self.manifests, "Ambiguous manifest")
        at = self.scope.observed(item["observed_at"])
        docs = rows(item["published"], "published")
        require(0 < len(docs) <= 128, "Missing or excessive attachments")
        published = []
        for doc in docs:
            fields(doc, "document role")
            name = token(doc["document"])
            require(name not in published, "Repeated manifest file")
            published.append(name)
            self._register(lot + (name,), doc["role"])
        held = distinct(item["held"], 128) if item["held"] != [] else []
        require(set(held) <= set(published), "Unpublished inventory")
        missing = sorted(set(published) - set(held))
        self.manifests[lot] = dict(zip(LOT, lot), observed_at=at, citation=token(item["citation"]),
                                   published=published, held=held, missing=missing)
        for name in missing:
            key = lot + (name,)
            self.missing[key] = at
            self.failed[key].append((at, "missing_from_inventory", item["citation"]))

    def reconcile(self, replayed_at, ttl_minutes):
        gaps = []
        for key, failures in sorted(self.failed.items()):
            first = min(failures)[0]
            last, reason, _ = max(failures)
            checks = sorted(self.attempts[key], key=lambda j: j["at"])
            successes = [j for j in checks if j["ok"]]
            eligible = [j for j in successes if j["attempted_at"] > last and replayed_at
                        and j["attempted_at"] >= replayed_at and self.scope.permitted
                        and self.scope.in_window(j["attempted_at"]) and self.roles[key] != "unknown"]
            verified = None
            since = None
            for event in eligible:
                if not verified or elapsed(verified["at"], event["at"]) > ttl_minutes * 60:
                    since = event["ready"]
                verified = event
            stale = bool(verified and elapsed(verified["at"], self.scope.now) > ttl_minutes * 60)
            gaps.append(dict(zip(DOC, key), role=self.roles[key], first_failure=first,
                             last_failure=last, reason=reason, failures=len(failures),
                             evidence=[item[2] for item in sorted(failures)],
                             manifest_supplied=key[:3] in self.manifests,
                             last_reliable_at=successes[-1]["at"] if successes else None,
                             rechecked_at=verified["at"] if verified else None,
                             receipt=verified["receipt"] if verified else None,
                             recheck_trace=verified["trace_id"] if verified else None,
                             verified_since=since, stale=stale, unresolved=verified is None or stale))
        return gaps
