"""Check original role expectations and reject one targeted fault per example."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from .classify import classify, validate
from .fixtures import fixture, panel, pdf

EXPECTED = {
    1: dict(roles=["nit"], title="Notice Inviting Tender"),
    2: dict(roles=["short_notice"], title="Short Tender Advertisement"),
    3: dict(detailed_source=[1, "Detailed Notice Inviting Tender"], roles=["detailed_notice"]),
    4: dict(roles=["sbd"], title="Standard Bidding Document"),
    5: dict(roles=["specific_conditions"], title="Particular Conditions of Contract"),
    6: dict(roles=["boq"], priced=True, item=["Fit lamp", "8", "790"]),
    7: dict(roles=["commercial_bid_form"], priced=False),
    8: dict(roles=["specification"], title="Material and Testing Requirements"),
    9: dict(roles=["drawing"], origin="title_block", scale="Scale: 1:200"),
    10: dict(roles=["eligibility_annexure"], title="Turnover Affidavit"),
    11: dict(meeting_at="2026-04-02T08:30:00Z", roles=["pre_bid_minutes"]),
    12: dict(roles=["corrigendum"], title="Addendum"),
    13: dict(roles=["letter_of_award"], title="Letter of Acceptance"),
    14: dict(conflicting_labels=["BOQ", "Standard Bidding Document"], roles=["sbd"], review=True),
    15: dict(cover=[1, "Technical Specifications"], roles=["specification"]),
    16: dict(candidates=["sbd", "specific_conditions"], entries=[["sbd", "SBD", 2],
             ["specific_conditions", "Special Conditions", 3]], roles=[], review=True),
    17: dict(quantity_source=[1, "Quantities", ["Work item", "Quantity", "Unit rate"]],
             roles=["boq"], item=["Fit lamp", "8", "790"]),
    18: dict(roles=["drawing"], origin="title_block", title="Title block: Site Plan"),
    19: dict(roles=["nit"], filename="001.pdf", title="NIT"),
    20: dict(native_title="संक्षिप्त निविदा सूचना", filename="संक्षिप्त निविदा सूचना.pdf",
             candidates=["short_notice"], review=True),
    21: dict(roles=["nit", "specific_conditions"], pages=[[1, "nit"], [2, "specific_conditions"]],
             format="pdf", count=1),
    22: dict(roles=[], candidates=[], status="unknown", review=True, filename="forms.pdf"),
    23: dict(issuer_label="Tender Paper", roles=["nit"]),
    24: dict(sheet_identity=[2, "Lantern rates"], roles=["boq"], origin="sheet"),
    25: dict(priced=False, roles=["eligibility_annexure"], filename="Eligibility.xlsx", origin="sheet"),
    26: dict(accuracy="9/10", reviewed=10, correct=9, distinct=10, matches=[True]*9+[False]),
}

FAULTS = {
    3: "detached detailed notice source", 11: "processing clock substituted for meeting time",
    14: "missing portal conflict", 15: "detached cover", 16: "missing special conditions candidate",
    17: "detached quantity table", 18: "reversed drawing decision", 20: "erased native title",
    21: "combined headings", 22: "unsupported default role", 23: "missing issuer label",
    24: "detached sheet identity", 25: "missing BOQ exclusion", 26: "matched subset denominator",
}


def _facts(source, report):
    docs = report["documents"]
    doc = docs[0]
    evidence = doc["evidence"]
    first = evidence[0] if evidence else {}
    ref = doc["references"][0]
    receipt = source["manifest"]["reviews"][0]["attempts"][-1]
    digest = sha256(b64decode(receipt["body_b64"])).hexdigest()
    bound = [e for e in evidence if e.get("sha256") == digest and e.get("retrieved_at") == receipt["at"]]
    raw = first.get("raw")
    origin = first.get("kind")
    cover = [first.get("page"), raw] if first in bound and origin == "cover" else None
    sheet = [first.get("sheet"), first.get("name")] if first in bound and origin == "sheet" else None
    conflict = doc["conflicts"][0] if doc["conflicts"] else {}
    labels = [conflict.get("label"), raw] if (conflict.get("reference_id") == ref["reference_id"]
             and conflict.get("label") == ref.get("label") and "portal_role_conflict" in doc["warnings"]) else None
    audit = report["audit"]
    return dict(roles=doc.get("roles"), title=raw, origin=origin, cover=cover, detailed_source=cover,
                priced=doc.get("pricing_boq_supported"), item=first.get("sample"), scale=first.get("scale"),
                meeting_at=first.get("meeting_at"), conflicting_labels=labels,
                review=doc["needs_review"] and doc["document_id"] in report["review_queue"],
                candidates=doc["candidates"], entries=[[e["role"], e["raw"], e["line"]] for e in bound
                                                       if e["kind"] == "contents"],
                quantity_source=sheet + [first.get("headers")] if sheet else None, sheet_identity=sheet,
                filename=ref.get("filename"), native_title=raw if origin == "filename" else None,
                pages=[[e.get("page"), e["role"]] for e in bound], count=len(docs), format=doc["format"],
                status=doc["status"], issuer_label=ref.get("label"), accuracy=audit["accuracy"],
                reviewed=audit["reviewed"], correct=audit["correct"],
                distinct=len({result["document_id"] for result in audit["results"]}),
                matches=[result["matched"] for result in audit["results"]])


def verify(n, source, report):
    actual = _facts(source, report)
    for key, value in EXPECTED[n].items():
        if encode(actual[key]) != encode(value):
            raise AssertionError("Incorrect " + key)
    for doc in report["documents"]:
        cited = {e["role"] for e in doc["evidence"] if not e.get("candidate")
                 and e["sha256"] == doc["last_attempt"]["sha256"]}
        if cited != set(doc["roles"]):
            raise AssertionError("Unbound role")


def _mutate(n, report):
    doc = report["documents"][0]
    if n in (3, 15, 17):
        doc["evidence"].clear()
    elif n == 11:
        doc["evidence"][0]["meeting_at"] = report["processed_at"]
    elif n == 14:
        doc["conflicts"].clear()
    elif n == 16:
        doc["candidates"].remove("specific_conditions")
    elif n == 18:
        doc.update(roles=[], status="unknown", needs_review=True)
    elif n == 20:
        doc["evidence"][0]["raw"] = ""
    elif n == 21:
        # Feed the classifier a collapsed extraction, losing the second heading boundary.
        joined = " and ".join(e["raw"] for e in doc["evidence"])
        return classify(panel(("Tender Paper", "combined.pdf", pdf([joined]))))
    elif n == 22:
        doc["roles"] = ["commercial_bid_form"]
    elif n == 23:
        del doc["references"][0]["label"]
    elif n == 24:
        del doc["evidence"][0]["sheet"]
    elif n == 25:
        del doc["pricing_boq_supported"]
    elif n == 26:
        correct = report["audit"]["correct"]
        report["audit"].update(reviewed=correct, accuracy=f"{correct}/{correct}")
    else:
        doc["roles"].clear()
    return report


def prove(n):
    source = fixture(n)
    decision = classify(deepcopy(source))
    verify(n, source, decision)
    mutant = _mutate(n, deepcopy(decision))
    expected_failure = "Incorrect " + next(iter(EXPECTED[n]))
    try:
        verify(n, source, mutant)
    except AssertionError as error:
        if str(error) != expected_failure:
            raise
    else:
        raise AssertionError("Missed targeted fault")
    if n == 18:
        try:
            validate(source, mutant)
        except ValueError as error:
            if str(error) != "Supported roles differ from evidence":
                raise
        else:
            raise AssertionError("Operator accepted reversed drawing decision")
    second = validate(deepcopy(source), decision)
    verify(n, source, second)
    fault = FAULTS.get(n) or "missing role " + EXPECTED[n]["roles"][0]
    return dict(case=f"P042.{n:02}", pocket=f"C042.{n-int(n > 15):02}",
                fixture=source, input_sha256=sha256(encode(source).encode()).hexdigest(),
                expected=deepcopy(EXPECTED[n]), decision=decision, mutation_detected=f"{fault} ({expected_failure})",
                result="pass", replay="pass")
