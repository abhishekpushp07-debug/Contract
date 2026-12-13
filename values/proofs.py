"""Independent expected readings and deliberate errors for offline reproduction."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .report import replay, validate


EXPECTED = {
    1: dict(estimate=[dict(amount="125000", currency="INR", raw="₹1,25,000")]),
    2: dict(estimate=[dict(amount="12500000", currency="INR", unit="crore", currency_origin="assumed")]),
    3: dict(estimate=[dict(amount="4800", currency="USD", currency_origin="stated")]),
    4: dict(rate=[dict(amount="12.500", scale=3, original_decimal="12.500")]),
    5: dict(fee=[dict(amount="500", currency="INR")], emd=[dict(amount="5000", currency="INR")]),
    6: dict(estimate=[dict(amount="1000000", label="Estimated", currency="INR")],
            award=[dict(amount="800000", label="Awarded", currency="INR")]),
    7: dict(security=[dict(state="percentage", percent="2", base=None, amount=None)]),
    8: dict(emd=[dict(state="conditional", eligibility="MSME", amount=None)]),
    9: dict(estimate=[dict(state="range", amount=None, minimum="2000000", maximum="2500000",
                           currency="INR")]),
    10: dict(rate=[dict(state="basis_only", tax_basis="net", tax_wording="excluding GST", amount=None)]),
    11: dict(purchase_end=[dict(date="2026-11-12", precision="day", raw="१२ नवंबर २०२६")]),
    12: dict(purchase_end=[dict(date="2026-02-13", order="DMY", precision="day")]),
    13: dict(submission_end=[dict(state="ambiguous", date=None, utc=None)]),
    14: dict(submission_end=[dict(utc_time="09:30", time="15:00", zone="IST",
                                 zone_origin="stated", utc=None)]),
    15: dict(submission_end=[dict(zone="IST", zone_origin="assumed", raw="15:00", utc=None)]),
    16: dict(submission_end=[dict(precision="day", date="--11-30", time=None, utc=None)]),
    17: dict(submission_end=[dict(time="15:00")], opening=[dict(time="15:30")]),
    18: dict(inspection=[dict(state="window", start="--05-09", end="--05-11", inclusive=True)]),
    19: dict(delivery=[dict(state="relative", anchor="order", quantity=21, unit="days", deadline=None)]),
    20: dict(delivery=[dict(anchor="order", quantity=21, deadline=None, warnings=["deadline_unresolved"])],
             order_date=[dict(state="unavailable", date=None)]),
    21: dict(submission_end=[dict(date="--05-01", time="00:00")]),
    22: dict(submission_end=[dict(time="12:15", raw="12:15 PM")]),
    23: dict(submission_end=[dict(time="16:00", source=1), dict(time="15:00", source=2)]),
    24: dict(emd=[dict(amount="3000"), dict(amount="4200")],
             fee=[dict(amount="800"), dict(amount="800")]),
    25: dict(fee=[dict(amount="700", currency="INR", raw="₹700")]),
    26: dict(fee=[dict(version="v1", amount="850", source=1), dict(version="v2", amount="925", source=2)]),
}

# The final column identifies the first fact the normal validator must dispute.
_FAULTS = {
    1: ("estimate", dict(amount="12500"), "amount"),
    2: ("estimate", dict(amount="125000"), "amount"),
    3: ("estimate", dict(currency="INR"), "currency"),
    4: ("rate", dict(amount="12.5", scale=1, original_decimal="12.5"), "amount"),
    5: ("fee", dict(amount="5000"), "amount"),
    6: ("award", dict(amount="1000000"), "amount"),
    7: ("security", dict(state="number", amount="2", currency="INR", percent=None), "state"),
    8: ("emd", dict(state="zero", eligibility=None, condition=None, amount="0"), "state"),
    9: ("estimate", dict(state="number", amount="2250000", minimum=None, maximum=None), "state"),
    10: ("rate", dict(tax_basis="gross"), "tax_basis"),
    11: ("purchase_end", dict(date="2026-12-12"), "date"),
    12: ("purchase_end", dict(state="unknown", date=None, warnings=["invalid_month_13"]), "state"),
    13: ("submission_end", dict(state="local", date="2026-04-03", warnings=[]), "state"),
    14: ("submission_end", dict(utc_time="15:00"), "utc_time"),
    15: ("submission_end", dict(zone_origin="stated"), "zone_origin"),
    16: ("submission_end", dict(time="23:59:59", precision="second"), "time"),
    17: ("submission_end", dict(time="15:30"), "time"),
    18: ("inspection", dict(role="submission_extension"), "role"),
    19: ("delivery", dict(deadline="2026-05-01"), "deadline"),
    20: ("delivery", dict(anchor="today", deadline="2026-04-24"), "anchor"),
    21: ("submission_end", dict(date="--05-02"), "date"),
    22: ("submission_end", dict(time="00:15"), "time"),
    25: ("fee", dict(evidence={"url": "https://board.example/"}), "evidence.hash"),
}


def _expected(n, report):
    observations = EXPECTED[n]
    groups = report["fields"]
    require(groups.keys() == observations.keys(), "Wrong field roles")
    statuses = dict.fromkeys(observations, "single")
    if n == 13:
        statuses["submission_end"] = "unresolved"
    elif n == 15:
        require(report["sources"][0]["context"]["portal time zone"]["raw"] == "IST",
                "Missing portal declaration")
    elif n == 20:
        statuses["order_date"] = "unresolved"
    elif n == 23:
        statuses["submission_end"] = "conflict"
        require([s["kind"] for s in report["sources"]] == ["document", "listing"], "Wrong origins")
    elif n == 24:
        statuses.update(emd="conflict", fee="consistent")
        require(groups["emd"]["observations"][0]["evidence"]["cell"] == 5, "Missing deposit cell")
    elif n == 25:
        source = report["sources"][0]
        locator = groups["fee"]["observations"][0]["evidence"]
        require(source["signature_marker"]["page"] == locator["page"] == 8 and
                not source["signature_verified"] and
                "".join(b["text"] for b in locator["rectangles"]) == "Tender Fee: ₹700",
                "Missing page-eight quotation")
    elif n == 26:
        statuses["fee"] = "changed"
        first, second = groups["fee"]["observations"]
        require(first["evidence"]["sha256"] != second["evidence"]["sha256"], "Lost version history")
    for name, expected in observations.items():
        require(groups[name]["status"] == statuses[name], "Wrong status for " + name)
        for row, wanted in zip(groups[name]["observations"], expected, strict=True):
            require(row["role"] == name and row["evidence"], "Missing source for " + name)
            for field, value in wanted.items():
                require(encode(row[field]) == encode(value), f"Wrong {name} {field}")
    result = dict(observations=deepcopy(observations), statuses=statuses)
    if n == 25:
        result.update(page=8, excerpt="Tender Fee: ₹700")
    return result


def _mutate(n, wrong):
    groups = wrong["fields"]
    if n == 23:
        group = groups["submission_end"]
        group["observations"].pop(0)
        group["status"] = "single"
        wrong["warnings"] = []
        return "submission_end.observations"
    if n == 24:
        for group in groups.values():
            group["status"] = "invalid"
        return "emd.status"
    if n == 26:
        wrong["sources"].pop(0)
        group = groups["fee"]
        group["observations"].pop(0)
        group["observations"][0]["source"] = 1
        group["status"] = "single"
        return "fee.observations"
    name, changes, path = _FAULTS[n]
    groups[name]["observations"][0].update(deepcopy(changes))
    return f"{name}.observations.0.{path}"


def prove(n):
    data = fixture(n)
    payload = encode(data).encode()
    result = replay(data)
    facts = _expected(n, result)
    wrong = deepcopy(result)
    path = _mutate(n, wrong)
    try:
        validate(data, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Value mismatch at report.fields." + path, "Unexpected rejection " + reason)
    else:
        raise AssertionError("Failed to reject altered value")
    saved = json.loads(payload)
    require(encode(replay(saved)) == encode(result), "Saved evidence replay changed")
    return dict(case=f"P058.{n:02}", pocket=f"C058.{n-int(n > 19):02}", fixture=saved,
                input_sha256=sha256(payload).hexdigest(), expected=facts, decision=result,
                result="pass", replay="pass", mutation_detected=reason)
