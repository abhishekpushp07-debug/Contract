"""Fresh scopes, restarts, visibility, conflicts and malformed input."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from unittest.mock import patch

from auditflow import replay, validate
from auditflow.cli import main, CASES, REPORT
from auditflow.fixtures import event, stamp, stream, fixture
from auditflow.proofs import evaluate, prove
from auditflow.oracle import mutate, verify
from identity.model import encode


def sample():
    start = event(1, after="10 mm", lot="19", field="gauge")
    revision = event(2, "10 mm", "12 mm", lot="19", field="gauge", previous="C1")
    other = event(3, after="20 mm", lot="019", field="gauge")
    data = stream(start, revision, other)
    watch = dict(id="engineer", notice="M9", lot="19", field="gauge")
    data.update(watches=[watch, deepcopy(watch), dict(id="elsewhere", notice="M19")])
    return data


class ReplayTests(unittest.TestCase):
    def test_duplicate_reordered_restart_and_complete_retry(self):
        s = sample()
        original = deepcopy(s)
        r = replay(s, {"through": 1})
        self.assertEqual(s, original)
        first = json.loads(encode(r["checkpoint"]))
        s["events"].reverse()
        s["events"].append(deepcopy(s["events"][2]))
        final = replay(s, first)
        self.assertEqual(final["duplicates"], 1)
        self.assertEqual(final["timeline"][:1], r["timeline"])
        self.assertEqual(final["new_events"], [v["event_id"] for v in final["timeline"][1:]])
        self.assertEqual(final["new_matches"], [final["matches"][1]["intent_id"]])
        self.assertEqual(final["checkpoint"], replay(original)["checkpoint"])
        self.assertEqual(final["state"]["M9"], {"19": {"gauge": "12 mm"}, "019": {"gauge": "20 mm"}})
        retry = replay(original, final["checkpoint"])
        self.assertEqual((retry["new_events"], retry["new_matches"]), ([], []))
        self.assertEqual(retry["matches"], final["matches"])
        self.assertTrue(validate(s, first, final))
        final["external_sends"] = 1
        with self.assertRaises(ValueError):
            validate(s, first, final)

    def test_checkpoint_anchors_suffix_owner_scope_and_selection(self):
        s = sample()
        saved = replay(s, dict(through=1))["checkpoint"]
        altered = deepcopy(s)
        altered["events"][-1]["after"] = "18 mm"
        for value in (dict(s, tenant="other"), dict(s, source="other"), altered,
                      dict(s, watches=[]), dict(s, known_at=stamp(3)), dict(s, events=s["events"][:1])):
            with self.assertRaisesRegex(ValueError, "Checkpoint"):
                replay(value, saved)
        for cursor in (dict(saved, cursor=2), dict(saved, cursor=True), dict(saved, events_sha256="0"*64),
                       dict(saved, through=3), {}, dict(through=-1), dict(through=4), dict(through=True)):
            with self.assertRaises(ValueError):
                replay(s, cursor)
        for value in (dict(s, tenant="other"), dict(s, source="other")):
            self.assertNotEqual(replay(value)["new_matches"], replay(s)["new_matches"])
        self.assertNotEqual(replay(altered)["new_events"][-1], replay(s)["new_events"][-1])

    def test_errors_before_matching(self):
        s = sample()
        a = s["events"][0]
        for row in (dict(a, body="wrong"), dict(a, position=True), dict(a, position=0),
                    dict(a, position=2), dict(a, id="duplicate"), dict(a, tenant="other"),
                    dict(a, position=3, id="new"), dict(a, linked="false"), dict(a, observed_at=stamp(1)[:-1]),
                    dict(a, after=4.3), dict(a, after={}), dict(a, after={"name": ["large"]}),
                    dict(a, previous="C1")):
            with self.assertRaises(ValueError):
                replay(dict(s, events=s["events"]+[row]))
        for value in (None, {}, dict(s, send_allowed=True), dict(s, watches=[dict(id="w")]),
                      dict(s, watches=[dict(id="w", notice=n) for n in ("M1", "M9")]),
                      dict(s, events=[a]*2049), dict(s, watches=s["watches"]*50),
                      dict(s, unknown="a"*4194304), dict(reader="unknown", panel={})):
            with self.assertRaises(ValueError):
                replay(value)

    def test_as_of_preserves_later_observation(self):
        s = sample()
        s["events"][1]["observed_at"] = stamp(4)
        before = replay(dict(s, as_of=stamp(2)))
        now = replay(dict(s, as_of=stamp(2), known_at=stamp(4)))
        self.assertEqual((before["deferred"], now["deferred"]), (2, 1))
        self.assertEqual(now["timeline"][-1]["discovery_days"], 2)
        self.assertEqual(now["timeline"][-1]["predecessor"], before["timeline"][0]["revision_id"])
        self.assertFalse(replay(dict(s, known_at="2027-01-01T00:00:00Z"))["state"])

    def test_day_precision_and_missing_hour(self):
        row = event(1, "2027-11-01T13:00", None, effective_at="2027-03-01")
        s = dict(stream(row), as_of="2027-03-01")
        with self.assertRaises(ValueError):
            replay(s)
        s["known_at"] = stamp(1)
        self.assertIsNone(replay(s)["state"]["M9"]["A"]["deadline"])
        with self.assertRaises(ValueError):
            replay(dict(s, events=[row, event(2)]))

    def test_ties_block_even_at_chunk_boundary(self):
        s = sample()
        s["events"][1]["effective_at"] = stamp(1)
        prefix = replay(s, dict(through=1))
        self.assertEqual(prefix["matches"], [])
        self.assertEqual(prefix["unresolved"][0]["reason"], "equal_time_conflict")
        resumed = replay(s, prefix["checkpoint"])
        self.assertEqual(len(resumed["unresolved"]), 2)
        self.assertEqual(resumed["state"], {"M9": {"019": {"gauge": "20 mm"}}})

    def test_fail_closed_on_uncertainty(self):
        for event2, reason in (
            (event(2, "9 mm", "12 mm", lot="19", field="gauge"), "before_mismatch"),
            (event(2, after="2027-02-30T12:00"), "unresolved_deadline"),
            (event(2, after="unknown", field="status"), "unresolved_status"),
            (event(2, "cancelled", "reopened", field="status"), "missing_reopening_lineage"),
            (event(2, "cancelled", "active", field="status"), "missing_reopening_lineage"),
            (event(2, previous="C1", lot="019", field="gauge"), "missing_predecessor"),
        ):
            s = sample()
            s["events"][1] = event2
            r = replay(s)
            self.assertEqual(r["unresolved"][0]["reason"], reason)
            self.assertTrue(r["review_required"])
            self.assertIsNone(r["timeline"][1]["revision_id"])
            self.assertEqual(len(r["matches"]), 1)

    def _transition(self, terminal, target, **details):
        prior = event(1, "active", terminal, field="status")
        change = event(2, terminal, target, field="status", **details)
        s = dict(stream(prior, change), watches=[dict(id="observer", notice="M9")])
        first = replay(s, dict(through=1))
        self.assertEqual(len(first["matches"]), 1)
        result = replay(s, json.loads(encode(first["checkpoint"])))
        self.assertEqual(result["timeline"][0]["after"], terminal)
        self.assertEqual(result["timeline"][1]["after"], target)
        self.assertEqual(result["timeline"], replay(s)["timeline"])
        return result

    def test_terminal_states_do_not_reactivate_on_unsupported_labels(self):
        for prior in ("cancelled", "CANCELED", "Closed", "awarded", "WITHDRAWN"):
            for target in ("active", "Active", "OPEN", "rEopened", "re-opened", "re_opened",
                           "RE OPENED", "resumed", "unknown", "accepting bids", None, {"label": "active"}):
                with self.subTest(prior=prior, target=target):
                    result = self._transition(prior, target)
                    self.assertTrue(result["review_required"])
                    self.assertEqual(result["unresolved"][0]["id"], "C2")
                    self.assertIsNone(result["timeline"][1]["revision_id"])
                    self.assertEqual(result["state"], {})
                    self.assertEqual(result["new_matches"], [])
                    self.assertEqual(len(result["matches"]), 1)

    def test_reopening_requires_terminal_predecessor_in_same_scope(self):
        for prior in ("cancelled", "Canceled", "CLOSED"):
            with self.subTest(prior=prior):
                valid = self._transition(prior, "ReOpened", previous="C1")
                self.assertFalse(valid["review_required"])
                self.assertEqual(valid["state"]["M9"]["A"]["status"], "ReOpened")
                self.assertEqual(len(valid["new_matches"]), 1)
                left, right = valid["timeline"]
                self.assertEqual(right["predecessor"], left["revision_id"])
                wrong = self._transition(prior, "reopened", previous="elsewhere")
                self.assertEqual(wrong["unresolved"][0]["reason"], "missing_predecessor")
                self.assertEqual(wrong["new_matches"], [])
                for target in ("Active", "Open", "re-opened"):
                    self.assertFalse(self._transition(prior, target, previous="C1")["new_matches"])
        for prior in ("withdrawn", "awarded"):
            self.assertFalse(self._transition(prior, "reopened", previous="C1")["new_matches"])
        for detail in (dict(lot="B"), dict(notice="M07")):
            invalid = self._transition("closed", "reopened", previous="C1", **detail)
            self.assertFalse(invalid["new_matches"])
            self.assertEqual(invalid["unresolved"][0]["reason"], "missing_predecessor")
        valid = self._transition("Closed", "awarded")
        self.assertEqual(valid["state"]["M9"]["A"]["status"], "awarded")

    def test_unknown_status_and_case_alias_cannot_create_fresh_activity(self):
        for old, new, field in (("unclear", "active", "status"), ("inactive", "Reopened", "status"),
                                ("closed", "active", "Status"), ("active", "ACTIVE", "status"),
                                ("closed", "OPEN", "STATUS"), (None, "unrecognized", "status")):
            with self.subTest(before=old, after=new, field=field):
                s = stream(event(1, old, new, field=field))
                result = replay(dict(s, watches=[dict(id="watch", notice="M9")]))
                self.assertTrue(result["review_required"])
                self.assertFalse(result["state"])
                self.assertFalse(result["new_matches"])
        initial = event(1, "Notice on file", "Withdrawn by board", field="status")
        result = replay(stream(initial))
        self.assertEqual(result["state"]["M9"]["A"]["status"], "Withdrawn by board")
        redo = event(2, initial["after"], "open", field="status", previous="C1")
        self.assertTrue(replay(stream(initial, redo))["review_required"])

    def test_upstream_evidence_rechecked(self):
        d = fixture(14)["stream"]
        d["panel"][1]["scope"]["lot"] = "8"
        with self.assertRaises(ValueError):
            replay(d)
        d = fixture(8)["stream"]
        d["panel"]["comparison"]["old_hash"] = "f"*64
        with self.assertRaises(ValueError):
            replay(d)
        d = fixture(20)["stream"]
        d["panel"]["events"]["records"][1]["capture"]["body"] += " "
        with self.assertRaises(ValueError):
            replay(d)

    def test_no_network_or_provider_under_replay(self):
        with patch("socket.socket", side_effect=AssertionError("network")):
            d = replay(fixture(15)["stream"])
            self.assertEqual(len(d["matches"]), 1)
            self.assertTrue(d["matches"][0]["suppressed"])
            self.assertEqual(d["external_sends"], 0)
            for flag in ("send_allowed", "fetch_allowed", "download_allowed", "publication_allowed",
                         "publisher_authenticated", "coverage_certified"):
                self.assertFalse(d[flag])


class EvidenceTests(unittest.TestCase):
    def test_projected_status_controls_check_all_representations(self):
        for n, code, wrong in ((9, "A", "cancelled"), (20, "B", "open")):
            original = evaluate(fixture(n))
            verify(n, original)
            altered = deepcopy(original)
            mutate(n, altered)
            victim = altered["run" if n == 9 else "other"]
            self.assertEqual(next(iter(victim["state"].values()))[code]["projected_status"], wrong)
            with self.assertRaises(ValueError):
                verify(n, altered)
            for component in (["run"] if n == 9 else ["run", "other"]):
                for source in ("state", "upstream", "timeline"):
                    with self.subTest(n=n, component=component, source=source):
                        changed = deepcopy(original)
                        run = changed[component]
                        if source == "state":
                            primary = next(iter(run["state"].values()))
                            for lot in (["A", "B", "C"] if n == 9 else ["B"]):
                                primary[lot]["projected_status"] = wrong
                        elif source == "upstream":
                            run["upstream"]["states"][code] = wrong
                        else:
                            row = next(r for r in reversed(run["timeline"]) if r["lot"] == code)
                            row["after"] = wrong
                        with self.assertRaises(ValueError):
                            verify(n, changed)

    def test_every_saved_example_reproduces_after_sorted_disk_reload(self):
        with TemporaryDirectory() as folder:
            path = Path(folder, REPORT)
            for n in range(1, 27):
                with self.subTest(n=n):
                    proof = prove(n)
                    path.write_text(encode(proof), encoding="utf-8")
                    saved = json.loads(path.read_bytes())
                    self.assertEqual(encode(evaluate(saved["fixture"])), encode(saved["decision"]))
                    self.assertEqual(CASES[proof["case"]], (n,))
                    self.assertIn(n, CASES[proof["pocket"]])
            self.assertEqual(CASES["C070.14"], (14, 15))

    def test_cli_private_exclusive_destination(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(folder, "input.json")
            path.write_text(encode(dict(stream=sample())), encoding="utf-8")
            args = ["auditflow", "replay", "--input", str(path), "--out", folder]
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            target = Path(folder, REPORT)
            payload = target.read_bytes()
            self.assertEqual(json.loads(payload), replay(sample()))
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            self.assertEqual(main(args), 1)
            self.assertEqual(target.read_bytes(), payload)
            path.write_text('{"stream": null, "stream": {}}', encoding="utf-8")
            self.assertEqual(main([*args[:-1], str(Path(folder, "duplicate"))]), 1)
            link = Path(folder, "link")
            link.symlink_to(path)
            self.assertEqual(main([*args[:3], str(link), "--out", str(Path(folder, "symlink"))]), 1)
