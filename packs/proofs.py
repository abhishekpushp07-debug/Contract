"""Independent fixture expectations and precise counterexamples for the saved index."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .report import _bundle, build, validate


FIRST = "packs.0.current.0."
SECOND = "packs.0.current.1."
DRAWING = "https://board.example/east/tenders/drawing.pdf"
SBD_SHA = "4b84ba40228c407eae7568039e7fac52ae097d1b7708c940eb6d4000a3bfeeb3"
BOQ_SHA = "deb4dc71ed467b29b81a2cfd70906094b2c2996ba0a53b3e87fe30be5071044b"
EXPECTED = {
    1: {"header.scope.reference": "HAR-071", "header.aliases.1.raw": "BR-0071", "packs.0.lot": "1"},
    2: {"header.qualifiers.round": "02", FIRST + "source_name": "plan-02.pdf"},
    3: {"packs.0.lot": "03", FIRST + "role": "nit", SECOND + "source_name": "BOQ_03.xlsx"},
    4: {"header.revision": 2, "header.delivery_revision": 3, "header.historical": True,
        FIRST + "publication_revision": 2, FIRST + "role": "nit"},
    5: {f"packs.{i}.current.0.lot": str(i + 1) for i in range(4)},
    6: {"packs.0.lot": "5", FIRST + "role": "nit"},
    7: {"packs.0.lot": "B", FIRST + "source_name": "BOQ_B.xlsx"},
    8: {"packs.0.lot": "2", FIRST + "role": "nit"},
    9: {FIRST + "role": "pre_bid_minutes", FIRST + "meeting_at": "2026-04-04T09:30:00Z"},
    10: {FIRST + "role": "specification", FIRST + "version": "R2", FIRST + "source_name": "spec-II.pdf"},
    11: {FIRST + "role": "drawing", FIRST + "availability": "link_only", FIRST + "official_url": DRAWING},
    12: {FIRST + "version": "R2", FIRST + "source_name": "BOQ-II.xlsx", FIRST + "sha256": BOQ_SHA},
    13: {"packs.0.history.0.version": "R1", "packs.0.history.0.source_name": "BOQ-I.xlsx",
         "packs.0.history.0.captured_at": "2026-04-07T12:00:01Z", "packs.0.history.0.superseded_by": "R2"},
    14: {SECOND + "access": "restricted", SECOND + "delivery.checks.0.display_title.reason": "expired",
         SECOND + "title": None, SECOND + "source_name": None, SECOND + "official_url": None,
         FIRST + "access": "official_source"},
    15: {FIRST + "access": "mirrored", SECOND + "access": "official_source",
         SECOND + "official_url": DRAWING, SECOND + "member": None,
         SECOND + "delivery.checks.0.mirror.status": "deny"},
    16: {FIRST + "access": "official_source", FIRST + "role": "drawing", FIRST + "official_url": DRAWING},
    17: {SECOND + "title": "Annexure C :: Mandatory", SECOND + "access": "unavailable",
         "packs.0.missing.0.role": "annexure", "packs.0.missing.0.references.0.coordinate.clause": "Clause 4"},
    18: {FIRST + "role": "sbd", FIRST + "sha256": SBD_SHA, "packs.0.bundle.members.0.sha256": SBD_SHA},
    19: {FIRST + "source_name": "terms.pdf", SECOND + "source_name": "TERMS.PDF",
         FIRST + "member": "item-001-terms.pdf", SECOND + "member": "item-002-terms.pdf"},
    20: {f"packs.0.current.{i}.role": role
         for i, role in enumerate(["nit", "sbd", "drawing", "boq", "clarification"])},
    21: {FIRST + "access": "official_source", SECOND + "access": "official_source", "packs.0.bundle": None},
    22: {FIRST + "generation.eligible": True, FIRST + "delivery.eligible": False,
         FIRST + "generation.expires_at": "2026-04-07T13:35:00Z",
         FIRST + "delivery.checks.0.mirror.reason": "withdrawn", "packs.0.bundle": None},
    23: {"header.generated_at": "2026-04-08T12:05:00Z", "header.revision": 7},
    24: {"header.restarted": True, "header.start_revision": 6, "header.generation_revision": 7,
         FIRST + "publication_revision": 7, SECOND + "publication_revision": 7,
         FIRST + "role": "boq", FIRST + "sha256": BOQ_SHA, FIRST + "version": "R2",
         SECOND + "role": "amendment", FIRST + "correction.id": "Add02",
         FIRST + "correction.after": "R2", FIRST + "correction.before": "R1"},
    25: {FIRST + "official_url": DRAWING, FIRST + "member": None, "packs.0.bundle": None},
    26: {"packs.0.missing.0.role": "boq", "packs.0.missing.0.lot": "1",
         "packs.0.missing.0.sha256": None, "packs.0.missing.0.requirement": "mandatory"},
}
OMIT = {
    2: "header.qualifiers.round", 4: "header.revision", 10: FIRST + "version",
    11: FIRST + "availability", 12: FIRST + "version", 13: "packs.0.history.0.captured_at",
    17: SECOND + "title", 20: "packs.0.current.4.access", 21: "packs.0.bundle",
    23: "header.generated_at", 25: FIRST + "official_url",
}


def _field(report, path):
    *parts, key = path.split(".")
    for part in parts:
        report = report[int(part) if isinstance(report, list) else part]
    return report, key


def _run(n, panel):
    bundles = {}
    decision = build(panel, deliver=lambda pack, data: bundles.update({pack: data}))
    packs = decision["packs"]
    require(len(packs) == (4 if n == 5 else 1), "Unexpected canonical count")
    for path, value in EXPECTED[n].items():
        node, field = _field(decision, path)
        require(encode(node[field]) == encode(value), "Unexpected " + path)
    counts = {3: 2, 14: 2, 15: 2, 17: 2, 19: 2, 20: 5, 21: 2, 24: 2, 26: 3}
    for pack in packs:
        rows = pack["current"]
        require(len(rows) == counts.get(n, 1), "Unexpected checklist size")
        require(all(r["lot"] == pack["lot"] and r["lot_id"] == pack["lot_id"]
                    and r["publication_revision"] == decision["header"]["revision"]
                    and r["access"] and r["references"][0]["source_sha256"] for r in rows), "Scope drift")
        if n == 5:
            require(rows[0]["role"] == "nit" and rows[0]["references"][0]["kind"] == "lot_event",
                    "Missing shared notice")
        if n == 24:
            require(rows[0]["correction"]["document_id"] == rows[1]["document_id"]
                    and rows[0]["correction"]["revision_id"] == rows[1]["revision_id"]
                    and rows[0]["correction"]["publication_revision"] == 7, "Mixed-time replacement")
        data = bundles.pop(pack["pack_id"], None)
        copies = [r for r in rows if r["access"] == "mirrored"]
        expected = 2 if n == 19 else int(n in (9, 10, 12, 13, 15, 18, 24))
        require(len(copies) == expected and bool(data) == bool(pack["bundle"]) == bool(expected),
                "Wrong archive count")
        if data:
            require(sha256(data).hexdigest() == pack["bundle"]["sha256"], "Wrong archive")
            with ZipFile(BytesIO(data)) as z:
                require(z.namelist() == [r["member"] for r in copies], "Wrong member names")
                for r in copies:
                    require(sha256(z.read(r["member"])).hexdigest() == r["sha256"], "Wrong bytes")
    require(not bundles, "Orphan bundle")
    return decision


def _control(n, panel, altered):
    pack = altered["packs"][0]
    rows = pack["current"]
    if n in OMIT or n == 16:
        path = FIRST + "references.0.source_sha256" if n == 16 else OMIT[n]
        node, key = _field(altered, path)
        del node[key]
        return path, "detached source" if n == 16 else "omitted fact"
    if n in (1, 24):
        if n == 1:
            altered["packs"].append(deepcopy(pack))
            return "packs", "duplicated canonical pack"
        rows.append(deepcopy(rows[0]))
        return "packs.0.current", "duplicated BOQ in corrected snapshot"
    if n in (3, 5, 6, 7, 8):
        request = deepcopy(panel)
        sibling = {3: "02", 5: "2", 6: "4", 7: "A", 8: "3"}[n]
        request["request"]["lots"] = [sibling]
        other = build(request)["packs"][0]
        require(other["lot_id"] != pack["lot_id"], "Sibling not distinct")
        borrowed = other["current"][-1]
        require(borrowed["role"] == {3: "boq", 5: "nit", 6: "sbd", 7: "boq", 8: "amendment"}[n],
                "Missing sibling example")
        rows.append(borrowed)
        return "packs.0.current", "ignored lot key and imported " + borrowed["role"] + " from " + sibling
    if n == 9:
        rows[0]["meeting_at"] = altered["header"]["generated_at"]
        return FIRST + "meeting_at", "processing time substituted for meeting"
    if n in (14, 22):
        path = SECOND + "delivery.display" if n == 14 else FIRST + "delivery.eligible"
        node, field = _field(altered, path)
        require(node[field] is False, "Missing denial")
        node[field] = True
        action = "display_title" if n == 14 else "mirror"
        node["checks"][0][action].update(status="allow", reason="public_default")
        return path, "replaced scoped denial with public default"
    if n == 15:
        wrong = deepcopy(panel)
        grant, = [g for g in wrong["terms"]["snapshots"][0]["rules"]
                  if g["class"] == "drawing" and g["action"] == "mirror"]
        grant["effect"] = "allow"
        data = []
        other = build(wrong, deliver=lambda _, body: data.append(body))["packs"][0]
        with ZipFile(BytesIO(data[0])) as archive:
            require(len(archive.namelist()) == 2 and other["current"][1]["member"] in archive.namelist(),
                    "Reversed mirror permission had no effect")
        pack["bundle"] = other["bundle"]
        return "packs.0.bundle.members", "reversed drawing grant and proposed the resulting archive"
    if n == 18:
        rows[0]["sha256"] = sha256(b"different SBD").hexdigest()
        return FIRST + "sha256", "substituted digest of different bytes"
    if n == 19:
        merged = {r["source_name"].casefold(): r for r in rows}
        pack["current"] = list(merged.values())
        by_digest = {o["source"]["digest"]: b64decode(o["source"]["body_b64"])
                     for t in panel["publications"][0]["timelines"] for o in t["observations"]}
        pack["bundle"], _ = _bundle([(r, by_digest[r["sha256"]]) for r in pack["current"]])
        return "packs.0.current", "combined records by folded member name"
    if n == 26:
        pack["missing"][0]["sha256"] = SBD_SHA
        return "packs.0.missing.0.sha256", "filled absent BOQ checksum from SBD"
    raise AssertionError("Unspecified counterexample")


def prove(n):
    panel = fixture(n)
    decision = _run(n, panel)
    altered = deepcopy(decision)
    path, action = _control(n, panel, altered)
    try:
        validate(panel, altered)
    except ValueError as error:
        require(str(error) == "Incorrect report." + path, "Unexpected rejection")
    else:
        raise AssertionError("Corruption went undetected")
    serialized = encode(panel)
    replay = _run(n, json.loads(serialized))
    require(encode(replay) == encode(decision), "Replay mismatch")
    return dict(case=f"P049.{n:02}", pocket=f"C049.{n - int(n > 14):02}", fixture=panel,
                expected=EXPECTED[n], input_sha256=sha256(serialized.encode()).hexdigest(),
                decision=decision, result="pass", replay="pass", mutation_detected=action + " at " + path)
