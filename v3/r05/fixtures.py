"""R05 synthetic fixtures (no real packages, private files, receipts or Bihar overlays)."""
import copy
import json
from pathlib import Path

from v3.r05.common import sha256_bytes

SYNTHETIC = True


# Group 1 ------------------------------------------------------------------
def lockfile():
    return {"name": "synthetic-site", "lockfileVersion": 3, "synthetic": True, "packages": {
        "": {"name": "synthetic-site", "version": "0.0.1"},
        "node_modules/alpha": {"version": "1.0.0", "integrity": "sha512-synthetic-alpha"},
        "node_modules/beta": {"version": "2.1.0", "integrity": "sha512-synthetic-beta"},
        "node_modules/@scope/gamma": {"version": "0.3.0", "integrity": "sha512-synthetic-gamma"},
        "node_modules/beta/node_modules/alpha": {"version": "0.9.0", "integrity": "sha512-synthetic-alpha-old"},
        "node_modules/delta-other-os": {"version": "1.0.0", "integrity": "sha512-synthetic-delta",
                                        "optional": True},
    }}


def cache():
    return [{"name": "alpha", "version": "1.0.0", "integrity": "sha512-synthetic-alpha"},
            {"name": "beta", "version": "2.1.0", "integrity": "sha512-synthetic-beta"},
            {"name": "@scope/gamma", "version": "0.3.0", "integrity": "sha512-synthetic-gamma"},
            {"name": "alpha", "version": "0.9.0", "integrity": "sha512-synthetic-alpha-old"}]


UNLISTED = {"name": "left-pad", "version": "1.3.0", "integrity": "sha512-synthetic-left-pad"}


def write_modules(root, extra=()):
    """Unpack the locked packages (and any extra names) as package.json stubs."""
    tree = {"node_modules/alpha": ("alpha", "1.0.0"), "node_modules/beta": ("beta", "2.1.0"),
            "node_modules/@scope/gamma": ("@scope/gamma", "0.3.0"),
            "node_modules/beta/node_modules/alpha": ("alpha", "0.9.0")}
    for name, version in extra:
        tree["node_modules/" + name] = (name, version)
    for rel, (name, version) in tree.items():
        d = Path(root) / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / "package.json").write_text(json.dumps({"name": name, "version": version}))
    hidden = Path(root) / "node_modules" / ".package-lock.json"
    hidden.write_text("{}")
    return Path(root)


EXAMPLE = "# SYNTHETIC public configuration example\nCONTRACT_ARCHIVE=sample\n"
SOURCES = {
    "lib/search.ts": "const file = process.env.CONTRACT_ARCHIVE === 'local' ? 'a' : 'b';\n"
                     "if (process.env.CONTRACT_SNAPSHOT) check();\n",
    "next.config.ts": "const local = process.env['CONTRACT_ARCHIVE'] === 'local';\n",
}
BUILD_PROVIDED = ("CONTRACT_SNAPSHOT",)
OPERATOR_SHELL = {"CONTRACT_ARCHIVE": "local", "LANG": "C.UTF-8", "ARCHIVE_MODE_HINT": "1"}

PUBLIC_FILES = ["package.json", "package-lock.json", "next.config.ts", "data/sample.json", "app/page.tsx"]
RUNTIME_FILES = ["node", "node_modules/next/package.json"]
REQUIRED_AT_START = ["package.json", "next.config.ts", "data/sample.json", "node",
                     "node_modules/next/package.json"]


def container(with_private=True):
    mounts = [{"name": "public-tree", "kind": "public", "files": list(PUBLIC_FILES)},
              {"name": "runtime", "kind": "runtime", "files": list(RUNTIME_FILES)}]
    if with_private:
        mounts.append({"name": "private", "kind": "private", "files": ["private/overlay.json"]})
    return {"synthetic": True, "image": "node-runtime.invalid", "mounts": mounts}


def archive_records():
    """Two synthetic replicas of public sample notices."""
    return [
        {"id": "syn-nit04", "reference": "NIT-04/2026-27", "title": "Construction of two public buildings",
         "synthetic": True,
         "lots": [{"id": "01", "deadline": "2026-06-10T15:00"}, {"id": "02", "deadline": "2026-06-22T15:00"}]},
        {"id": "syn-civil38", "reference": "38/Civil/D3/2026-27", "title": "Repair of a hostel block",
         "synthetic": True, "lots": [{"id": "works", "deadline": "2026-07-01T17:00"}]},
    ]


