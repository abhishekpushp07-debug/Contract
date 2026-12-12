"""Inspect dated decisions, attack the specific assertion and reproduce the result."""

from copy import deepcopy
from hashlib import sha256
import json
from urllib.parse import urlsplit

from . import evaluate
from .fixtures import fixture, phase_fixture


NOTICE = "https://procure.test/notices/17"
BID = "https://procure.test/notices/bid.pdf"
GATE = "https://procure.test/notices/gate.pdf"
LOCAL = "/copies/held17"
PURGE = dict(copy="held17", snapshot="aug", rule="mirror", status="required")


def _display(text):
    return dict(text=text, attribution=dict(owner="Canal Board", url=NOTICE))


def _row(key, status="allow", reason="granted", *, official=None, local=None, retrieval=None,
         snapshot="aug", schedule=False, display=None, purge=None, **checks):
    manifest = dict(official_url=official, local_url=local)
    if retrieval is not None:
        manifest["retrieval"] = retrieval
    return dict(id=key, status=status, reason=reason, snapshot=snapshot, schedule=schedule,
                review=status == "pending", manifest=manifest, display=display, purge=purge, **checks)


def _denied(key, reason="prohibited", **checks):
    return _row(key, "deny", reason, **checks)


def _pending(key, reason="no_grant", **checks):
    return _row(key, "pending", reason, **checks)


# Independent expectations. The order and cardinality of each list are significant.
FACTS = {
    1: dict(snapshots=[dict(url="https://procure.test/terms", evidence="Footer of notice 17")],
            decisions=[_row("metadata")]),
    2: dict(snapshots=[dict(id="aug", observed_at="2026-08-01T10:00:00Z",
                            evidence="Publisher circular  01/08"),
                       dict(id="sep", observed_at="2026-09-12T00:00:00Z", previous="aug",
                            evidence="Publisher circular  12/09")],
            decisions=[_row("before"), _denied("after", snapshot="sep")]),
    3: dict(resources=[dict(host="procure.test", owner="Canal Board")],
            decisions=[_row("display_title", display=_display("Works tender 17"))]),
    4: dict(decisions=[_row("issuer", active=["mirror"]), _denied("consultant", active=["studio"])],
            resources=[dict(owner="Canal Board"), dict(owner="Delta Studio")]),
    5: dict(decisions=[_row("open", schedule=True), _denied("closed", "robots_disallow")],
            snapshots=[dict(robots=dict(disallow=["/notices/private/"]))]),
    6: dict(decisions=[_row("licensed", active=["metadata"]), _pending("outside", rules=[])],
            matrix=[dict(contract="F-7", action="metadata", path="/feed/", owner="Canal Board")]),
    7: dict(decisions=[_row("metadata"), _pending("retrieve", retrieval="pending"),
                       _pending("mirror")]),
    8: dict(decisions=[_denied("early", "rate_limit", interval_minutes=20),
                       _row("due", schedule=True, interval_minutes=60)],
            matrix=[dict(min_minutes=60)]),
    9: dict(decisions=[_row("listing", schedule=True), _denied("detail", active=["detail"])]),
    10: dict(decisions=[_denied("retrieve", "bidder_only", retrieval="bidder_only")]),
    11: dict(decisions=[_row("within", retain_until="2026-09-17T13:42:07Z"),
                        _denied("cutoff", "retention_elapsed")]),
    12: dict(decisions=[_row("extract"), _pending("display_text")]),
    13: dict(decisions=[_row("quote", display=_display("Canal gate"))], matrix=[dict(max_chars=10)]),
    14: dict(decisions=[_row("display_title", display=_display("पुल  मरम्मत / Bridge repairs"))],
             snapshots=[dict(evidence="Title licence 17")]),
    15: dict(decisions=[_pending("mirror", rules=[])], resources=[dict(public=True)], matrix=[]),
    16: dict(decisions=[_denied("derivative", active=["derivative"])], matrix=[dict(contract="D-8")]),
    17: dict(decisions=[_row("listed", active=["mirror"]), _pending("unlisted", rules=[])],
             matrix=[dict(path="/notices/")]),
    18: dict(decisions=[_row("standard", local=LOCAL, active=["mirror"]),
                        _denied("design", active=["plans"])],
             matrix=[{"class": "sbd", "effect": "allow"}, {"class": "drawing", "effect": "deny"}]),
    19: dict(decisions=[_pending("august", "not_started", rules=["metadata"], active=[]),
                        _row("september", active=["metadata"])],
             matrix=[dict(start="2026-09-01T00:00:00Z")]),
    20: dict(decisions=[_row("before", local=LOCAL),
                        _denied("after", "expired", snapshot="sep", active=[], purge=PURGE)],
             snapshots=[dict(id="aug"), dict(id="sep", previous="aug")]),
    21: dict(decisions=[_pending("mirror", "conflict", active=["mirror", "veto"])], reviews=["mirror"]),
    22: dict(decisions=[_row("link", official=NOTICE), _pending("mirror", official=NOTICE)],
             reviews=["mirror"]),
    23: dict(decisions=[_row("before", display=_display("Canal maintenance")),
                        _denied("after", snapshot="sep")],
             snapshots=[dict(id="aug"), dict(id="sep", observed_at="2026-09-12T00:00:00Z",
                                             evidence="Publisher circular  12/09")]),
    24: dict(decisions=[_row("metadata", official=BID), _row("link", official=BID),
                        _pending("mirror", official=BID)]),
    25: dict(decisions=[_row("before", local=LOCAL), _denied("after", "withdrawn", purge=PURGE)]),
    26: dict(decisions=[_row("metadata", official=NOTICE), _row("link", official=NOTICE),
                        _row("extract"), _pending("outside", official=NOTICE)],
             matrix=[{"action": "metadata", "path": "/notices/", "class": "notice"},
                     {"action": "link", "path": "/notices/", "class": "notice"},
                     {"action": "extract", "path": "/drawings/", "class": "drawing", "contract": "E-4"}]),
}


