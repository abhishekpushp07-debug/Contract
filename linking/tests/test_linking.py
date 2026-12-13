import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.model import MAX_INPUT, encode
from lots import inspect
from linking import apply_deadline, parent_key, replay, resolve_parent, validate
from linking.cli import main, REPORT, CASES
from linking.fixtures import fixture, invitation, request
from linking.proofs import prove


class RegistryTests(unittest.TestCase):
    def test_exact_caller_and_redelivery(self):
        source = invitation("Irrigation 119/24-A", ("3", "03"), buyer="river", tenant="main",
                            source="works", division="NW", round="Third call", financial_year="2026-27")
        panel = request(source, ("03",), native="Supplement-12", payload={"section": "Extend field inspection"})
        original = deepcopy(panel)
        result = resolve_parent(panel["amendment"], panel["candidates"])
        self.assertEqual(panel, original)
        self.assertEqual(result["payload"]["section"], "Extend field inspection")
        self.assertEqual(len(result["links"]), 1)
        link = result["links"][0]
        self.assertEqual(link["scope"], source["events"][0]["scope"])
        self.assertEqual(link["lot_id"], inspect(source)["lots"][1]["lot_id"])
        self.assertEqual(link["round"], "Third call")
        self.assertFalse(any(result[k] for k in ("fetch_allowed", "download_allowed", "publication_allowed")))
        self.assertTrue(validate(panel, result))
        result["links"][0]["lot"] = "3"
        with self.assertRaisesRegex(ValueError, "Changed links"):
            validate(panel, result)

    def test_exact_scope_and_identifiers(self):
        notice = invitation(portal_id="007")
        panel = request(notice)
        for wrong in (invitation("NIT-07", portal_id="007"), invitation(portal_id="7"),
                      invitation(portal_id="007", tenant="north"), invitation(portal_id="007", buyer="other"),
                      invitation(portal_id="007", source="mos"), invitation(portal_id="007", round="II"),
                      invitation(portal_id="007", lots=("1",))):
            self.assertFalse(resolve_parent(panel["amendment"], [wrong])["links"])
        self.assertEqual(resolve_parent(panel["amendment"], [])["status"], "unresolved")
        panel["candidates"].append(notice)
        with self.assertRaises(ValueError):
            replay(panel)

    def test_input_evidence_is_replayed(self):
        base = request(invitation())
        for name in ("id", "body_sha256"):
            panel = deepcopy(base)
            panel["amendment"][name] += "0"
            with self.assertRaises(ValueError):
                replay(panel)
        panel = deepcopy(base)
        panel["amendment"]["discovery"]["scans"][0]["current"][0]["capture"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            replay(panel)
        panel = deepcopy(base)
        panel["candidates"][0]["events"][0]["expected"].append("02")
        with self.assertRaises(ValueError):
            replay(panel)
        panel = deepcopy(base)
        panel["candidates"][0]["delivery"]["observation"]["fields"][1]["raw"] = "NIT-91"
        with self.assertRaises(ValueError):
            replay(panel)

    def test_conflicting_package_or_cell(self):
        p = invitation(portal_id="Q12")
        panel = request(p, claims=[dict(reference="NIT-7", lots=["01"], package="NIT-7/1")])
        with self.assertRaisesRegex(ValueError, "Conflicting package"):
            replay(panel)
        cell = dict(value="Q12", sheet="Works", cell="A1", filename="Q12.xlsx", sha256="1" * 64)
        conflict = request(p, claims=[dict(portal_id="Q13", lots=["01"], worksheet=cell)])
        self.assertFalse(replay(conflict)["links"])

    def test_vowel_signs_are_retained_in_review_scores(self):
        panel = request(invitation("J7", title="नाला निर्माण"), title="नाली निर्माण",
                        claims=[dict(lots=["01"])])
        panel["candidates"].append(invitation("J8", title="नाली निर्माण"))
        result = replay(panel)
        scores = result["history"][0]["matches"][0]["ranked"]
        self.assertEqual([row["title_score"] for row in scores], [1.0, 0.3333])
        self.assertFalse(result["links"])
        panel = request(invitation("H1", title="काला"), title="किला", claims=[dict(lots=["01"])])
        panel["candidates"].append(invitation("H2", title="कुली"))
        result = replay(panel)
        self.assertFalse(result["links"])
        self.assertEqual([item["title_score"] for item in result["history"][0]["matches"][0]["ranked"]],
                         [0.0, 0.0])

    def test_unresolved_member_blocks_multi_parent(self):
        panel = fixture(15)
        panel["candidates"].pop()
        self.assertEqual(replay(panel)["links"], [])
        panel = fixture(15)
        initial = replay(panel)
        panel["candidates"].reverse()
        self.assertEqual(encode(initial), encode(replay(panel)))

    def test_stale_deadline_cannot_break_identifier_tie(self):
        one = invitation("R1", portal_id="P1")
        older = invitation("R1", portal_id="P2", deadline="2026-06-09T15:00")
        panel = request(one, claims=[dict(reference="R1", lots=["01"])],
                        deadline=dict(before="2026-06-10T15:00", after="2026-06-12T15:00"))
        panel["candidates"].append(older)
        decision = replay(panel)
        self.assertFalse(decision["links"])
        self.assertIn("ambiguous_identifier", decision["warnings"])
        with self.assertRaises(ValueError):
            apply_deadline(panel)

    def test_reviews_and_rebuild(self):
        panel = fixture(24)
        first, second, untouched = apply_deadline(panel)
        self.assertEqual([len(p["events"]) for p in (first, second, untouched)], [1, 2, 1])
        self.assertEqual(untouched, panel["candidates"][2])
        self.assertEqual(inspect(first)["lots"][0]["deadline"], "2026-06-10T15:00")
        self.assertEqual(inspect(second)["lots"][0]["deadline"], "2026-06-15T15:00")
        with self.assertRaises(ValueError):
            apply_deadline(dict(panel, candidates=[first, second, untouched]))
        panel["amendment"]["steps"][1]["review"]["parent"] = parent_key(untouched)
        with self.assertRaisesRegex(ValueError, "Unsupported attribution"):
            replay(panel)

    def test_review_cannot_link_a_sibling_tenant(self):
        panel = fixture(18)
        sibling = invitation("NIT-2", tenant="west", portal_id="T9")
        panel["candidates"].append(sibling)
        panel["amendment"]["steps"][0]["review"]["parent"] = parent_key(sibling)
        with self.assertRaisesRegex(ValueError, "Unsupported attribution"):
            replay(panel)

    def test_order_issue_cannot_postdate_any_available_register_clock(self):
        notice = invitation("NIT-38", issued_on="2026-04-04", portal_id="B-92")
        deadline = dict(before="2026-06-10T15:00", after="2026-06-24T15:00")
        prior_day = "2026-04-05T18:29:59Z"
        midnight = "2026-04-05T18:30:00Z"
        for clocks in (dict(visible="2026-04-02T08:00:00Z"), dict(visible=prior_day),
                       dict(published=prior_day), dict(observed_at=prior_day),
                       dict(published=prior_day, visible=midnight),
                       dict(visible="2026-04-05T23:59:59", zone="IST")):
            with self.subTest(clocks=clocks):
                panel = request(notice, issued_on="2026-04-06", deadline=deadline, **clocks)
                for action in (replay, apply_deadline):
                    with self.assertRaisesRegex(ValueError, "Invalid order date"):
                        action(panel)
        for clocks in (dict(visible=midnight), dict(published=midnight), dict(observed_at=midnight),
                       dict(published=midnight, visible="2026-04-05T18:30:01Z"),
                       dict(visible="2026-04-06T00:00:00", zone="IST")):
            with self.subTest(clocks=clocks):
                panel = request(notice, issued_on="2026-04-06", deadline=deadline, **clocks)
                updated, = apply_deadline(panel)
                self.assertEqual(inspect(updated)["lots"][0]["deadline"], deadline["after"])

    def test_times_and_rules(self):
        panel = fixture(26)
        panel["amendment"]["steps"].reverse()
        with self.assertRaisesRegex(ValueError, "assessment"):
            replay(panel)
        panel = fixture(21)
        panel["amendment"]["steps"] = [dict(at="2026-04-07T12:00:00Z", rule="r4"),
                                       dict(at="2026-04-08T12:00:00Z", rule="r5")]
        history = replay(panel)["history"]
        self.assertEqual([h["matches"][0]["ranked"][1]["score"] for h in history], [0.8, 0.775])
        self.assertEqual(history[1]["predecessor"], history[0]["id"])
        self.assertFalse(history[1]["rebuilt"])

    def test_saharsa_archived_dates(self):
        data = json.loads((Path(__file__).resolve().parents[2] / "data/sample.json").read_text("utf-8"))
        sample, = [r for r in data if r["id"] == "bsbccl-nit04-2026"]
        saharsa, = [lot for lot in sample["lots"] if lot["district"] == "Saharsa"]
        other, = [lot for lot in sample["lots"] if lot["district"] == "Darbhanga"]
        original = invitation(sample["reference"], (other["id"], saharsa["id"]),
                              buyer="bsbccl", tenant="bihar", title=sample["title"],
                              issued_on="2026-05-04", deadline=other["deadline"])
        notice = original
        dates = ["2026-05-26", "2026-06-13"]
        for i, (change, date) in enumerate(zip(saharsa["changes"], dates, strict=True)):
            panel = request(notice, [saharsa["id"]], native=f"C-{i+1}", issued_on=date,
                            observed_at=date + "T12:00:00Z", citation=change["evidence"]["note"],
                            payload=change["evidence"], deadline=dict(before=change["from"], after=change["to"]))
            notice, = apply_deadline(panel)
        darbhanga, revised = inspect(notice)["lots"]
        self.assertEqual(darbhanga, inspect(original)["lots"][0])
        self.assertEqual([entry["after"]["deadline"] for entry in revised["history"]],
                         [f"2026-06-{d}T15:00" for d in (10, 15, 22)])


class ReplayTests(unittest.TestCase):
    def test_persisted_examples(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / REPORT
            for i in range(1, 27):
                with self.subTest(case=i):
                    proof = prove(i)
                    path.write_text(encode(proof), encoding="utf-8")
                    saved = json.loads(path.read_text("utf-8"),
                                       object_pairs_hook=lambda pairs: dict(reversed(pairs)))
                    self.assertEqual(encode(replay(saved["fixture"])), encode(saved["decision"]))
                    self.assertIn(i, CASES[saved["pocket"]])
        self.assertEqual(CASES["C062.23"], [23, 24])

    def test_cli_guards(self):
        with TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            root = Path(directory)
            source = root / "order.json"
            source.write_text(encode(request(invitation())))
            command = ["linking", "resolve-parent", "--input", str(source), "--out"]
            output = root / "run"
            target = output / REPORT
            self.assertEqual(main(command + [str(output)]), 0)
            saved = target.read_bytes()
            self.assertFalse(target.stat().st_mode & 0o077)
            self.assertEqual(main(command + [str(output)]), 1)
            self.assertEqual(saved, target.read_bytes())
            unsafe = root / "unsafe"
            unsafe.symlink_to(root)
            self.assertEqual(main(command + [str(unsafe)]), 1)
            for data in [b'{"candidates": [], "candidates": []}', b" " * (MAX_INPUT + 1), b'{}']:
                source.write_bytes(data)
                self.assertEqual(main(command + [str(root)]), 1)
            self.assertFalse((root / REPORT).exists())
