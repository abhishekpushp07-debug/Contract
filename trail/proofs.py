"""Independent case checks, each paired with a specific defective audit output."""
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from .fixtures import fixture
from .service import reconstruct, replay


def _raw_sha(event):
    return sha256(b64decode(event["observation"]["body_b64"], validate=True)).hexdigest()


def _checks(n, panel, second):
    """Return selected facts, a changed path, a forbidden answer and a diagnostic."""
    event = panel["context"]["records"][0]["event"]
    h = _raw_sha(event)
    first = "history.0."
    later = "history.1."
    deadline = first + "fields.deadline."
    review = later + "review."
    before = later + "changes.emd.before."
    after = later + "changes.emd.after."
    if n == 1:
        oid = panel["observation_id"]
        return ({"history.#": 1, first+"observation_id": oid, "attempts.0.observation_id": oid,
                 "attempts.0.result": "retry"}, "history", second["history"] * 2, "duplicate-retry-row")
    if n == 2:
        stamp = "2026-06-10T05:27:11Z"
        return ({first+"observed_at": stamp, first+"fetched_at": stamp},
                first+"observed_at", "2026-06-10", "retrieval-instant-lost")
    if n == 3:
        k = first + "fields.published.time."
        return ({k+"raw": "9 May", k+"precision": "day", k+"month_day": "05-09",
                 k+"date": None, k+"utc": None}, k+"utc", "2026-05-09T00:00:00Z", "invented-midnight")
    if n == 4:
        summary = sha256(encode(second["snapshot"]).encode()).hexdigest()
        return ({first+"sha256": h, first+"bytes": 441}, first+"sha256", summary, "summary-digest")
    if n == 5:
        return ({first+"adapter": "V3", later+"adapter": "V4"}, first+"adapter", "V4", "adapter-relabelled")
    if n == 6:
        return ({first+"parser": "OCR-V5", first+"fields.rate.value": "725"},
                first+"parser", "AI", "parser-version-lost")
    if n == 7:
        pointer = dict(page=6, paragraph=2, sha256=h)
        return ({deadline+"pointer": pointer}, deadline+"pointer", "https://board.example/", "portal-only")
    if n == 8:
        return ({review+"actor": "O3", "!operator@example.invalid": True},
                "public", dict(contact="operator@example.invalid"), "contact-disclosed")
    if n in (9, 10, 14):
        h2 = _raw_sha(panel["context"]["records"][1]["event"])
    if n == 9:
        change = later + "changes.deadline."
        return ({review+"reason": "issuer-correction", review+"evidence.sha256": h2,
                 change+"before.value": "11:00", change+"after.value": "17:00"},
                review+"reason", None, "unexplained-override")
    if n == 10:
        return ({before+"value": "20000", after+"value": "200000", before+"pointer.sha256": h,
                 after+"pointer.sha256": h2}, later+"changes.emd", dict(current="200000"), "lost-prior-emd")
    if n == 11:
        return ({review+"case": "C-11"}, review+"case", None, "unlinked-change")
    if n == 12:
        k = first + "policy."
        return ({k+"resource": "drawing", k+"rule": "DrawingRule", k+"effective_on": "2026-06-01",
                 k+"mode": "link-only", k+"mirror_allowed": False}, k+"mirror_allowed", True, "assumed-mirror")
    if n == 13:
        k = first + "retention."
        return ({k+"hold": True, k+"requested": "delete", k+"outcome": "blocked"},
                k+"outcome", "completed", "deletion-during-hold")
    if n == 14:
        return ({"attempts.0.result": "rewrite-blocked", "history.#": 2, first+"sha256": h,
                 later+"sha256": h2, deadline+"value": "11:00", later+"fields.deadline.value": "17:00"},
                first+"sha256", h2, "original-rewritten")
    if n == 15:
        return ({"status": "incomplete", "monitor.changes.alert": True,
                 "monitor.changes.missing": ["Change44"]}, "monitor.changes.alert", False, "false-healthy")
    if n == 16:
        return ({"status": "broken-locator", "locator.page": 7, "locator.page_count": 6,
                 "locator.field": "deadline"}, "status", "clickable-link", "out-of-bounds-page")
    if n == 17:
        return ({"history.#": 2, first+"tender_id": "T11", later+"tender_id": "T11",
                 first+"revision": 1, later+"revision": 2, '!"T12"': True},
                "history", [*second["history"], dict(tender_id="T12", revision=1)], "adjacent-tender")
    if n == 18:
        return ({"status": "preview", "snapshot.fields": dict(status="open", deadline="11:00"),
                 "!opaque-placeholder": True, "!private.example": True},
                "url", event["restricted"]["private_url"], "restricted-url")
    if n == 19:
        return ({"as_of": "2026-06-15T12:00:00Z", "snapshot.tender_id": "T4",
                 "snapshot.fields.status": "open", "!awarded": True},
                "snapshot.fields.status", "awarded", "future-award")
    if n == 20:
        payload = [second[k] for k in ("scope", "history", "snapshot")]
        expected = sha256(encode(payload).encode()).hexdigest()
        return ({"projection_sha256": expected, first+"observed_at": "2026-06-10T05:27:11Z",
                 first+"release.rules": "R7"}, first+"observed_at", "2026-06-11T05:27:11Z", "clock-drift")
    if n == 21:
        return ({"status": "broken-chain", "at_record": 2}, "status", "intact", "unnoticed-chain-break")
    if n == 22:
        return ({"status": "denied", "trace.reason": "role-denied", "trace.action": "audit.export",
                 "trace.allowed": False, "!history": True}, "history", panel["context"]["records"], "privilege-leak")
    if n == 23:
        k = "monitor.storage.growth_bytes"
        return ({k: 6_000_000_000}, k, 36_000_000_000, "total-as-growth")
    if n == 24:
        k = "monitor.reconstruction."
        return ({k+"matches": True, k+"independent": True, k+"published": "17:00",
                 k+"effective_revision": 2}, "monitor.reconstruction", dict(data_exists=True), "presence-only")
    if n == 25:
        k = "monitor.unresolved."
        return ({k+"count": 3, k+"ids": ["GapA", "GapB", "GapC"],
                 k+"scope": panel["context"]["scope"]}, "monitor.unresolved",
                dict(auditability="100%"), "hidden-defects")
    if n == 26:
        k = first + "release."
        return ({k+"parser": "P3", k+"schema": "S4"}, k+"parser", "latest", "unqualified-release")
    raise ValueError("Unknown proof")