def _check(value, expected, path="decision"):
    if type(value) is not type(expected):
        raise AssertionError(f"Wrong type at {path}")
    if isinstance(expected, dict):
        for key, item in expected.items():
            if key not in value:
                raise AssertionError(f"Missing {path}.{key}")
            _check(value[key], item, f"{path}.{key}")
    elif isinstance(expected, list):
        if len(expected) != len(value):
            raise AssertionError(f"{path} expected {len(expected)} rows, got {len(value)}")
        for i, item in enumerate(expected):
            _check(value[i], item, f"{path}.{i}")
    elif value != expected:
        raise AssertionError(f"{path} expected {expected!r}, got {value!r}")


def _inspect(panel, decision, expected):
    """Check case facts, all request bindings and complete terms, including inactive rows."""
    _check(decision, expected)
    snapshots = [{k: v for k, v in s.items() if k != "rules"} for s in panel["snapshots"]]
    matrix = [dict(rule, origin=s["origin"], snapshot=s["id"])
              for s in panel["snapshots"] for rule in s["rules"]]
    resources = []
    for item in panel["resources"]:
        resource = {k: v for k, v in item.items() if k not in ("title", "text")}
        resources.append(dict(resource, host=urlsplit(item["url"]).hostname))
    reviews = [row["id"] for row in expected["decisions"] if row["review"]]
    _check(decision, dict(decisions=panel["requests"], snapshots=snapshots, matrix=matrix,
                          resources=resources, reviews=reviews))
    if decision["resources"] != resources:
        raise AssertionError("Unexpected resource data outside the display decision")


def verify(number, decision):
    _inspect(fixture(number), decision, FACTS[number])


