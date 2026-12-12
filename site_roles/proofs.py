"""Recompute each synthetic observation and require the intended control failure."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode
from .fixtures import fixture
from .oracle import EXPECTED, verify
from .resolver import resolve, select


FAILURE = (
    None, "source_field", "delivery_district", "clause", "office", "venue", "submission",
    "building", "station", "airport", "notice_fields", "ward", "block_matches", "native",
    "spelling", "lgd", "issue_boundary", "state_field", "corridors", "deliveries", "scope_field",
    "support", "contact", "selected", "disputed", "bihar_matches", "measured",
)


def _mutate(n, panel, decision):
    rows = decision["assertions"]
    row = rows[0]
    if n in (1, 3, 5, 10, 17, 20, 21, 22):
        del row["evidence"]
    elif n in (2, 4, 6, 7, 8, 9, 11, 15, 16):
        index = 1 if n == 8 else 0
        field = {2: "district", 4: "state_code", 6: "city", 7: "city", 8: "city", 9: "city",
                 11: "city", 15: "lgd", 16: "district"}[n]
        del rows[index]["place"][field]
    elif n == 12:
        # Reverse the district rejection, then issue the identical operator query.
        disputed = rows[1]
        disputed.update(status="verified", place=disputed["candidates"][0])
        decision["matches"] = select(decision, decision["query"])
    elif n == 13:
        row["raw"] = row["place"]["label"]
    elif n == 14:
        del row["observed"]
    elif n == 18:
        rows.append(deepcopy(row))
    elif n == 19:
        fields = panel["invitation"]["events"][0]["add"][0]["extra"]
        fields["delivery_states"] = fields["delivery_states"].replace(";", " and")
        return resolve(panel)
    elif n == 23:
        decision["matches"].clear()
    elif n == 24:
        rows.pop()
    elif n == 25:
        # Attribute the building to its namesake and re-run the original filter.
        row["place"]["ancestors"] = ["DB", "BR"]
        decision["matches"] = select(decision, decision["query"])
    elif n == 26:
        audit = decision["audit"]
        audit.update(measured=audit["correct"], precision=1.0)
    else:
        raise ValueError("Unknown control")
    return decision


def prove(n):
    panel = fixture(n)
    decision = resolve(deepcopy(panel))
    verify(n, decision)
    mutation = _mutate(n, deepcopy(panel), deepcopy(decision))
    reason = "Mismatch in " + FAILURE[n]
    try:
        verify(n, mutation)
    except AssertionError as error:
        if str(error) != reason:
            raise
    else:
        raise AssertionError("Undetected deliberate defect")
    second = resolve(deepcopy(panel))
    verify(n, second)
    if encode(second) != encode(decision):
        raise AssertionError("Unstable location resolution")
    return dict(case=f"P039.{n:02}", pocket=f"C039.{n-int(n > 13):02}",
                input_sha256=sha256(encode(panel).encode()).hexdigest(),
                fixture=panel, expected=deepcopy(EXPECTED[n]), decision=decision,
                mutation_detected=reason, result="pass", replay="pass")
