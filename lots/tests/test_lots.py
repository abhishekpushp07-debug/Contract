"""Adversarial and cross-scope lot projection checks."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity import resolve
from identity.fixtures import delivery
from lots import history, inspect, scope
from lots.cli import CASES, main
from lots.fixtures import fixture
from lots.model import MAX_INPUT
from lots.proofs import prove


def sample():
    """Two units and an edit sequence interleaved across the two lots."""
    notice = delivery(tenant="south", reference="Pump/300-2", title="Intake pumps",
                      financial_year="2025-26", extra_canal="Delta")
    binding = scope(notice)
    events = []
    for n in range(1, 5):
        name = f"sheet-{n}"
        evidence = dict(url=f"https://board.example/south/{name}.pdf", sha256=str(n)*64,
                        access="official_link_only", observed_at=f"2026-03-1{5-n}T13:00:00Z")
        event = dict(id=name, issued_on=f"2026-03-0{n}", scope=deepcopy(binding),
                     predecessor=events[-1]["id"] if events else None, evidence=evidence)
        events.append(event)
    events[0].update(expected=["11", "011"], add=[
        dict(label="Group 11", title="Intake", citation="Clause 2", deadline="2026-03-24T09:30",
             estimate=203, emd=24, worksites=["Site A", "Site B"], extra=dict(flow="30 l/s")),
        dict(label="GR-011", title="Sump", citation="Clause 3", deadline="2026-03-24T09:30",
             estimate=105, emd=39),
    ])
    for ev, target, predecessor, name, old, new in (
        (events[1], "011", "sheet-1", "deadline", "2026-03-24T09:30", "2026-04-03T09:30"),
        (events[2], "11", "sheet-1", "title", "Intake", "Intake pumps and valves"),
        (events[3], "011", "sheet-2", "emd", 39, 40),
    ):
        ev.update(targets=[target], revise=[dict(lot=target, predecessor=predecessor,
                  citation="Amended clause", before={name: old}, after={name: new})])
    return dict(delivery=notice, events=events)


class ProjectionTests(unittest.TestCase):
    def test_timeline_and_provenance(self):
        panel = sample()
        frozen = deepcopy(panel)
        report = inspect(panel)
        self.assertEqual(frozen, panel)
        earlier = inspect(panel, through="sheet-2")
        first, second = report["lots"]
        parent = report["parent"]
        self.assertEqual(parent["extra"]["extra_canal"]["raw"], "Delta")
        self.assertEqual(first["extra"], {"flow": "30 l/s"})
        self.assertEqual(first["worksites"], ["Site A", "Site B"])
        receipt, = resolve(dict(deliveries=[panel["delivery"]]))["receipts"]
        self.assertEqual(first["tender_id"], receipt["tender_id"])
        self.assertEqual(parent["observation_id"], receipt["observation_id"])
        self.assertEqual((first["emd"], second["emd"]), (24, 40))
        self.assertEqual((first["deadline"], second["deadline"]),
                         ("2026-03-24T09:30", "2026-04-03T09:30"))
        self.assertEqual(first["lot_id"], earlier["lots"][0]["lot_id"])
        self.assertEqual(earlier["lots"][0]["title"], "Intake")
        self.assertEqual(earlier["lots"][1]["emd"], 39)
        self.assertEqual(list(earlier["evidence"]), ["sheet-1", "sheet-2"])
        revisions = history(report, "011")
        self.assertEqual([r["predecessor"] for r in revisions], [None, "sheet-1", "sheet-2"])
        revisions.clear()
        self.assertEqual(len(second["history"]), 3)
        self.assertEqual(report["totals"]["estimate"], 308)
        self.assertNotIn("body_b64", json.dumps(report))
        self.assertFalse(report["publication_allowed"] or report["download_allowed"]
                         or report["fetch_allowed"])

    def test_wrong_source_buyer_selector_year_and_reference(self):
        panel = sample()
        baseline = inspect(panel)
        for changed in (dict(tenant="west"), dict(source="new"), dict(buyer="public"),
                        dict(financial_year="2026-27"), dict(reference="Pump/300-3")):
            with self.subTest(changed=changed):
                d = delivery(**dict({"tenant": "south", "reference": "Pump/300-2",
                                     "financial_year": "2025-26"}, **changed))
                with self.assertRaisesRegex(ValueError, "invitation scope"):
                    inspect(dict(panel, delivery=d))
        panel["delivery"]["profile"]["selector"] = "other"
        with self.assertRaisesRegex(ValueError, "invitation scope"):
            inspect(panel)
        for event in panel["events"]:
            event["scope"] = scope(panel["delivery"])
        self.assertNotEqual(inspect(panel)["lots"][0]["lot_id"], baseline["lots"][0]["lot_id"])
        with self.assertRaisesRegex(ValueError, "identified invitation"):
            inspect(dict(panel, delivery=delivery(portal_id="only")))

    def test_no_sibling_leaks(self):
        panel = sample()
        panel["events"][-1]["expected"] = ["11", "011"]
        single = inspect(panel, select="11")
        self.assertEqual([r["id"] for r in single["lots"]], ["11"])
        self.assertEqual(list(single["evidence"]), ["sheet-1", "sheet-3"])
        self.assertNotIn("sheet-4", json.dumps(single))
        self.assertTrue(all(r["lot"] == "11" for r in single["warnings"]))
        self.assertIsNone(single["totals"])
        self.assertIsNone(single["completeness"])
        self.assertNotIn("extra", single["parent"])
        for value in ("1", 11, None, ""):
            with self.assertRaises(ValueError):
                inspect(dict(panel, select=value))

    def test_amendment_documents_keep_their_original_targets(self):
        panel = sample()
        first, terms, add, _ = panel["events"]

        def shared(name, role):
            return dict(id=name, role=role, shared=True, citation="Clause 8",
                        url=f"https://board.example/south/{name}.pdf", access="official_link_only")

        first["documents"] = [shared("invitation", "nit")]
        terms.update(targets=["11", "011"], documents=[shared("terms", "sbd")])
        add.update(add=[dict(label="Group 3", title="Extension", citation="New row")],
                   targets=["11", "3"], expected=["11", "011", "3"])
        for local in ("11", "011"):
            self.assertEqual(inspect(panel, through="sheet-1", select=local)["lots"][0]
                             ["available_documents"], ["invitation"])
            prior = inspect(panel, through="sheet-2", select=local)
            self.assertEqual(prior["lots"][0]["available_documents"], ["invitation", "terms"])
            self.assertEqual(prior["evidence"]["sheet-2"]["targets"], [local])
            self.assertEqual(prior["documents"][1]["scope_basis"], "event_targets")
        full = inspect(panel)
        self.assertEqual(full["parent"]["documents"], ["invitation"])
        self.assertEqual(full["lots"][-1]["available_documents"], ["invitation"])
        added = inspect(panel, select="3")
        self.assertEqual([d["id"] for d in added["documents"]], ["invitation"])
        self.assertNotIn("terms", json.dumps(added))
        self.assertNotIn("sheet-2", json.dumps(added))
        self.assertEqual(history(added, "3"), history(full, "3"))
        self.assertEqual(full["completeness"]["expected"], ["11", "011", "3"])
        terms["targets"] = ["011"]
        with self.assertRaisesRegex(ValueError, "Shared document"):
            inspect(panel)

    def test_manifest_is_a_parent_register(self):
        panel = sample()
        original, change = panel["events"][:2]
        change.update(expected=["011"])
        with self.assertRaisesRegex(ValueError, "parent manifest"):
            inspect(panel)
        change.update(expected=["011", "11"])
        report = inspect(panel)
        self.assertEqual(report["parent"]["manifest_event"], "sheet-1")
        self.assertEqual(report["completeness"]["expected"], ["11", "011"])
        original["expected"].append("12")
        change.update(targets=["11", "011"])
        with self.assertRaisesRegex(ValueError, "parent manifest"):
            inspect(panel)
        change.update(expected=["11", "011", "12", "13"])
        with self.assertRaisesRegex(ValueError, "parent manifest"):
            inspect(panel)
        change.update(targets=["011", "13"],
                      add=[dict(label="Lot 13", citation="New line 13")])
        report = inspect(panel)
        self.assertEqual(report["completeness"]["missing"], ["12"])
        self.assertEqual(report["completeness"]["unexpected"], [])
        self.assertEqual(report["parent"]["manifest_event"], "sheet-2")

    def test_same_day_actions_cannot_exchange_receipts(self):
        panel = sample()
        for change in panel["events"][1:]:
            change["issued_on"] = "2026-03-02"
        report = inspect(panel)
        for selected in (None, "011"):
            successful = json.loads(json.dumps(inspect(panel, select=selected), sort_keys=True))
            self.assertEqual(history(successful, "011"), history(report, "011"))
            fake = deepcopy(successful)
            fake["evidence"]["sheet-4"] = report["evidence"]["sheet-3"]
            with self.assertRaisesRegex(ValueError, "apply to lot"):
                history(fake, "011")
            fake = deepcopy(successful)
            fake["evidence"]["sheet-4"] = report["evidence"]["sheet-2"]
            with self.assertRaisesRegex(ValueError, "does not match receipt"):
                history(fake, "011")
            fake = deepcopy(successful)
            fake["evidence"]["sheet-4"]["url"] = report["evidence"]["sheet-3"]["url"]
            with self.assertRaisesRegex(ValueError, "does not match receipt"):
                history(fake, "011")
            fake = deepcopy(successful)
            fake["lots"][-1]["history"][-1]["citation"] = "Undocumented substitute"
            with self.assertRaisesRegex(ValueError, "does not match receipt"):
                history(fake, "011")
        report["lots"][1]["history"][-1]["event"] = "sheet-3"
        with self.assertRaisesRegex(ValueError, "apply to lot"):
            history(report, "011")

    def test_disallow_wrong_or_missing_predecessor(self):
        for edit in (
            lambda p: p[3].pop("predecessor"),
            lambda p: p[3]["revise"][0].update(predecessor="sheet-3"),
            lambda p: p[1]["revise"][0].update(lot="11"),
            lambda p: p[1].update(issued_on="2025-02-01"),
            lambda p: p[1]["revise"][0]["before"].update(deadline="2026-03-21T09:30"),
            lambda p: p[3].update(id="sheet-1"),
            lambda p: p[1].update(targets=["missing"]),
            lambda p: p[1]["revise"].append(deepcopy(p[1]["revise"][0])),
        ):
            panel = sample()
            edit(panel["events"])
            with self.assertRaises(ValueError):
                inspect(panel)
        with self.assertRaises(ValueError):
            inspect(sample(), through="other")
        report = inspect(sample())
        del report["evidence"]["sheet-2"]
        with self.assertRaises(ValueError):
            history(report, "011")

    def test_unresolved_values_and_ambiguous_labels(self):
        for field, value in (("label", "Road GR-10 and GR-11"), ("label", "Group TBD"),
                             ("label", "Lot 011"), ("label", "Lot 2 GR-04"),
                             ("emd", -1), ("emd", True), ("estimate", 1.2),
                             ("deadline", "04/05/26"), ("opening", "2026-02-29"),
                             ("worksites", ["West", "West"]), ("sublots", ["X", "X"]),
                             ("status", "unreadable")):
            with self.subTest(field=field, value=value):
                panel = sample()
                panel["events"][0]["add"][0][field] = value
                with self.assertRaises(ValueError):
                    inspect(panel)
        panel = fixture(12)["panel"]
        panel["events"][0].update(emd=9000)
        panel["events"][0]["add"][0]["deadline"] = "2028-02-29"
        view = inspect(panel)
        self.assertIsNone(view["lots"][0]["emd"])
        self.assertIn(dict(lot="1", field="deadline", code="missing_time"), view["warnings"])

    def test_bad_evidence_and_document_scope(self):
        for key, value in (("url", "https://board.example/f?q=secret"),
                           ("url", "https://other.example/tender.pdf"),
                           ("access", "bidder_only")):
            for target in ("evidence", "document"):
                panel = fixture(15)["panel"]
                event = panel["events"][0]
                row = event["evidence"] if target == "evidence" else event["documents"][0]
                row[key] = value
                with self.assertRaises(ValueError):
                    inspect(panel)
        for change in (dict(shared=True), dict(lot="1"), dict(lot="03"),
                       dict(url="https://board.example/no-target.xlsx"),
                       dict(role="nit", shared=True)):
            panel = fixture(15)["panel"]
            panel["events"][0]["documents"][0].update(change)
            with self.assertRaises(ValueError):
                inspect(panel)
        panel = fixture(6)["panel"]
        items = panel["events"][0]["documents"][0]["items"]
        items.append(items[0])
        with self.assertRaises(ValueError):
            inspect(panel)

    def test_totals_and_withdrawals(self):
        panel = sample()
        first = panel["events"][0]
        first.update(estimate=300)
        report = inspect(panel)
        self.assertIn(dict(code="estimate_conflict"), report["warnings"])
        self.assertIsNone(report["totals"]["estimate"])
        first.update(estimate=308, combined=[dict(lots=["11", "011"], citation="Clause 6")])
        panel["events"][-1]["revise"][0].update(before=dict(status="active"),
                                                after=dict(status="withdrawn"))
        report = inspect(panel)
        self.assertEqual(report["totals"]["estimate"], 203)
        self.assertEqual(report["totals"]["active"], 1)
        self.assertFalse(report["combined"][0]["all_active"])
        first["expected"].append("12")
        report = inspect(panel)
        self.assertIsNone(report["totals"]["estimate"])
        self.assertEqual(report["completeness"]["missing"], ["12"])
        del first["expected"]
        self.assertIsNone(inspect(panel)["completeness"]["complete"])

    def test_first_revision_is_per_lot(self):
        panel = fixture(19)["panel"]
        report = inspect(panel)
        self.assertEqual(history(report, "7")[0]["revision"], 1)
        with self.assertRaises(ValueError):
            inspect(panel, through="issue", select="7")
        panel["events"][0]["add"][0]["status"] = "withdrawn"
        panel["events"][1]["targets"].append("1")
        panel["events"][1]["revise"] = [dict(lot="1", predecessor="issue", citation="1",
                                           before=dict(status="withdrawn"), after=dict(status="active"))]
        with self.assertRaises(ValueError):
            inspect(panel)


class ContractTests(unittest.TestCase):
    def test_original_cases_and_aliases(self):
        for n in range(1, 27):
            with self.subTest(case=n):
                proof = prove(n)
                self.assertEqual(proof["decision"], inspect(proof["fixture"]["panel"]))
                self.assertIn(n, CASES[proof["pocket"]])
                self.assertEqual(CASES[proof["case"]], (n,))
                self.assertTrue(proof["mutation_detected"])
        self.assertEqual(CASES["C033.14"], (14, 15))

    def test_private_output_and_validation(self):
        with TemporaryDirectory() as scratch, redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            root = Path(scratch)
            source, report = root / "in.json", root / "output" / "lot-tree.json"
            args = ["lots", "inspect", "--input", str(source), "--out", str(report.parent)]
            for payload in (b'{"delivery":1,"delivery":2}', b"x"*(MAX_INPUT+1), b"[]", b"null"):
                source.write_bytes(payload)
                self.assertEqual(main(args), 1)
                self.assertFalse(report.exists())
            source.write_text(json.dumps(sample()))
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(main, [args, args]))
            self.assertEqual(sorted(results), [0, 1])
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(report.read_bytes()), inspect(sample()))
            sym = root / "link"
            sym.symlink_to(root)
            self.assertEqual(main(args[:-1] + [str(sym)]), 1)
            self.assertFalse((root / report.name).exists())
