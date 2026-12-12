"""Replay a synthetic tenant's navigation inventory and challenge each assertion."""

from copy import deepcopy
from hashlib import sha256
import json

from .navigation import evaluate
from .onboard_proofs import _expected as identity_expected, fixture as identity_fixture
from .proofs import _check, _freeze


def fixture(number):
    if type(number) is not int or number not in range(4, 11):
        raise ValueError("Expected navigation case 4 through 10")
    identity = identity_fixture(1)
    link, = identity["links"]
    entry = link["url"]
    site = "https://harbour.example"
    listing, detail = site + "/list", site + "/nit"

    def route(role, origin, url, **extras):
        evidence = dict(link["evidence"], source=f"North quay {role} capture")
        return dict(link, entry_url=entry, from_url=origin, url=url, evidence=evidence,
                    role=role, **extras)

    return dict(identity=identity, navigation=[
        route("listing", entry, listing, public=True),
        route("filter", listing, listing, parameter="category", default="works"),
        route("detail", listing, detail, row_reference="NIT-1", reference="NIT-1"),
        route("amendment", detail, site + "/addenda", reference="NIT-1", amendment_reference="A-1"),
        route("award", entry, site + "/results"),
        route("archive", entry, site + "/archive", earliest="2025-08-04"),
        route("document", detail, "https://files.example/boq.pdf", reference="NIT-1"),
    ])


def _expected(panel):
    expected = identity_expected(1, panel["identity"])
    expected["profiles"][0]["navigation"] = dict(
        public_path=["https://harbour.example/tenders", "https://harbour.example/list"],
        routes=deepcopy(panel["navigation"]), archive_limit_years=1,
        document_hosts=["files.example"], downloader_active=False)
    return expected


def _control(number, panel, decision, expected):
    if number in (6, 7, 8):
        damaged = deepcopy(panel)
        rows = damaged["navigation"]
        roles = {row["role"]: row for row in rows}
        if number in (6, 7):
            role = "detail" if number == 6 else "amendment"
            del roles[role]["evidence"]["source"]
            try:
                evaluate(damaged)
            except ValueError as exc:
                return f"Detached {role} citation rejected ({exc})"
            raise AssertionError(f"Undetected detached {role} citation")
        roles["listing"]["evidence"]["source"] += " + " + roles["award"]["evidence"]["source"]
        rows.remove(roles["award"])
        mutant = evaluate(damaged)
        change = "Merged listing and award"
    else:
        mutant = deepcopy(decision)
        nav = mutant["profiles"][0]["navigation"]
        roles = {row["role"]: row for row in nav["routes"]}
        if number == 4:
            nav["public_path"].pop()
            change = "Removed listing destination"
        elif number == 5:
            del roles["filter"]["default"]
            change = "Removed category default"
        elif number == 9:
            nav["routes"].append(deepcopy(roles["archive"]))
            change = "Duplicated archive observation"
        else:
            nav["document_hosts"].pop()
            change = "Removed document host"
    try:
        _check(mutant, expected)
    except AssertionError as exc:
        return f"{change} detected ({exc})"
    raise AssertionError(f"Undetected navigation mutation in case {number}")


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    expected = _expected(panel)
    decision = evaluate(panel)
    _check(decision, expected)
    if _freeze(decision) != _freeze(expected):
        raise AssertionError("Unexpected navigation fields")
    replay = json.loads(frozen)
    if (_freeze(evaluate(replay)) != _freeze(decision)
            or _freeze(panel) != frozen or _freeze(replay) != frozen):
        raise AssertionError("Navigation changed its input or failed replay")
    return dict(case=f"P006.{number:02}", pocket=f"C006.{number:02}", kind="synthetic",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=expected, decision=decision, replay="pass",
                mutation_detected=_control(number, panel, decision, expected), result="pass")
