"""Independent expectations, targeted faults and reproducible private decisions."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from .fixtures import fixture, notice
from .report import discover, lookup

EXPECTED = {
    1: dict(listing_evidence="listing", role="nit", filename="NIT.pdf",
            url="https://board.example/east/NIT.pdf"),
    2: dict(detail_evidence="detail", roles=["nit", "boq"], filename="BOQ_A.XLS",
            cell={"table": "detail", "row": 3, "column": 2}),
    3: dict(annexures=["See Annexure C"], role="annexure", state="expected_unlocated", url=None,
            outstanding=["annexure"]),
    4: dict(conditions_evidence="nit", clause="Clause 8", role="sbd", label="Departmental SBD"),
    5: dict(group_files={"1": ["lantern.pdf", "post.pdf", "wire.pdf"], "2": ["dock.pdf"]},
            bound=True, roles=["work_item"] * 4),
    6: dict(amendments=["Replacement form"], label="Replacement form", role="form",
            url="https://board.example/east/new.pdf"),
    7: dict(roles=["nit", "clarification"], origins=["nit", "pre_bid"], distinct=2),
    8: dict(drawings=["Drawings for foundations"], label="Drawings for foundations", filename=None, url=None,
            state="expected_unlocated", outstanding=["drawing"]),
    9: dict(price_schedules=["price.xlsx"], filename="price.xlsx", origin="detail"),
    10: dict(external_evidence="nit", issuer="Water ministry", role="external",
             url="https://water.example/manual/71"),
    11: dict(boq_evidence="nit", clause="Clause 4", role="boq", state="expected_unlocated"),
    12: dict(drawing_scope={"1": [], "2": ["drawing"]}, lot="2", bound=True),
    13: dict(label="Work item documents"),
    14: dict(filename="BOQ_A.XLS"),
    15: dict(published_size="130 KB"),
    16: dict(annexure_evidence="nit", page=9, line=3, role="annexure"),
    17: dict(first_seen_evidence="listing", state="first_seen", last_attempt=None,
             first_seen_at="2026-04-03T10:00:00Z"),
    18: dict(state="verified_retrieved", outcome="retrieved", obtained=1, digest_valid=True),
    19: dict(link_evidence="listing", state="link_only", access="official_link_only",
             url="https://board.example/east/prices.txt", obtained=0),
    20: dict(access="restricted", state="restricted", route="Office login", obtained=0),
    21: dict(url=None, state="expected_unlocated", outstanding=["annexure"]),
    22: dict(state="superseded", labels=["BOQ-I", "BOQ-II"], replacement=True,
             active=["BOQ-II"]),
    23: dict(last_success_at="2026-04-05T08:00:00Z", outcome="failed",
             attempt_at="2026-04-06T08:00:00Z", state="verification_failed", obtained=0),
    24: dict(outstanding=["boq"], roles=["sbd", "boq", "drawing"], obtained=2),
    25: dict(completeness="7/8", accessible=8, obtained=7, active_count=8),
    26: dict(official_route="Inspect at the division office", state="restricted",
             outstanding=["drawing"]),
}

DETACH = {1, 2, 4, 10, 11, 16, 17, 19}


CONTROL = (
    None, "listing_evidence", "detail_evidence", "annexures", "conditions_evidence",
    "group_files", "amendments", "roles", "drawings", "price_schedules", "external_evidence",
    "boq_evidence", "drawing_scope", "label", "filename", "published_size", "annexure_evidence",
    "first_seen_evidence", "state", "link_evidence", "access", "url", "state", "last_success_at",
    "outstanding", "completeness", "official_route",
)


def _facts(n, report, panel):
    docs = report["documents"]
    by_id = {d["document_id"]: d for d in docs}
    first = docs[1 if n == 2 else 0] if docs else {}
    ref = first["references"][0] if first else {}
    lots = report["lots"]
    group = lots[0]
    outstanding = group["outstanding"]

    def origin(doc):
        loc = doc["references"][0].get("evidence", {})
        source = report["sources"].get(loc.get("source_id"), {})
        for family in ("listings", "details", "notices"):
            for saved in panel.get(family, []):
                capture = saved["capture"]
                if (all(source.get(k) == capture[k] for k in ("source_key", "url", "observed_at"))
                        and source.get("sha256") == sha256(b64decode(capture["body_b64"])).hexdigest()
                        and ("cell" in loc or all(k in loc for k in ("page", "line", "clause")))):
                    return source["kind"]
        return None

    def label(doc):
        return doc["references"][0].get("label")

    groups = {g["lot"]: [by_id[i] for i in g["expected"]] for g in lots}
    bound = all(by_id[i]["lot_id"] == g["lot_id"] and by_id[i]["lot"] == g["lot"]
                for g in lots for i in g["expected"])
    roles = [d.get("role") for d in docs]
    attempt = first.get("last_attempt") or {}
    source = origin(first) if first else None
    facts = dict(first)
    facts.update({k: v for k, v in ref.items() if k != "access"})
    facts.update(ref.get("evidence", {}))
    if n in DETACH:
        facts[CONTROL[n]] = source
    facts.update(origin=source, origins=[origin(d) for d in docs], roles=roles,
                 distinct=len(by_id), labels=[label(d) for d in docs], bound=bound,
                 annexures=[label(d) for d in docs if d["role"] == "annexure"],
                 drawings=[label(d) for d in docs if d["role"] == "drawing"],
                 amendments=[label(d) for d in docs if origin(d) == "amendment"],
                 price_schedules=[d["references"][0]["filename"] for d in docs
                                  if d["role"] == "price_schedule"],
                 group_files={k: [d["references"][0].get("filename") for d in rows]
                              for k, rows in groups.items()},
                 drawing_scope={k: [d.get("role") for d in rows] for k, rows in groups.items()},
                 replacement=len(docs) == 2 and first["superseded_by"] == docs[1]["document_id"],
                 active=[label(d) for d in groups["1"]], active_count=len(group["expected"]),
                 obtained=len(group["obtained"]), outstanding=[d["role"] for d in outstanding],
                 official_route=outstanding[0].get("official_route") if outstanding else None,
                 completeness=group["accessible_completeness"], accessible=group["accessible_expected"],
                 outcome=attempt.get("outcome"), attempt_at=attempt.get("at"),
                 digest_valid=attempt.get("sha256") == sha256(b"Harbour lights\nBOQ\n").hexdigest())
    return facts


def verify(n, report, panel):
    actual = _facts(n, report, panel)
    for fact, expected in EXPECTED[n].items():
        if fact not in actual or encode(actual[fact]) != encode(expected):
            raise AssertionError("Incorrect " + fact)


def _mutate(n, panel, report):
    docs, group = report["documents"], report["lots"][0]
    first = docs[1 if n == 2 else 0]
    occurrence = first["references"][0]
    if n in DETACH:
        del occurrence["evidence"]
    elif n in (3, 6, 8, 9):
        docs.remove(first)
        group["expected"].remove(first["document_id"])
        group["outstanding"].clear()
    elif n == 5:
        # Faulty join drops the lot key and includes a real sibling result.
        sibling_id = report["lots"][1]["expected"][0]
        sibling = lookup(panel, "2", sibling_id)
        group["expected"].append(sibling["document_id"])
    elif n == 7:
        panel["notices"] = [notice("Group 1 | Clause 1 | NIT and pre-bid replies"
                                   " | url=https://board.example/east/invitation.txt")]
        return discover(panel)
    elif n == 12:
        # Lose the group-only restriction and report the drawing in both groups.
        group["expected"].append(first["document_id"])
    elif n in (13, 14, 15):
        field = {13: "label", 14: "filename", 15: "published_size"}[n]
        occurrence[field] = occurrence[field].casefold()
    elif n == 18:
        del first["state"]
    elif n == 20:
        first.update(access="public", state="first_seen", route=None)
    elif n == 21:
        first["url"] = "https://board.example/east/default.pdf"
    elif n == 22:
        first["state"] = ""
    elif n == 23:
        del first["last_success_at"]
    elif n == 24:
        group["outstanding"].clear()
    elif n == 25:
        count = len(group["obtained"])
        group.update(accessible_expected=count, accessible_completeness=f"{count}/{count}")
    elif n == 26:
        del group["outstanding"][0]["official_route"]
    else:
        raise ValueError("Missing control")
    return report


def prove(n):
    panel = fixture(n)
    decision = discover(deepcopy(panel))
    verify(n, decision, panel)
    mutant = _mutate(n, deepcopy(panel), deepcopy(decision))
    reason = "Incorrect " + CONTROL[n]
    try:
        verify(n, mutant, panel)
    except AssertionError as error:
        if str(error) != reason:
            raise
    else:
        raise AssertionError("Undetected manifest defect")
    second = discover(deepcopy(panel))
    verify(n, second, panel)
    if encode(second) != encode(decision):
        raise AssertionError("Manifest replay changed")
    return dict(case=f"P041.{n:02}", pocket=f"C041.{n-int(n > 24):02}",
                fixture=panel, input_sha256=sha256(encode(panel).encode()).hexdigest(),
                expected=deepcopy(EXPECTED[n]), decision=decision, mutation_detected=reason,
                result="pass", replay="pass")