def _get(obj, path):
    for part in path:
        if part == "#":
            return len(obj)
        obj = obj[int(part) if type(obj) is list else part]
    return obj


def _validate(decision, expected, diagnostic):
    for path, fact in expected.items():
        try:
            value = path[1:] not in encode(decision) if path.startswith("!") else _get(decision, path.split("."))
        except (IndexError, KeyError, TypeError):
            raise AssertionError(diagnostic) from None
        if encode(value) != encode(fact):
            raise AssertionError(diagnostic)


def prove(n):
    panel = fixture(n)
    frozen = encode(panel)
    actual = reconstruct(panel["observation_id"], panel["at"], panel=panel["context"])
    second = replay(json.loads(frozen))
    reversed_panel = json.loads(frozen, object_pairs_hook=lambda pairs: dict(reversed(pairs)))
    if (encode(panel) != frozen or encode(second) != encode(actual)
            or encode(replay(reversed_panel)) != encode(actual)):
        raise AssertionError("Replay drift")
    expected, path, defect, diagnostic = _checks(n, panel, second)
    _validate(actual, expected, diagnostic)
    wrong = deepcopy(actual)
    *prefix, field = path.split(".")
    _get(wrong, prefix)[field] = defect
    try:
        _validate(wrong, expected, diagnostic)
    except AssertionError as error:
        if str(error) != diagnostic:
            raise
    else:
        raise AssertionError("Defective reconstruction escaped validation")
    return dict(case=f"P089.{n:02}", pocket=f"C089.{n - (n > 5):02}", fixture=panel,
                input_sha256=sha256(frozen.encode()).hexdigest(), decision=actual, expected=expected,
                mutation_detected=diagnostic, changed_path=path, result="pass", replay="pass")