def service(records, swap=None):
    """A fake restored service: health is green; `swap` returns another record for one ID."""
    by_id = {r["id"]: r for r in records}

    def call(requested):
        target = swap.get(requested, requested) if swap else requested
        record = by_id.get(target)
        return 200, (200 if record else 404), copy.deepcopy(record) if record else {"error": "unknown"}
    return call


# Group 2 ------------------------------------------------------------------
PUBLIC_ACCOUNT = {"user": "web-public", "groups": ["web"]}
RESTORE_ACCOUNT = {"user": "restore-svc", "groups": ["restore"]}
AUDITOR = {"user": "audit-1", "groups": ["restore-readers"]}
OUTSIDER = {"user": "contractor-test", "groups": ["outsiders"]}


def restricted_root(extra_acl=()):
    node = {"owner": "restore-svc", "group": "restore", "mode": 0o750, "acl": list(extra_acl)}
    if extra_acl:
        node["mask"] = "r-x"
    return node


def staged_private():
    return {"overlay/bihar.patch": b"SYNTHETIC bihar overlay v2\n",
            "checkpoint/bihar.json": b'{"synthetic": true, "checkpoint": "BR-CP-2"}\n',
            "receipts/index.json": b'{"synthetic": true}\n'}


def manifest_for(staged):
    return {name: sha256_bytes(data) for name, data in staged.items()}


def restored_tree():
    return {"lib/bihar.ts": b"export const districts = 38; // synthetic\n",
            "data/bihar.json": b'{"synthetic": true, "rev": 1}\n'}


def checkpoint(restored, cp_id="BR-CP-2", staged=None):
    from v3.r05.private import tree_hash
    staged = staged or staged_private()
    return {"id": cp_id, "tree": tree_hash(restored), "file": "checkpoint/bihar.json",
            "digest": sha256_bytes(staged["checkpoint/bihar.json"]),
            "components": ["overlay/bihar.patch"], "synthetic": True}


def overlay(restored, cp_id="BR-CP-2", parent=None):
    from v3.r05.private import tree_hash
    return {"checkpoint": cp_id, "parent": parent or tree_hash(restored), "synthetic": True,
            "patches": {"data/bihar.json": b'{"synthetic": true, "rev": 2}\n'}}


def receipts():
    store = {"rcpt-7f1": b"SYNTHETIC receipt payload one", "rcpt-a02": b"SYNTHETIC receipt payload two",
             "rcpt-c93": b"SYNTHETIC receipt payload three"}
    index = {"rcpt-7f1": {"case": "C1", "sha256": sha256_bytes(store["rcpt-7f1"])},
             "rcpt-a02": {"case": "C2", "sha256": sha256_bytes(store["rcpt-a02"])},
             "rcpt-c93": {"case": "C3", "sha256": sha256_bytes(store["rcpt-c93"])}}
    cases = {"C1": "rcpt-7f1", "C2": "rcpt-a02", "C3": "rcpt-c93"}
    return cases, store, index


def private_root(grant=()):
    """Restricted recovery root; `grant` is applied as access and default ACL entries."""
    node = {"owner": "restore-svc", "group": "restore-readers", "mode": 0o750,
            "default_acl": [("group", "restore-readers", "r-x")] + list(grant), "default_mask": "r-x"}
    if grant:
        node["acl"] = list(grant)
        node["mask"] = "r-x"
    return node


# Group 3 ------------------------------------------------------------------
def sample_records():
    return [
        {"source": "portal-a.invalid", "notice_id": "N1", "revision": 1, "title": "Compound wall at college",
         "deadline": "2026-06-10T15:00"},
        {"source": "portal-a.invalid", "notice_id": "N1", "revision": 2,
         "title": "Boundary wall and gate at college", "deadline": "2026-06-17T15:00"},
        {"source": "portal-b.invalid", "notice_id": "N2", "revision": 1, "title": "Museum building works",
         "deadline": "2026-06-22T15:00"},
        {"source": "portal-b.invalid", "notice_id": "N3", "revision": 1, "title": "Hostel repair",
         "deadline": "2026-07-01T17:00"},
    ]


OUT_OF_SCOPE = {"source": "portal-c.invalid", "notice_id": "X9", "revision": 1,
                "title": "Out of scope notice", "deadline": "2026-08-01T12:00"}


def allowlist():
    from v3.r05.data import record_key
    return sorted(record_key(r) for r in sample_records())


def revisions():
    return [{"notice_id": "N1", "revision_id": "r1"}, {"notice_id": "N1", "revision_id": "r2"},
            {"notice_id": "N2", "revision_id": "r1"}]