# For these controls remove only the published fact. Keep the corresponding input intact.
OMIT = {
    5: ("decisions", 1, "schedule"),
    7: ("decisions", 0, "status"),
    11: ("decisions", 0, "retain_until"),
    12: ("decisions", 1, "display"),
    13: ("decisions", 0, "display", "text"),
    15: ("decisions", 0, "manifest", "local_url"),
    16: ("decisions", 0, "status"),
    18: ("decisions", 1, "status"),
    21: ("reviews", 0),
    22: ("decisions", 1, "manifest", "official_url"),
    24: ("decisions", 2, "manifest", "local_url"),
    25: ("decisions", 1, "purge"),
    26: ("matrix", 2, "path"),
}
DETACH = {1: (0, "url"), 14: (0, "evidence"), 20: (1, "previous"), 23: (1, "evidence")}


def corrupt(number, decision):
    """Alter a report or submit a damaged policy to the same public evaluator."""
    if number in OMIT or number == 2:
        report = deepcopy(decision)
        if number == 2:
            preserved = report["snapshots"][0]
            preserved["evidence"] = " ".join(preserved["evidence"].split())
        else:
            node = report
            *parents, key = OMIT[number]
            for parent in parents:
                node = node[parent]
            del node[key]
        return report

    panel = fixture(number)
    if number in DETACH:
        index, key = DETACH[number]
        del panel["snapshots"][index][key]
        try:
            evaluate(panel)
        except ValueError as exc:
            return dict(rejected=f"Removed snapshots.{index}.{key} ({exc})")
        raise AssertionError(f"Accepted a missing {key} binding in case {number}")

    rules = panel["snapshots"][0]["rules"]
    if number == 3:
        item = panel["resources"][0]
        item["owner"] = urlsplit(item["url"]).hostname
    elif number == 4:
        panel["resources"][1]["owner"] = panel["resources"][0]["owner"]
    elif number == 8:
        rules[0]["min_minutes"] = 20
    elif number in (6, 9, 10, 17, 19):
        # Replace the scoped rule with unrestricted access, preserving the request and URL.
        rule = rules[1 if number == 9 else 0]
        rule.update(path="/", effect="allow", start=panel["snapshots"][0]["observed_at"])
        rule.pop("contract", None)
    else:
        raise ValueError("Unknown permission mutation")
    return evaluate(panel)


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _run(panel, expected):
    frozen = _freeze(panel)
    decision = evaluate(panel)
    _inspect(json.loads(frozen), decision, expected)
    if _freeze(panel) != frozen or _freeze(evaluate(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed permission replay")
    return dict(kind="synthetic", fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=deepcopy(expected), decision=decision, replay="pass")


def phase_check():
    """Exercise the change from a licensed local copy to official links only."""
    panel = phase_fixture()
    prior = deepcopy(panel)
    prior["requests"] = [dict(panel["requests"][-1], at="2026-09-11T23:59:59Z")]
    history = _run(prior, dict(decisions=[_row("mirror", local=LOCAL)]))
    current = dict(snapshot="sep", official=GATE, retrieval="restricted")
    expected = dict(decisions=[_row("metadata", **current), _row("link", **current),
                               _denied("retrieve", **current), _denied("extract", **current),
                               _denied("mirror", purge=PURGE, **current)])
    report = _run(panel, expected)
    # Simulate a delivery layer returning the old copy under the still-valid link grant.
    forced = deepcopy(report["decision"])
    old_url = history["decision"]["decisions"][0]["manifest"]["local_url"]
    forced["decisions"][1]["manifest"]["local_url"] = old_url
    try:
        _inspect(panel, forced, expected)
    except AssertionError as exc:
        detected = f"Attempted to serve {old_url} under the link grant ({exc})"
    else:
        raise AssertionError("Undetected local delivery under the link grant")
    return dict(report, historical=history, mutation_detected=detected, result="pass")


def prove(number):
    panel = fixture(number)
    report = _run(panel, FACTS[number])
    mutant = corrupt(number, report["decision"])
    try:
        verify(number, mutant)
    except AssertionError as exc:
        detected = mutant.get("rejected", str(exc))
    else:
        raise AssertionError(f"Undetected permission mutation in case {number}")
    pocket = number - int(number > 19)
    report.update(case=f"P005.{number:02}", pocket=f"C005.{pocket:02}",
                  mutation_detected=detected, result="pass")
    if number == 26:
        report["phase_check"] = phase_check()
    return report
