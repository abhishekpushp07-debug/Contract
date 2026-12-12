"""Exercise caller material and failure boundaries beyond the example assertions."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from identity.fixtures import delivery
from lots import history, inspect, scope
from amendment import apply, changes_for, extract_digest
from amendment.cli import CASES, REPORT
from amendment.fixtures import fixture, observation
from amendment.proofs import prove


def replace(row, old, new, name="document"):
    item = row[name]
    key = "text" if name == "document" else "row"
    if old not in item[key]:
        raise AssertionError("Test replacement absent")
    item[key] = item[key].replace(old, new)
    item["extract_sha256"] = extract_digest(item)


class Amendments(unittest.TestCase):
    def test_examples(self):
        for n in range(1, 27):
            with self.subTest(n=n):
                report = prove(n)
                self.assertIn(n, CASES[report["pocket"]])
                self.assertEqual(CASES[report["case"]], (n,))
        self.assertEqual(CASES["C035.16"], (16, 17))

    def test_scoped_schedule_and_price(self):
        panel = fixture(9)
        entry = panel["rows"][0]
        del entry["listing"]
        invite = panel["invitations"][0]
        base = inspect({k: invite[k] for k in ("delivery", "events")})
        invite["aliases"] = [dict(label="Schedule Red", lot="07", citation="Table 4")]
        replace(entry, "only Group 2", "only Schedule Red")
        replace(entry, "2026-07-09T14:00", "2026-07-15T12:03\np7 | Sec. E | emd | INR 10000 | INR 18000")
        initial = deepcopy(panel)
        report = apply(panel)
        self.assertEqual(panel, initial)
        result = report["invitations"][0]
        tree = result["tree"]
        self.assertEqual(tree["parent"], base["parent"])
        self.assertEqual(base["lots"][:2], tree["lots"][:2])
        self.assertTrue(result["windows"]["07"]["reopened"])
        self.assertEqual(result["windows"]["2"]["status"], "elapsed")
        self.assertEqual(tree["lots"][2]["emd"], 18000)
        self.assertEqual(history(tree, "07")[-1]["after"]["deadline"], "2026-07-15T12:03")
        tender = tree["parent"]["scope"]["tender_id"]
        self.assertEqual(len(changes_for(report, tender, "07")), 2)
        self.assertEqual(changes_for(report, tender, "1"), [])
        with self.assertRaises(ValueError):
            changes_for(report, tender, "7")
        report["candidates"][0]["changes"][0]["after"] = "2026-08-14T12:00"
        with self.assertRaisesRegex(ValueError, "Altered change"):
            changes_for(report, tender, "07")

    def test_board_discovery(self):
        sample = fixture(1)
        self.assertFalse(apply(dict(sample, rows=sample["rows"][:1]))["candidates"])
        result = apply(sample)
        self.assertEqual(result, apply(dict(sample, rows=sample["rows"] * 2)))
        self.assertEqual(result["candidates"][0]["review"], ["missing_document"])
        self.assertEqual(result["invitations"][0]["tree"], apply(dict(sample, rows=[]))["invitations"][0]["tree"])
        self.assertFalse(any(result[k] for k in ("publication_allowed", "download_allowed", "fetch_allowed")))

    def test_repeated_board_evidence(self):
        sample = fixture(1)
        row = sample["rows"][-1]
        duplicate = deepcopy(row)
        duplicate.update(id="another", processed_at="2026-06-11T12:04:00Z")
        sample["rows"].append(duplicate)
        report = apply(sample)
        candidate, = report["candidates"]
        self.assertEqual(candidate["id"], "change")
        self.assertEqual(candidate["duplicate_observations"],
                         [dict(id="another", processed_at="2026-06-11T12:04:00Z")])
        self.assertEqual(report, apply(dict(sample, rows=sample["rows"][::-1])))
        duplicate["listing"]["effective_on"] = "2026-06-09"
        duplicate["listing"]["extract_sha256"] = extract_digest(duplicate["listing"])
        with self.assertRaisesRegex(ValueError, "Conflicting evidence for one board row"):
            apply(sample)

    def test_distinct_board_rows_in_one_receipt(self):
        row = fixture(1)["rows"][-1]
        duplicate = deepcopy(row)
        duplicate.update(id="different")
        panel = dict(fixture(1), rows=[row, duplicate])
        replace(duplicate, "change.pdf", "rates.pdf", name="listing")
        self.assertEqual(len(apply(panel)["candidates"]), 2)
        for position, item in enumerate(panel["rows"], 1):
            item["listing"]["row_number"] = position
            item["listing"]["extract_sha256"] = extract_digest(item["listing"])
        replace(duplicate, "rates.pdf", "change.pdf", name="listing")
        self.assertEqual(len(apply(panel)["candidates"]), 2)
        duplicate["listing"]["row_number"] = 1
        replace(duplicate, "change.pdf", "other.pdf", name="listing")
        with self.assertRaisesRegex(ValueError, "Conflicting evidence for one board row"):
            apply(panel)

    def test_routine_rows_share_physical_board_positions(self):
        p = fixture(9)
        amendment = p["rows"][0]
        listing = amendment["listing"]
        listing["row_number"] = 8
        listing["extract_sha256"] = extract_digest(listing)
        for kind in ("Tender", "Notice"):
            routine = deepcopy(amendment)
            del routine["document"]
            routine["id"] = "routine"
            replace(routine, "Corrigendum Corr-02", kind + " original", name="listing")
            replace(routine, "change.pdf", "original.pdf", name="listing")
            for pair in ([routine, amendment], [amendment, routine]):
                with self.assertRaisesRegex(ValueError, "Conflicting evidence for one board row"):
                    apply(dict(p, rows=pair))
            routine["processed_at"] = "2026-06-15T12:00:00Z"
            self.assertEqual(apply(dict(p, rows=[routine, amendment])), apply(p))
            with self.assertRaisesRegex(ValueError, "Conflicting evidence for one board row"):
                apply(dict(p, rows=[amendment, routine], known_at=routine["processed_at"]))
            routine["processed_at"] = amendment["processed_at"]
            self.assertEqual(apply(dict(p, rows=[routine, routine])), apply(dict(p, rows=[])))
            routine["listing"]["row_number"] = 9
            routine["listing"]["extract_sha256"] = extract_digest(routine["listing"])
            self.assertEqual(apply(dict(p, rows=[routine, amendment])), apply(p))
            for unnumbered in (routine, amendment):
                partial = deepcopy(unnumbered)
                del partial["listing"]["row_number"]
                partial["listing"]["extract_sha256"] = extract_digest(partial["listing"])
                indexed = routine if unnumbered is amendment else amendment
                for pair in ([partial, indexed], [indexed, partial]):
                    with self.assertRaisesRegex(ValueError, "Mixed board row addressing"):
                        apply(dict(p, rows=pair))

    def test_routine_row_checks_without_corrections(self):
        first = fixture(1)["rows"][0]
        first["listing"]["row_number"] = 5
        first["listing"]["extract_sha256"] = extract_digest(first["listing"])
        other = deepcopy(first)
        other["id"] = "different"
        replace(other, "Tender notice", "Notice results", name="listing")
        with self.assertRaisesRegex(ValueError, "Conflicting evidence for one board row"):
            apply(dict(fixture(1), rows=[first, other]))
        first["listing"]["effective_on"] = "2026-04-31"
        first["listing"]["extract_sha256"] = extract_digest(first["listing"])
        with self.assertRaises(ValueError):
            apply(dict(fixture(1), rows=[first]))

    def test_one_order_cannot_support_two_invitations(self):
        p = fixture(9)
        other = deepcopy(p["invitations"][0])
        other["delivery"] = delivery(record="works-2", reference="DEPOT-B")
        original = other["events"][0]
        original["scope"] = scope(other["delivery"])
        original["id"] = "issue-B"
        original["evidence"].update(url="https://board.example/east/B.pdf", sha256="8"*64)
        row = p["rows"][0]
        del row["listing"]
        copy = deepcopy(row)
        copy.update(id="change-B")
        doc = copy["document"]
        doc["tender_id"] = original["scope"]["tender_id"]
        replace(copy, "NIT-05/26", "DEPOT-B")
        replace(copy, "Predecessor: issue", "Predecessor: issue-B")
        p["invitations"].append(other)
        p["rows"].append(copy)
        for order in (p["rows"], p["rows"][::-1]):
            with self.assertRaisesRegex(ValueError, "Reused issuer document"):
                apply(dict(p, rows=order))
        doc["receipt"]["url"] = "https://board.example/east/mirror.pdf"
        doc["extract_sha256"] = extract_digest(doc)
        with self.assertRaisesRegex(ValueError, "Reused issuer document"):
            apply(p)
        doc["receipt"]["sha256"] = "9"*64
        doc["extract_sha256"] = extract_digest(doc)
        self.assertEqual([c["status"] for c in apply(p)["candidates"]], ["applied", "applied"])
        doc["receipt"]["url"] = row["document"]["receipt"]["url"]
        doc["extract_sha256"] = extract_digest(doc)
        with self.assertRaisesRegex(ValueError, "Conflicting issuer document receipts"):
            apply(p)

    def test_duplicate_across_buyer_bindings_and_knowledge_cutoffs(self):
        p = fixture(4)
        entry = p["rows"][0]
        del entry["listing"]
        alternative = deepcopy(entry)
        alternative.update(id="second-check", processed_at="2026-06-11T14:00:00Z")
        doc = alternative["document"]
        other = p["invitations"][1]["events"][0]["scope"]
        doc["binding"]["source_key"] = other["source_key"]
        doc["tender_id"] = other["tender_id"]
        replace(alternative, "Reference:", "Buyer: rail\nReference:")
        p["rows"].append(alternative)
        with self.assertRaisesRegex(ValueError, "Reused issuer document"):
            apply(p)
        earlier = apply(dict(p, known_at=entry["processed_at"]))
        self.assertEqual(len(earlier["candidates"]), 1)
        self.assertEqual(earlier["candidates"][0]["review"], ["issuer_required"])

    def test_clocks(self):
        sample = fixture(19)
        first = sample["rows"][0]
        first["processed_at"] = "2026-06-11T11:00:00Z"
        for cutoff, known, visible in [
                ("2026-06-03T23:59", sample["known_at"], 0),
                ("2026-06-04T00:00", sample["known_at"], 1),
                ("2026-07-10T01:00", "2026-06-11T10:59:59Z", 0),
                ("2026-07-10T01:00", first["processed_at"], 1),
                ("2026-07-10T01:00", sample["known_at"], 2)]:
            result = apply(dict(sample, known_at=known, as_of=cutoff))
            self.assertEqual(len(result["candidates"]), visible)
            self.assertEqual(len(result["invitations"][0]["windows"]["2"]["chain"]), visible + 1)
        self.assertFalse(apply(dict(sample, known_at="2026-04-01T03:00:00Z"))["invitations"])

    def test_missing_or_ambiguous_scope(self):
        for old, new in [("Buyer: canal", "Buyer: rail"), ("Reference: NIT-05/26", "Reference: NIT-5/26"),
                         ("Group 2", "Group 02"), ("Scope: only Group 2\n", "")]:
            p = fixture(9)
            replace(p["rows"][0], old, new)
            result = apply(p)
            self.assertTrue(result["review_required"])
            self.assertEqual(result["invitations"], apply(dict(p, rows=[]))["invitations"])
        p = fixture(9)
        replace(p["rows"][0], "Group 2", "Group 2 and Group 1")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            apply(p)

    def test_origin_binding_file_and_access(self):
        for item, key, value in [("binding", "tenant", "west"), ("binding", "source_key", "x"),
                                 ("binding", "selector", "north"), ("receipt", "sha256", ""),
                                 ("receipt", "url", "https://mirror.example/other.pdf"),
                                 ("receipt", "access", "login"),
                                 ("receipt", "observed_at", "2026-06-15T01:01:01Z")]:
            p = fixture(9)
            doc = p["rows"][0]["document"]
            doc[item][key] = value
            doc["extract_sha256"] = extract_digest(doc)
            with self.assertRaises(ValueError):
                apply(p)
        p = fixture(8)
        replace(p["rows"][0], "schedule.pdf", "other.pdf", name="listing")
        with self.assertRaisesRegex(ValueError, "Detached attachment"):
            apply(p)
        p = fixture(8)
        p["rows"][0]["document"]["text"] += "!"
        with self.assertRaisesRegex(ValueError, "Extract or receipt changed"):
            apply(p)

    def test_competing_or_invalid_changes(self):
        for n, old, new in [(11, "INR 12000", "12000"), (11, "INR 10000", "INR 10001"),
                            (19, "Predecessor: second", "Predecessor: third"),
                            (19, "Supersedes: second", "Supersedes: issue"),
                            (19, "Addendum III", "Addendum III\nSequence: I"),
                            (19, "Predecessor: second", "Predecessor: issue"),
                            (19, "Group 2", "Group 1"),
                            (19, "2026-06-10", "2026-06-01"),
                            (14, "rates-v3.xlsx", "BOQ-Lot-1.xlsx"),
                            (9, "07-09T14:00", "07-02T14:00:00")]:
            with self.subTest(old=old, new=new):
                panel = fixture(n)
                current = panel["rows"][-1]
                del current["listing"]
                replace(current, old, new)
                with self.assertRaises(ValueError):
                    apply(panel)

    def test_separate_lot_and_field_edges(self):
        p = fixture(25)
        p["rows"].append(observation(p["invitations"][0],
            "p1 | a | deadline | 2026-07-09T14:00 | 2026-07-11T12:00",
            predecessor="change", supersedes="dates", title="Addendum Final", eid="final"))
        result = apply(p)
        view = result["invitations"][0]
        self.assertEqual(view["windows"]["2"]["chain"], ["issue", "dates", "final"])
        self.assertEqual(history(view["tree"], "2")[-1]["predecessor"], "change")
        self.assertEqual(view["current_sources"]["2"]["emd"], "change")

    def test_bounded_cli_and_exclusive_output(self):
        def invoke():
            return subprocess.run(["./tenderctl", "amendment", "apply", "--input", file,
                                   "--out", target], capture_output=True).returncode

        with TemporaryDirectory() as root:
            file = Path(root) / "order.json"
            target = Path(root) / "private"
            file.write_text('{"rows": [], "rows": []}')
            self.assertEqual(invoke(), 1)
            file.write_text(" " * (4 * 1024 ** 2 + 1))
            self.assertEqual(invoke(), 1)
            panel = fixture(25)
            file.write_text(json.dumps(panel))
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(lambda _: invoke(), range(2))), [0, 1])
            output = target / REPORT
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            self.assertEqual(json.loads(output.read_bytes()), apply(panel))