def lots():
    return [{"notice_id": "N1", "revision_id": "r1", "lot": "01"},
            {"notice_id": "N1", "revision_id": "r1", "lot": "02"},
            {"notice_id": "N2", "revision_id": "r1", "lot": "01"}]


REUSED_LOT = {"notice_id": "N1", "revision_id": "r2", "lot": "01"}


def lot_export(rows):
    return {"%s|%s|%s" % (l["notice_id"], l["revision_id"], l["lot"]): [l["notice_id"], l["revision_id"]]
            for l in rows}


def search_bundle(with_segments=True):
    bundle = {"records": sample_records(), "synthetic": True}
    if with_segments:
        # Stale cached segment: still maps the superseded word to N1 and lacks N3.
        bundle["segments"] = [{"name": "seg-0001", "index": {"compound": ["N1"], "museum": ["N1", "N2"]}}]
    return bundle


SAMPLE_QUERIES = {"gate": ["N1"], "museum": ["N2"], "hostel repair": ["N3"], "college": ["N1"], "compound": []}


# Group 4 ------------------------------------------------------------------
REQUIRED_PATHS = ["schemas/notice.schema.json", "schemas/lot.schema.json", "data/sample.json",
                  "bin/indexer.bin", "bin/reader.bin"]


def binaries():
    return {"indexer.bin": bytes(range(256)) * 9, "reader.bin": b"\x7fSYN" + bytes(2000),
            "pdf.bin": b"SYNTHETIC" * 300}


def batch():
    return [{"source_key": "S1", "revision": 1, "body": {"title": "Wall", "deadline": "2026-06-10T15:00"}},
            {"source_key": "S1", "revision": 2, "body": {"title": "Wall and gate", "deadline": "2026-06-17T15:00"}},
            {"source_key": "S2", "revision": 1, "body": {"title": "Museum", "deadline": "2026-06-22T15:00"}}]


PRIOR = {"source_key": "S0", "revision": 1, "body": {"title": "Earlier batch", "deadline": "2026-05-01T12:00"}}


def original_sources(root):
    files = {"data/sample.json": b'[{"id": "syn-1", "synthetic": true}]\n',
             "schemas/notice.schema.json": b'{"type": "object"}\n',
             "lib/search.ts": b"export const synthetic = true;\n"}
    for rel, raw in files.items():
        p = Path(root) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    return Path(root)


# Group 5 ------------------------------------------------------------------
MARKS = {"install_start": 100.0, "install_end": 110.5, "service_start": 131.0, "first_lookup_ok": 131.75}


def observations():
    return [{"source": "portal-a.invalid", "observed": "2026-12-11T21:00:27+00:00"},
            {"source": "portal-a.invalid", "observed": "2026-12-12T02:30:00+05:30"},
            {"source": "portal-b.invalid", "observed": "2026-12-10T08:00:00Z"}]


CUTOFFS = {"portal-a.invalid": "2026-12-11T21:00:27Z", "portal-b.invalid": "2026-12-10T08:00:00Z"}


def api_run():
    return {"/api/v1/tenders": [["syn-nit04/01", "2026-06-10T15:00", ""],
                                ["syn-nit04/02", "2026-06-22T15:00", ""],
                                ["syn-civil38/works", "2026-07-01T17:00", ""]],
            "/api/v1/tenders/syn-nit04": [["syn-nit04/01", "2026-06-10T15:00", ""],
                                          ["syn-nit04/02", "2026-06-22T15:00", ""]],
            "/api/v1/tenders/syn-civil38": [["syn-civil38/works", "2026-07-01T17:00", ""]]}


RUNBOOK = {"synthetic": True, "steps": [{"run": "verify-manifest"}, {"run": "import-sample"},
                                        {"run": "rebuild-index"}]}
ALIAS_RUNBOOK = {"synthetic": True, "steps": [{"run": "verify-manifest"}, {"run": "rs"},
                                              {"run": "rebuild-index"}]}
OPERATOR_ONE = {"name": "operator-1", "aliases": {"rs": "import-sample"}}
OPERATOR_TWO = {"name": "operator-2", "aliases": {}}


def runbook_commands():
    def verify(state, inputs):
        state["verified"] = sorted(inputs)

    def import_sample(state, inputs):
        for r in sample_records():
            state["records"].append(dict(r))

    def rebuild(state, inputs):
        state["indexed"] = len(state["records"])
    return {"verify-manifest": verify, "import-sample": import_sample, "rebuild-index": rebuild}
