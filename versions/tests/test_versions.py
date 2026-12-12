"""Replays, policy boundaries, publisher order and adverse historical lookups."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from amendment import extract_digest
from documents.fixtures import workbook
from objects.fixtures import source as sbd_source
from versions import choose, historical_read, lookup, record_id, review_digest, validate
from versions.cli import CASES, main, NAME
from versions.fixtures import NOW, archive, book, fixture, observation


def panel(*rows):
    return dict(observations=list(rows), as_of=NOW)


def withdraw(row, kind):
    rules = row["source"]["policy"]["snapshots"][0]["rules"]
    rule, = [r for r in rules if r["action"] == kind]
    rule["withdrawn_at"] = "2026-04-07T13:59:59Z"
    row["review_sha256"] = review_digest(row)


class VersionTests(unittest.TestCase):
    def test_issuer_chain_beats_capture_time_and_input_order(self):
        prior = observation("prior", 20, book(25), label="v5")
        release = observation("release", 3, book(86), label="v7", previous="v5")
        slow = observation("late", 42, book(25), label="v9", mirror=True, path="slow/page.xlsx")
        data = panel(slow, prior, release)
        report = choose(data)
        record, = report["records"]
        self.assertEqual([x["ref"] for x in record["chronology"]], ["release", "prior", "late"])
        self.assertEqual([x["label"] for x in record["revisions"]], ["v5", "v7"])
        self.assertEqual(len(record["versions"]), 2)
        self.assertEqual(record["current"]["digest"], sha256(book(86)).hexdigest())
        self.assertEqual(record["current"]["evidence"]["ref"], "release")
        data["observations"].reverse()
        self.assertTrue(validate(data, report))

    def test_alternate_corroboration_and_competing_labels(self):
        a = observation("a", 2, book(1), label="R2")
        b = observation("b", 3, book(1), label="R2", path="second/schedule.xlsx")
        c = observation("c", 4, book(3), label="R2")
        record, = choose(panel(a, b))["records"]
        self.assertEqual(record["revisions"][0]["corroboration"][0]["ref"], "b")
        self.assertEqual(len(record["versions"]), 1)
        record, = choose(panel(a, b, c))["records"]
        self.assertEqual(record["status"], "conflict")
        self.assertIsNone(record["current"])

    def test_missing_and_branched_predecessors(self):
        a = observation("a", 2, book(1), label="v1")
        b = observation("b", 3, book(2), label="v2", previous="v1")
        c = observation("c", 4, book(3), label="v3", previous="v1")
        with self.assertRaises(ValueError):
            choose(panel(b, c))
        record, = choose(panel(a, b, c))["records"]
        self.assertEqual(record["status"], "conflict")
        self.assertIsNone(record["current"])

    def test_mirror_cannot_assert_authority(self):
        row = observation("a", 2, book(1), label="v1", mirror=True)
        self.assertEqual(choose(panel(row))["records"][0]["status"], "unknown")
        row["review"]["assertion"] = dict(label="v1", sequence=1, predecessor=None)
        row["review_sha256"] = review_digest(row)
        with self.assertRaises(ValueError):
            choose(panel(row))

    def test_wrong_anchor_text_or_sequence(self):
        for changes in (dict(label="R4", sequence=4), dict(sequence=True), dict(sequence=5)):
            data = fixture(9)
            row = data["observations"][0]
            row["review"]["assertion"].update(changes)
            row["review_sha256"] = review_digest(row)
            with self.assertRaises(ValueError):
                choose(data)

    def test_amendment_rechecks_order_scope_url_and_effective_date(self):
        original = fixture(7)
        selected = choose(original)["records"][0]["current"]
        self.assertEqual(selected["amendment"]["id"], "Add02")
        for old, new in (("Group 1", "Group 2"), ("new/BOQ", "other/BOQ"),
                         ("Effective: 2026-04-07", "Effective: 2026-04-10"),
                         ("Add02", "OtherID")):
            data = deepcopy(original)
            doc = data["orders"]["rows"][0]["document"]
            doc["text"] = doc["text"].replace(old, new)
            doc["receipt"]["sha256"] = sha256(doc["text"].encode()).hexdigest()
            doc["extract_sha256"] = extract_digest(doc)
            with self.assertRaises(ValueError):
                choose(data)
        data = deepcopy(original)
        data["orders"]["as_of"] = "2026-04-09T18:00"
        with self.assertRaises(ValueError):
            choose(data)
        data = deepcopy(original)
        data["orders"]["invitations"][0]["events"][0]["documents"][0]["url"] += ".xlsx"
        with self.assertRaises(ValueError):
            choose(data)
        del original["orders"]
        with self.assertRaises(ValueError):
            choose(original)

    def test_amended_edge_prefers_named_urls_over_alternates_and_mirror(self):
        data = fixture(21)
        other_old = observation("aa", 3, book(41), label="v1", path="annex/BOQ.xlsx")
        other_new = observation("ab", 18, book(65), label="v2", previous="v1",
                                amendment="Add02", path="copies/BOQ.xlsx")
        repeat_old = observation("ac", 6, book(41), label="v1")
        data["observations"] = [other_new, other_old, repeat_old, *data["observations"]]
        data["audit"] = [dict(record_id=record_id(other_new["source"]), ref="ab",
                              digest=other_new["source"]["digest"], predecessor="v1")]
        decision = choose(data)
        record, = decision["records"]
        self.assertEqual(len(record["observations"]), 6)
        self.assertEqual(len(record["versions"]), 2)
        self.assertEqual(record["versions"][0]["references"], ["file1", "aa", "ac", "file3"])
        self.assertEqual(record["versions"][1]["references"], ["file2", "ab"])
        self.assertEqual(record["versions"][1]["amendment_ids"], ["Add02"])
        self.assertEqual(record["current"]["label"], "v2")
        self.assertEqual(record["current"]["evidence"]["ref"], "file2")
        self.assertEqual(decision["audit"][0]["evidence"]["ref"], "file1")
        self.assertEqual([r["ref"] for r in record["revisions"][0]["corroboration"]], ["aa", "ac"])
        self.assertEqual([r["ref"] for r in record["changes"][0]["evidence"]], ["file1", "file2"])
        data["observations"].reverse()
        self.assertEqual(choose(data), decision)

    def test_amended_edges_reject_conflicting_copies_and_missing_exact_locators(self):
        for old in (True, False):
            for problem in ("bytes", "url", "assertion"):
                data = fixture(21)
                rows = data["observations"]
                if old:
                    extra = observation("alternate", 16, book(5 if problem == "bytes" else 41),
                                        label="v1", path="extra/BOQ.xlsx",
                                        previous="v8" if problem == "assertion" else None)
                else:
                    extra = observation("alternate", 16, book(5 if problem == "bytes" else 65),
                                        label="v2", path="extra/BOQ.xlsx", previous="v1",
                                        amendment=None if problem == "assertion" else "Add02")
                if problem == "url":
                    # Even a matching URL on a sibling lot cannot fill the gap.
                    rows[0 if old else 1] = observation("sibling", 30, book(41 if old else 65),
                                                       lot="2", label="v1" if old else "v2",
                                                       path=None if old else "new/BOQ.xlsx")
                rows.append(extra)
                with self.subTest(old=old, problem=problem), self.assertRaises(ValueError):
                    choose(data)

    def test_same_bytes_and_role_across_tenants(self):
        rows = []
        for tenant in ("east", "west"):
            obj = sbd_source("terms" + tenant, "canal", tenant)
            rules = obj["policy"]["snapshots"][0]["rules"]
            link, = [r for r in rules if r["action"] == "link"]
            rules.append(dict(link, id="metadata", action="metadata"))
            row = dict(source=obj, review=dict(authority="official", citation="Register",
                                               processed_at=NOW))
            row["review_sha256"] = review_digest(row)
            rows.append(row)
        first, second = choose(panel(*rows))["records"]
        self.assertEqual(first["versions"][0]["digest"], second["versions"][0]["digest"])
        self.assertNotEqual(first["scope"]["source_key"], second["scope"]["source_key"])
        self.assertNotEqual(first["record_id"], second["record_id"])

    def test_distinct_roles_with_shared_locator(self):
        a = observation("a", 2, book(1), label="v1")
        b = observation("b", 3, book(1), label="v1", role="annexure")
        self.assertNotEqual(record_id(a["source"]), record_id(b["source"]))
        self.assertEqual(lookup(panel(a, b), record_id(b["source"]))["scope"]["role"], "annexure")

    def test_scope_missing_and_mismatched_download(self):
        for field in ("ref", "record_id", "digest"):
            data = fixture(25)
            data["reads"][1][field] = data["reads"][0][field]
            sink = []
            with self.assertRaises(ValueError):
                choose(data, deliver=lambda ref, body: sink.append(body))
            self.assertEqual(sink, [])
        with self.assertRaises(ValueError):
            lookup(fixture(25), "BOQ.xls")

    def test_downloads_deferred_through_last_audit(self):
        data = fixture(14)
        sink = []
        result = choose(data, deliver=lambda ref, body: sink.append((ref, body)))
        self.assertEqual(sink, [("file2", book(65))])
        self.assertFalse(result["downloads"][0]["allowed"])
        self.assertEqual(result["downloads"][0]["bytes"], 0)
        self.assertNotIn("body_b64", json.dumps(result))
        data["audit"] = [dict(data["reads"][1], predecessor="v9")]
        sink.clear()
        with self.assertRaises(ValueError):
            choose(data, deliver=lambda ref, body: sink.append((ref, body)))
        self.assertEqual(sink, [])

    def test_independent_rights(self):
        for action in ("metadata", "retain"):
            data = fixture(14)
            withdraw(data["observations"][0], action)
            with self.assertRaises(ValueError):
                choose(data)
        data = fixture(20)
        withdraw(data["observations"][0], "extract")
        withdraw(data["observations"][1], "link")
        record, = choose(data)["records"]
        self.assertIsNone(record["observations"][1]["url"])
        self.assertEqual(record["observations"][0]["inspection"]["reason"], "extraction_withheld")
        self.assertIsNone(record["changes"][0]["material"])

    def test_sealed_review_and_corrupt_bytes(self):
        data = fixture(9)
        row = data["observations"][0]
        row["review"]["citation"] = "different"
        with self.assertRaises(ValueError):
            choose(data)
        row["source"]["body_b64"] = "YmFk"
        row["review_sha256"] = review_digest(row)
        with self.assertRaises(ValueError):
            choose(data)

    def test_exact_duplicate_sightings_and_subscriptions(self):
        data = fixture(23)
        data["observations"].append(deepcopy(data["observations"][-1]))
        data["watchers"] *= 2
        result = choose(data)
        self.assertEqual(len(result["intents"]), 1)
        self.assertEqual(len(result["records"][0]["observations"]), 2)
        data["observations"][-1]["review"]["citation"] += " changed"
        with self.assertRaises(ValueError):
            choose(data)

    def test_predecessor_bound_to_drawing(self):
        data = fixture(26)
        result = choose(data)
        request = data["audit"][0]
        read = historical_read(data, result, request)
        self.assertEqual(read["digest"], data["observations"][0]["source"]["digest"])
        result["records"][0]["revisions"][1]["prior_digest"] = request["digest"]
        with self.assertRaisesRegex(ValueError, "prior_digest"):
            historical_read(data, result, request)

    def test_inconsistent_archive_size(self):
        bad = bytearray(archive(["map.txt"]))
        bad[22:26] = (1).to_bytes(4, "little")
        row = observation("a", 2, bytes(bad), name="map.zip", role="drawing")
        item = choose(panel(row))["records"][0]["observations"][0]
        self.assertEqual(item["inspection"], dict(format=None, reason="unsupported_layout"))

    def test_unsafe_archive_and_ambiguous_quantities(self):
        row = observation("a", 2, archive(["../private"]), name="plan.zip", role="drawing")
        result = choose(panel(row))
        self.assertEqual(result["records"][0]["warnings"][0]["reason"], "unsupported_layout")
        body = workbook(("Price schedule", [["Item", "Quantity", "Rate"], ["Lamp", 12, 42],
                                             ["Lamp", 13, 42]]))
        a = observation("a", 2, book(17), label="v1")
        b = observation("b", 3, body, label="v2", previous="v1")
        change, = choose(panel(a, b))["records"][0]["changes"]
        self.assertIsNone(change["material"])

    def test_no_scope_escalation_or_future_processing(self):
        data = fixture(3)
        row = data["observations"][0]
        row["source"]["transfer"]["locator"]["lot"] = "2"
        row["review_sha256"] = review_digest(row)
        with self.assertRaises(ValueError):
            choose(data)
        data = fixture(14)
        data["as_of"] = "2026-04-07T12:55:00Z"
        with self.assertRaises(ValueError):
            choose(data)

    def test_saved_cases_reverse_key_order(self):
        self.assertEqual(CASES["C047.03"], (3, 4))
        self.assertEqual(CASES["C047.25"], (26,))
        with tempfile.TemporaryDirectory() as root, redirect_stdout(StringIO()):
            self.assertEqual(main(["versions", "choose", "--case", "all", "--out", root]), 0)
            for n in range(1, 27):
                with self.subTest(case=n):
                    file = Path(root) / f"P047.{n:02}" / NAME
                    row = json.loads(file.read_text(), object_pairs_hook=lambda p: dict(reversed(p)))
                    self.assertEqual(row["pocket"], f"C047.{n-int(n>3):02}")
                    self.assertEqual(row["replay"], "pass")
                    self.assertTrue(row["mutation_detected"])
                    self.assertEqual(choose(row["fixture"]), row["decision"])

    def test_cli_private_exclusive_and_bounded(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder)
            data = panel(observation("other", 12, book(121), lot="2", label="v7"))
            source = path / "data.json"
            source.write_text(json.dumps(data))
            args = ["versions", "choose", "--input", str(source), "--out", str(path / "receipt")]
            with ThreadPoolExecutor(max_workers=2) as workers:
                results = list(workers.map(main, [args, args]))
            self.assertEqual(sorted(results), [0, 1])
            out = path / "receipt" / NAME
            self.assertEqual(out.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(out.read_text()), choose(data))
            args[-1] = str(path / "failed")
            for raw in ('{"bad":2,"bad":1}', '[]', ' ' * (4*1024*1024) + "{}"):
                source.write_text(raw)
                self.assertEqual(main(args), 1)
            source.unlink()
            source.symlink_to(out)
            self.assertEqual(main(args), 1)
            self.assertFalse((path / "failed" / NAME).exists())
