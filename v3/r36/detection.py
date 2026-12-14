"""R36 group 2: business projections, normalised snapshots, attachment digests and staged revisions."""
from pathlib import Path
import json
import shutil

from v3.r36.core import Rejected, digest, normal_date, sha

BUSINESS = ("tender", "authority", "title", "closing", "emd", "lots", "documents")
DATES = ("closing", "opening", "issued")


def projection(capture, rules=None):
    """R36.06 Only parsed business fields enter the revision hash; page decoration stays outside."""
    fields = {name: capture["fields"][name] for name in BUSINESS if name in capture["fields"]}
    if rules is not None:
        for name in set(fields) & set(DATES):
            reading = normal_date(fields[name], rules)
            fields[name] = {"value": reading["value"], "precision": reading["precision"]}
    return fields


class TenderRecords:
    """R36.06 One version per distinct business projection; alerts only for a new version."""

    def __init__(self, rules=None):
        self.rules = rules
        self.versions = {}
        self.alerts = []

    def observe(self, capture):
        fields = projection(capture, self.rules)
        stamp = digest(fields)
        history = self.versions.setdefault(capture["tender"], [])
        if history and history[-1]["hash"] == stamp:
            return None
        history.append({"version": len(history) + 1, "hash": stamp, "fields": fields})
        if len(history) > 1:
            self.alerts.append({"tender": capture["tender"], "version": len(history), "hash": stamp})
        return history[-1]


def snapshot(notice, rules):
    """R36.07 Typed notice snapshot: dates resolved by publisher rules, text whitespace-folded."""
    typed = {}
    for name, raw in sorted(notice.items()):
        if name in DATES:
            reading = normal_date(raw, rules)
            typed[name] = {"value": reading["value"], "precision": reading["precision"]}
        else:
            typed[name] = " ".join(str(raw).split())
    return typed


def snapshot_changes(old, new, rules):
    """R36.07 Compare typed snapshots field by field; equivalent date forms are not changes."""
    a, b = snapshot(old, rules), snapshot(new, rules)
    return [{"field": name, "before": a.get(name), "after": b.get(name)}
            for name in sorted(set(a) | set(b)) if a.get(name) != b.get(name)]


class AttachmentIndex:
    """R36.08/R36.09 Digest and filename histories indexed by source file reference, not by URL or name."""

    def __init__(self):
        self.refs = {}

    def observe(self, ref, url, filename, body, permitted):
        if permitted is not True:
            raise Rejected("download_not_permitted", ref=ref)
        stamp = sha(body)
        entry = self.refs.get(ref)
        if entry is None:
            self.refs[ref] = {"url": url, "filenames": [filename], "contents": [stamp]}
            return {"ref": ref, "events": ["baseline"], "sha256": stamp}
        events = []
        if filename != entry["filenames"][-1]:
            entry["filenames"].append(filename)
            events.append("renamed")
        if stamp != entry["contents"][-1]:
            entry["contents"].append(stamp)
            events.append("content_revision")
        if url != entry["url"]:
            entry["url"] = url
            events.append("moved")
        return {"ref": ref, "events": events, "sha256": stamp}


def _write_evidence(path, data):
    with open(path, "xb") as handle:
        handle.write(data)


class VerifiedStore:
    """R36.10 Stage a proposed diff with its evidence; advance the verified pointer only after commit."""

    def __init__(self, root):
        self.root = Path(root)
        self.pointer = {}

    def _dir(self, tender, version):
        return self.root / "versions" / tender / f"v{version}"

    def seed(self, tender, fields):
        path = self._dir(tender, 1)
        path.mkdir(parents=True)
        (path / "snapshot.json").write_text(json.dumps(fields, sort_keys=True))
        self.pointer[tender] = 1
        return 1

    def verified(self, tender):
        path = self._dir(tender, self.pointer[tender])
        return {p.name: p.read_bytes() for p in sorted(path.iterdir())}

    def propose(self, tender, diff, evidence, write_evidence=_write_evidence):
        current = self.pointer[tender]
        if (self._dir(tender, current) / "diff.json").exists():
            if json.loads((self._dir(tender, current) / "diff.json").read_text()) == diff:
                return {"tender": tender, "version": current, "new": False}
        if not evidence:
            raise Rejected("evidence_missing", tender=tender)
        staging = self.root / "staging" / f"{tender}-v{current + 1}"
        staging.mkdir(parents=True)
        try:
            (staging / "diff.json").write_text(json.dumps(diff, sort_keys=True))
            write_evidence(staging / "evidence.bin", evidence)
        except OSError:
            shutil.rmtree(staging)
            raise Rejected("evidence_write_failed", tender=tender) from None
        target = self._dir(tender, current + 1)
        staging.rename(target)
        self.pointer[tender] = current + 1
        return {"tender": tender, "version": current + 1, "new": True}
