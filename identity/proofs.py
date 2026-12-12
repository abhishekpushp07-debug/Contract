"""Run the identity examples with their own specific failure conditions."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier

from .fixtures import fixture
from .ledger import BindingConflict, Ledger, history, resolve
from .model import encode
from .oracle import verify


def _race(items, path):
    start = Barrier(2, timeout=10)

    def write(item):
        with Ledger(path) as ledger:
            start.wait()
            return ledger.apply(dict(deliveries=[item]))[0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(write, items))
    with Ledger(path) as ledger:
        return dict(ledger.snapshot(), receipts=sorted(results, key=lambda row: row["result"]))


def _conflict(panel):
    with Ledger() as ledger:
        receipts = ledger.apply(dict(deliveries=panel["deliveries"]))
        before = ledger.snapshot()
        try:
            ledger.apply(dict(deliveries=[panel["conflicting"]]))
        except BindingConflict as exc:
            after = ledger.snapshot()
            conflict = dict(reason=str(exc), sqlite=exc.__cause__.sqlite_errorname,
                            unchanged=before == after)
            return dict(after, conflict=conflict, receipts=receipts)
        raise AssertionError("Conflicting portal binding accepted")


def _exit(items, path):
    with Ledger(path) as ledger:
        receipts = ledger.apply(dict(deliveries=items[:1]))
        first = ledger.snapshot()["observations"][0]
        receipts.extend(ledger.apply(dict(deliveries=items[1:])))
        blocked = []
        for action, sql in (("update", "UPDATE observations SET event='{}'"),
                            ("delete", "DELETE FROM observations")):
            try:
                with ledger._db:
                    ledger._db.execute(sql)
            except sqlite3.IntegrityError as exc:
                if exc.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_TRIGGER:
                    raise
                blocked.append(action)
    with Ledger(path) as reopened:
        report = reopened.snapshot()
        events = history(report, first["tender_id"])
        check = dict(original_unchanged=first == events[0], blocked=blocked,
                     reopened_ids=[event["observation_id"] for event in events])
        return dict(report, receipts=receipts, phase_exit=check)


def _run(n, panel):
    if n in (15, 24):
        with TemporaryDirectory() as tmp:
            execute = _race if n == 15 else _exit
            return execute(panel["deliveries"], Path(tmp) / "ledger.sqlite")
    if n == 16:
        return _conflict(panel)
    return resolve(panel)


def _combine(n, panel):
    """Force the distinct inputs into one key before resolving either of them."""
    first, second = panel["deliveries"]
    if n in (2, 3):
        second["profile"] = first["profile"]
        for key in ("source_key", "url"):
            second["observation"][key] = first["observation"][key]
    elif n == 4:
        second["record"] = first["record"]
    elif n == 25:
        for key in ("body_b64", "fields"):
            second["observation"][key] = first["observation"][key]
    return resolve(panel)


# Remove exactly the fact being checked. The label identifies the independent
# assertion that must reject the mutated result.
_DROP = {
    1: "observations.1.tender_id", 6: "observations.0.fields.reference.evidence",
    8: "aliases.1.comparison", 9: "aliases.1.financial_year", 10: "aliases.1.comparison",
    11: "aliases.0.evidence", 12: "aliases.0.evidence", 13: "aliases.2.namespace",
    14: "receipts.1.observation_id", 16: "conflict.reason", 17: "public_identity.0.review_required",
    19: "observations.1.tender_id", 20: "public_identity.1.provisional",
    21: "observations.0.fields.reference.evidence", 22: "observations.1.approval.evidence",
    23: "records.0.tender_id",
}


_DEFECT = {
    2: "Collapsed portal namespaces", 3: "Collapsed authority namespaces",
    4: "Combined the index and archive records", 5: "Emptied the printed reference",
    7: "Overwrote the printed spacing", 15: "Duplicated the observation",
    18: "Removed a same-title opportunity", 24: "Broke the edit chain",
    25: "Combined two financial years", 26: "Dropped the publication binding",
}


def _negative(n, panel, result):
    if n in _DROP:
        path = _DROP[n]
        *steps, name = path.split(".")
        parent = result
        for step in steps:
            parent = parent[int(step) if step.isdigit() else step]
        del parent[name]
        if name == "evidence":
            if n == 22:
                del result["observations"][1]["fields"]["clause"]["evidence"]
            else:
                event = result["observations"][0]
                field = "portal_id" if n == 11 else "reference"
                event["fields"][field].pop("evidence", None)
                for alias in event["aliases"] + result["aliases"]:
                    if alias["field"] == field:
                        alias.pop("evidence", None)
        suffix = ".sha256" if name == "evidence" else ""
        if n == 22:
            suffix = ".url"
        expected = "Missing " + path + suffix
    elif n in (2, 3, 4, 25):
        result = _combine(n, panel)
        expected = "Incorrect #records" if n == 4 else "Incorrect #public_identity"
    elif n == 5:
        result["aliases"][0]["raw"] = ""
        expected = "Incorrect aliases.0.raw"
    elif n == 7:
        result["observations"][0]["fields"]["reference"]["raw"] = "NIT/07"
        expected = "Incorrect observations.0.fields.reference.raw"
    elif n == 15:
        result["observations"].append(deepcopy(result["observations"][0]))
        expected = "Incorrect #observations"
    elif n == 18:
        result["public_identity"].pop()
        expected = "Incorrect #public_identity"
    elif n == 24:
        result["observations"][1]["predecessor"] = None
        expected = "Missing predecessor binding"
    elif n == 26:
        result["aliases"].pop()
        expected = "Incorrect #aliases"
    else:
        raise AssertionError("Missing negative control")
    try:
        if n == 24:
            history(result, result["public_identity"][0]["tender_id"])
        else:
            verify(n, result)
    except (AssertionError, ValueError) as exc:
        if str(exc) != expected:
            raise AssertionError("Wrong negative control failure") from exc
        defect = _DEFECT.get(n, "Removed " + _DROP.get(n, ""))
        return f"{defect}. {expected}"
    raise AssertionError("Negative control accepted")


def prove(n):
    panel = fixture(n)
    result = _run(n, deepcopy(panel))
    expected = verify(n, result)
    detected = _negative(n, deepcopy(panel), deepcopy(result))
    replay = _run(n, deepcopy(panel))
    verify(n, replay)
    if encode(result) != encode(replay):
        raise AssertionError("Identity replay changed")
    return dict(case=f"P031.{n:02}", pocket=f"C031.{n - int(n > 5):02}", fixture=panel,
                input_sha256=sha256(encode(panel).encode()).hexdigest(), expected=expected,
                decision=result, mutation_detected=detected, result="pass", replay="pass")
