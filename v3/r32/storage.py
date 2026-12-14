"""R32 group 1: private content storage keyed by SHA-256 with per-source access decisions."""
import hashlib
import os
from pathlib import Path

from .core import Rejected, sha, when

CHUNK = 64 * 1024
POLICIES = ("private-retained", "private-transient")
ACTIONS = ("read", "process", "publish")


def chunks(path, size=CHUNK):
    """R32.01 Yield the file in fixed-size blocks."""
    with open(path, "rb") as stream:
        while block := stream.read(size):
            yield block


def stream_digest(blocks):
    """R32.01 Incremental SHA-256 and byte count over the supplied blocks."""
    h, total = hashlib.sha256(), 0
    for block in blocks:
        h.update(block)
        total += len(block)
    return dict(sha256=h.hexdigest(), bytes=total)


def record_file(path, blocks=None, size=CHUNK):
    """R32.01 Record a digest from a chunked read (or from blocks a caller already streamed)."""
    return dict(stream_digest(chunks(path, size) if blocks is None else blocks), name=Path(path).name)


def confirm_file(path, recorded):
    """R32.01 An independent whole-file digest must equal the recorded digest and size."""
    with open(path, "rb") as stream:
        independent = hashlib.file_digest(stream, "sha256").hexdigest()
    size = os.stat(path).st_size
    if (independent, size) != (recorded["sha256"], recorded["bytes"]):
        raise Rejected("digest_mismatch", recorded=recorded["sha256"], independent=independent,
                       recorded_bytes=recorded["bytes"], file_bytes=size)
    return dict(recorded, confirmed=True)


class ContentStore:
    """R32.02-05 Write-once objects under a private root; sources hold their own grants."""

    def __init__(self, root):
        self.root = Path(root)
        (self.root / "objects").mkdir(parents=True, exist_ok=True)
        self.observations = []
        self.refs = {}
        self.writes = 0
        self.removed = []
        self.incidents = []

    def path(self, policy, digest):
        return self.root / "objects" / policy / digest

    def put(self, data, policy):
        """R32.03 Store bytes once per (policy, digest); identical bytes in one policy share an object."""
        if policy not in POLICIES:
            raise Rejected("unknown_policy", policy=policy)
        digest = sha(data)
        target = self.path(policy, digest)
        if target.exists():
            return digest
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = target.with_name(digest + ".partial")
        with open(staging, "xb") as stream:
            stream.write(data)
        os.chmod(staging, 0o444)
        os.link(staging, target)  # exclusive: never replaces an existing object
        os.unlink(staging)
        self.writes += 1
        return digest

    # R32.02 URL observations ------------------------------------------------------------
    def observe(self, capture_id, url, data, at, policy="private-retained"):
        """R32.02 Append one URL-to-digest observation; a repeated capture is not appended again."""
        digest = sha(data)
        for seen in self.observations:
            if seen["capture_id"] == capture_id:
                if (seen["url"], seen["sha256"], seen["at"]) != (url, digest, at):
                    raise Rejected("capture_conflict", capture_id=capture_id)
                return seen
        self.put(data, policy)
        entry = dict(seq=len(self.observations) + 1, capture_id=capture_id, url=url, at=at,
                     policy=policy, sha256=digest, bytes=len(data))
        self.observations.append(entry)
        return entry

    def versions(self, url):
        """R32.02 Every retained version of a URL, oldest first."""
        return [o for o in self.observations if o["url"] == url]

    def open_version(self, observation):
        """R32.02 Read the immutable object a version points at (verified)."""
        return self.verified(observation["policy"], observation["sha256"])

    # R32.03/04 source references and access decisions ----------------------------------
    def attach(self, source_id, data, policy, grant):
        """R32.03 Add a source reference with its own actions and retention deadline."""
        actions = sorted(set(grant["actions"]))
        if not set(actions) <= set(ACTIONS):
            raise Rejected("unknown_action", actions=actions)
        when(grant["expires_at"])
        digest = self.put(data, policy)
        ref = dict(source_id=source_id, sha256=digest, policy=policy, actions=actions,
                   expires_at=grant["expires_at"])
        existing = self.refs.get(source_id)
        if existing is not None and existing != ref:
            raise Rejected("source_conflict", source_id=source_id)
        self.refs[source_id] = ref
        return dict(ref)

    def revoke(self, source_id, action):
        """R32.22 Withdraw one action from a source's grant."""
        ref = self.refs[source_id]
        ref["actions"] = [a for a in ref["actions"] if a != action]

    def decide(self, source_id, action, now):
        """R32.03/04 Allow an action only through a live, granting source reference."""
        ref = self.refs.get(source_id)
        decision = dict(source_id=source_id, action=action, at=now,
                        sha256=ref["sha256"] if ref else None, allowed=False)
        if ref is None:
            reason = "unknown_source"
        elif when(now) >= when(ref["expires_at"]):
            reason = "retention_expired"
        elif action not in ref["actions"]:
            reason = "not_granted"
        else:
            reason, decision["allowed"] = "granted", True
        decision["reason"] = reason
        return decision

    def read(self, source_id, now, action="read"):
        """R32.04/05 Decide first, then return integrity-checked bytes."""
        decision = self.decide(source_id, action, now)
        if not decision["allowed"]:
            raise Rejected(decision["reason"], source_id=source_id, action=action)
        ref = self.refs[source_id]
        return self.verified(ref["policy"], ref["sha256"])

    def sweep(self, now):
        """R32.04 Remove an object once every source reference to it has expired."""
        pinned = {(o["policy"], o["sha256"]) for o in self.observations}
        groups = {}
        for ref in self.refs.values():
            groups.setdefault((ref["policy"], ref["sha256"]), []).append(ref)
        removed = []
        for key, refs in sorted(groups.items()):
            target = self.path(*key)
            live = any(when(now) < when(r["expires_at"]) for r in refs)
            if not live and key not in pinned and target.exists():
                target.unlink()
                removed.append(dict(policy=key[0], sha256=key[1], at=now))
        self.removed.extend(removed)
        return removed

    # R32.05 integrity before reuse -----------------------------------------------------
    def verified(self, policy, digest):
        """R32.05 Rehash the stored copy against its pinned digest before handing bytes on."""
        target = self.path(policy, digest)
        if not target.exists():
            raise Rejected("object_missing", sha256=digest)
        data = target.read_bytes()
        actual = sha(data)
        if actual != digest:
            incident = dict(reason="integrity_mismatch", policy=policy, pinned=digest, actual=actual)
            if incident not in self.incidents:
                self.incidents.append(incident)
            raise Rejected("integrity_mismatch", pinned=digest, actual=actual)
        return data
