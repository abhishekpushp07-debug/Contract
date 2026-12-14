"""R31 group 5 controls: per-lot anti-join, absence events, digest-grouped history, per-file outcomes, availability."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from v3.r31.core import Rejected


def reconcile(references, listed):
    """R31.21 Anti-join clause references to listed file IDs within each lot; any gap blocks a complete packet."""
    lots = sorted({r["lot"] for r in references} | {f["lot"] for f in listed})
    out = {}
    for lot in lots:
        wanted = {r["ref"] for r in references if r["lot"] == lot}
        have = {f["ref"] for f in listed if f["lot"] == lot}
        missing = sorted(wanted - have)
        out[lot] = {"referenced": sorted(wanted), "listed": sorted(have), "missing": missing,
                    "status": "incomplete" if missing else "complete"}
    return {"lots": out, "packet": "complete" if all(v["status"] == "complete" for v in out.values())
            else "incomplete"}


class AbsenceLog:
    """R31.22 Withdrawal needs an issuer citation; anything else absent is a missing observation pending evidence."""

    def __init__(self, path):
        self.path = Path(path)

    def events(self):
        if not self.path.exists():
            return []
        return [json.loads(x) for x in self.path.read_text("utf-8").splitlines()]

    def observe_absent(self, item, observed_at, withdrawal=None):
        citation = (withdrawal or {}).get("citation")
        if citation:
            event = {"item": item, "event": "withdrawn", "citation": citation, "issuer": withdrawal["issuer"]}
        else:
            event = {"item": item, "event": "missing", "status": "pending_evidence",
                     "uncited_withdrawal_claim": withdrawal is not None}
        event["observed_at"] = observed_at
        same = [e for e in self.events() if {k: v for k, v in e.items() if k != "observed_at"}
                == {k: v for k, v in event.items() if k != "observed_at"}]
        if same:
            return same[0]  # repeated observation: no duplicate event
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(event, sort_keys=True) + "\n")
        return event

    def summary(self):
        latest = {}
        for e in self.events():
            latest[e["item"]] = e
        return {"withdrawn": {k: v["citation"] for k, v in sorted(latest.items()) if v["event"] == "withdrawn"},
                "missing": sorted(k for k, v in latest.items() if v["event"] == "missing")}


def zip_members(data, max_members=32, max_bytes=1 << 20):
    """R31 Read a small packet ZIP in memory; member names are labels only, never paths."""
    with ZipFile(BytesIO(data)) as archive:
        infos = archive.infolist()
        if len(infos) > max_members or sum(i.file_size for i in infos) > max_bytes:
            raise Rejected("packet_too_large")
        names = [i.filename for i in infos]
        if len(set(names)) != len(names) or any("/" in n or "\\" in n for n in names):
            raise Rejected("unsupported_member_names")
        return [(i.filename, archive.read(i)) for i in infos]


def document_history(packet, doc_of):
    """R31.23 Group references by verified content digest; names become aliases, new bytes a new revision."""
    history, references = {}, []
    for name, body in zip_members(packet):
        if name not in doc_of:
            raise Rejected("unlisted_member", name=name)
        doc = doc_of[name]
        digest = sha256(body).hexdigest()
        references.append({"doc": doc, "name": name, "sha256": digest})
        revisions = history.setdefault(doc, [])
        found = next((r for r in revisions if r["sha256"] == digest), None)
        if found is None:
            revisions.append({"revision": len(revisions) + 1, "sha256": digest, "aliases": [name]})
        elif name not in found["aliases"]:
            found["aliases"].append(name)
    return {"history": history, "references": references}


def packet_outcomes(files, decisions, transfers):
    """R31.24 One outcome per file with a stage and reason code, so denials and transfer faults stay apart."""
    out = []
    for fid in files:
        d = decisions.get((fid, "retrieve"))
        if d is None or d["status"] != "allow":
            out.append({"file": fid, "stage": "policy", "reason": "policy_" + (d["reason"] if d else "no_decision")})
            continue
        result = transfers[fid]
        if result["state"] != "stored":
            out.append({"file": fid, "stage": "transfer", "reason": "transfer_" + result["reason"]})
        else:
            out.append({"file": fid, "stage": "stored", "reason": None})
    return out


def render(outcomes):
    return [f'{o["file"]}: ' + ("stored" if o["stage"] == "stored" else f'failed at {o["stage"]} ({o["reason"]})')
            for o in outcomes]


def availability(declared, verified_rows):
    """R31.25 Distinct declared IDs with a verified match; the rest are outstanding."""
    declared = sorted(set(declared))
    available = sorted({r["id"] for r in verified_rows if r["verified"] and r["id"] in declared})
    outstanding = sorted(set(declared) - set(available))
    return {"declared": len(declared), "available": len(available), "available_ids": available,
            "outstanding": outstanding, "complete": not outstanding}


def pack_label(reconciled, avail):
    """R31 A complete-pack label needs both no unmatched reference and no outstanding declared file."""
    missing = sorted({(lot, ref) for lot, v in reconciled["lots"].items() for ref in v["missing"]})
    complete = reconciled["packet"] == "complete" and avail["complete"]
    return {"label": "complete" if complete else "incomplete",
            "missing_references": [list(m) for m in missing], "outstanding": avail["outstanding"]}


def notice_report(listing, records, access, outcomes, reconciled, avail):
    """R31 Exit view: every listed file with version, access and outcome; missing and restricted shown explicitly."""
    by_ref = {o["file"]: o for o in outcomes}
    files = []
    for item, version in zip(listing["items"], records, strict=True):
        if item["locator"] != version["locator"]:
            raise Rejected("version_record_misaligned", locator=item["locator"])
        o = by_ref.get(item["ref"], {"stage": "not_attempted", "reason": None})
        files.append({"lot": item["lot"], "ref": item["ref"], "name": item["filename"],
                      "revision": version["revision"], "published": version["published_on"],
                      "link": item["link"], "access": access.get(item["ref"], "unknown"),
                      "stage": o["stage"], "reason": o["reason"]})
    label = pack_label(reconciled, avail)
    return {"notice": listing["notice"], "files": files,
            "restricted": sorted(f["ref"] for f in files if f["stage"] == "policy"),
            "unlinked": sorted(f["ref"] for f in files if f["link"] == "absent"),
            "failed": sorted(f["ref"] for f in files if f["stage"] == "transfer"),
            "missing": label["missing_references"], "outstanding": label["outstanding"], "label": label["label"]}


def disable_download(store_dir, stored, refs):
    """R31 Rollback: drop stored bytes for the named refs; their listing references stay as approved metadata."""
    removed, kept = [], {sha for ref, sha in stored.items() if ref not in refs}
    for ref in sorted(refs):
        path = Path(store_dir) / stored[ref]
        if path.exists() and stored[ref] not in kept:  # bytes shared with an unaffected file stay
            path.unlink()
            removed.append(ref)
    return removed
