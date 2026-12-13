from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from revisions import Ledger
from revisions.fixtures import amend, notice
from schemas import apply_revision
from trail import append, archive_ids, observation_id, reconcile_ledger, reconstruct, replay
from trail.cli import REPORT, _save, main
from trail.fixtures import capture, fixture, request, scope


class Journal(unittest.TestCase):
    def test_stored_replays(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(["trail", "reconstruct", "--case", "all", "--out", folder]))
            reports = sorted(Path(folder).glob("*/" + REPORT))
            self.assertEqual(26, len(reports))
            digests = set()
            for n, path in enumerate(reports, 1):
                report = json.loads(path.read_bytes())
                self.assertEqual(0o600, path.stat().st_mode & 0o777)
                self.assertEqual(report["pocket"], f"C089.{n - (n > 5):02}")
                self.assertEqual(report["case"], path.parent.name)
                for variant in (report, json.loads(path.read_bytes(), object_pairs_hook=lambda pairs:
                                                   dict(reversed(pairs)))):
                    self.assertEqual(variant["decision"], replay(variant["fixture"]))
                digests.add(report["mutation_detected"])
            self.assertEqual(26, len(digests))

    def test_caller_changes_and_boundaries(self):
        target = dict(scope("Other"), lot="90", source_key="Bridge", selector="OtherLane")
        start = capture(target, 1, dict(deadline="2026-10-31 09:31 IST", emd="999"))
        next_event = capture(target, 2, dict(status="closed"), day=14)
        panel = request([start, next_event], at=next_event["shown_at"])
        original = deepcopy(panel)
        decision = replay(panel)
        self.assertEqual(original, panel)
        self.assertEqual(decision["snapshot"]["fields"]["emd"], "999")
        self.assertEqual(decision["history"][0]["fields"]["deadline"]["time"]["utc"],
                         "2026-10-31T04:01:00Z")
        self.assertEqual("closed", decision["snapshot"]["fields"]["status"])
        panel["at"] = "2026-06-14T05:59:59Z"
        self.assertNotIn("closed", json.dumps(replay(panel)))
        panel["observation_id"] = observation_id(target, next_event["observation"])
        self.assertEqual("unknown-observation", replay(panel)["status"])
        self.assertNotEqual(panel["observation_id"],
                            observation_id(dict(target, tenant="Else"), next_event["observation"]))

    def test_append(self):
        event = capture(scope(), 1, dict(status="open"))
        rows = append([], event)
        self.assertEqual(rows, append(rows, deepcopy(event)))
        event["adapter"] = "V7"
        with self.assertRaisesRegex(ValueError, "Append a correction"):
            append(rows, event)
        self.assertEqual("V3", rows[0]["event"]["adapter"])
        for index in (0, 1):
            panel = fixture(9)
            panel["context"]["records"][index]["event"]["adapter"] = "V7"
            self.assertEqual(index + 1, replay(panel)["at_record"])
        panel = fixture(9)
        panel["context"]["records"].pop()
        self.assertEqual("broken-chain", replay(panel)["status"])

    def test_approval(self):
        for name, value in (("tenant", "South"), ("source", "Other"), ("active", False),
                            ("role", "document-reviewer"), ("end", "2026-06-16T13:00:00Z")):
            panel = fixture(9)
            panel["context"]["actor"][name] = value
            self.assertEqual("denied", replay(panel)["status"])
        for name, value in (("actor", "Someone"), ("scope", scope("Other")),
                            ("revoked_at", "2026-06-16T13:00:00Z"), ("approver", "AuditLead")):
            panel = fixture(9)
            panel["context"]["request"]["grant"][name] = value
            self.assertEqual("denied", replay(panel)["status"])
        panel = fixture(9)
        panel["context"]["request"].pop("grant")
        self.assertEqual("missing-export-grant", replay(panel)["trace"]["reason"])

    def test_restricted(self):
        panel = fixture(18)
        preview = replay(panel)
        self.assertEqual(set(preview), {"status", "snapshot"})
        self.assertEqual(set(preview["snapshot"]["fields"]), {"deadline", "status"})
        panel["context"]["request"]["terms"]["snapshots"][0]["rules"][0]["effect"] = "deny"
        self.assertEqual("denied", replay(panel)["status"])

    def test_pointer_and_clock_errors(self):
        for field, value in (("release", dict(parser="latest", schema="S4", rules="R2")),
                             ("shown_at", "2026-06-10T05:00:00Z"), ("page_count", 5),
                             ("paragraphs", {"deadline": 1})):
            event = capture(scope(), 1, dict(deadline="20:00"))
            event[field] = value
            with self.assertRaises(ValueError):
                append([], event)
        event = capture(scope(), 1, dict(deadline="20:00"))
        event["observation"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            append([], event)
        for invalid in ("2026-06-14", "2026-06-14T09:01:00", "bad"):
            with self.assertRaises(ValueError):
                replay(dict(fixture(13), at=invalid))
        with self.assertRaises(ValueError):
            replay(dict(fixture(13), extra="x"*1_048_577))

    def test_independence(self):
        for key, value in (("reviewer", "O3"), ("deadline", "11:00"), ("revision", 1),
                           ("page", 1), ("sha256", "a"*64)):
            panel = fixture(24)
            panel["context"]["monitor"]["sample"][key] = value
            self.assertFalse(replay(panel)["monitor"]["reconstruction"]["matches"])

    def test_carried_deadline_evidence(self):
        panel = fixture(24)
        context = panel["context"]
        original = replay(panel)
        changes = capture(context["scope"], 3, dict(status="closed", rate="802"), day=13)
        changes["review"] = dict(field="rate", actor="O4", case="C-15", reason="verified-reading")
        context["records"] = append(context["records"], changes)
        context["request"]["grant"]["head"] = context["records"][-1]["sha256"]
        current = replay(panel)
        self.assertEqual(current["snapshot"]["revision"], 3)
        self.assertEqual(current["snapshot"]["fields"]["deadline"], "17:00")
        self.assertEqual(current["snapshot"]["fields"]["status"], "closed")
        self.assertEqual(current["monitor"], original["monitor"])
        self.assertTrue(current["monitor"]["reconstruction"]["matches"])
        self.assertEqual(current["monitor"]["reconstruction"]["effective_revision"], 2)
        for field, wrong in (("revision", 3), ("reviewer", "O3"), ("paragraph", 3),
                             ("sha256", changes["observation"]["sha256"])):
            stale = deepcopy(panel)
            stale["context"]["monitor"]["sample"][field] = wrong
            self.assertFalse(replay(stale)["monitor"]["reconstruction"]["matches"])

    def test_unsigned_replacement_supersedes(self):
        for value in ("18:30", "17:00"):
            panel = fixture(24)
            ctx = panel["context"]
            third = capture(ctx["scope"], 3, dict(status="closed"), day=13)
            fourth = capture(ctx["scope"], 4, dict(deadline=value), day=14)
            ctx["records"] = append(append(ctx["records"], third), fourth)
            ctx["request"]["grant"]["head"] = ctx["records"][-1]["sha256"]
            prior = replay(dict(panel, at="2026-06-14T05:59:59Z"))
            self.assertTrue(prior["monitor"]["reconstruction"]["matches"])
            current = replay(dict(panel, at=fourth["shown_at"]))
            self.assertEqual(current["snapshot"]["fields"]["deadline"], value)
            self.assertEqual(current["monitor"]["reconstruction"],
                             dict(matches=False, independent=False, published=value, effective_revision=4))
            if value != "17:00":
                change = current["history"][3]["changes"]["deadline"]
                self.assertEqual(change["before"], current["history"][1]["fields"]["deadline"])
                self.assertEqual(change["after"], current["history"][3]["fields"]["deadline"])
            else:
                self.assertNotIn("deadline", current["history"][3]["changes"])
            # Even a reading of the replacement still needs a signature and a reviewer.
            ctx["monitor"]["sample"].update(revision=4, deadline=value, sha256=fourth["observation"]["sha256"])
            self.assertFalse(replay(panel)["monitor"]["reconstruction"]["matches"])

    def test_missing_or_wrong_field_review(self):
        panel = request([capture(scope(), 1, dict(status="open"))])
        panel["context"]["monitor"] = fixture(24)["context"]["monitor"]
        decision = replay(panel)
        self.assertNotIn("deadline", decision["snapshot"]["fields"])
        self.assertEqual(decision["monitor"]["reconstruction"],
                         dict(matches=False, independent=False, published=None, effective_revision=None))
        blank = capture(scope(), 2, dict(deadline="15:00"), day=12)
        blank["observation"]["fields"][0]["raw"] = None
        with self.assertRaises(ValueError):
            append(panel["context"]["records"], blank)
        example = fixture(24)
        initial, correction = [r["event"] for r in example["context"]["records"]]
        correction["review"]["field"] = "emd"
        panel = request([initial, correction])
        panel["context"]["monitor"] = example["context"]["monitor"]
        match = replay(panel)["monitor"]["reconstruction"]
        self.assertFalse(match["independent"])
        self.assertFalse(match["matches"])

    def test_later_signed_replacement(self):
        initial = fixture(24)
        events = [r["event"] for r in initial["context"]["records"]]
        replacement = capture(scope(), 3, dict(deadline="19:00"), day=13)
        replacement.update(review=dict(actor="Editor", case="Deadline3", reason="issuer-correction",
                                       field="deadline"),
                           signature=dict(signer="Board", page=6, sha256=replacement["observation"]["sha256"]))
        panel = request([*events, replacement, capture(scope(), 4, dict(status="closed"), day=14)])
        panel["context"]["monitor"] = initial["context"]["monitor"]
        self.assertFalse(replay(panel)["monitor"]["reconstruction"]["matches"])
        sample = panel["context"]["monitor"]["sample"]
        sample.update(deadline="19:00", revision=3, sha256=replacement["signature"]["sha256"])
        self.assertTrue(replay(panel)["monitor"]["reconstruction"]["matches"])
        sample["reviewer"] = "Editor"
        self.assertFalse(replay(panel)["monitor"]["reconstruction"]["matches"])

    def test_archive(self):
        moment = "2026-12-11T21:00:28Z"
        for lot, versions, deadline, order in (("01", 1, "2026-06-10T15:00", [1]),
                                                ("02", 3, "2026-06-22T15:00", [3, 1, 2])):
            ids = archive_ids("bsbccl-nit04-2026", lot)
            self.assertEqual(len(ids), versions)
            decision = reconstruct(ids[0], moment)
            self.assertEqual(decision["snapshot"]["fields"]["deadline"], deadline)
            self.assertEqual(decision["observation_order"], order)
            self.assertTrue(all(r["page"] == 1 and r["issuer_local"]["utc"] is None
                                for r in decision["history"]))
            self.assertEqual(reconstruct(ids[0], "2026-06-13T20:00:00Z")["status"], "unknown-observation")
        early = reconstruct(ids[2], "2026-12-11T21:00:20Z")
        self.assertEqual(early["status"], "incomplete")
        self.assertIsNone(early["snapshot"])
        self.assertEqual(early["observation_order"], [3, 1])

    def test_ledger(self):
        first = notice()
        scope_data = dict(first["scope"], origin="https://board.example", source="Bridge")
        event = capture(scope_data, 1, dict(deadline="2026-05-10T14:00"))
        capture_data = event["observation"]
        receipt = first["panel"]["invitation"]["events"][0]["evidence"]
        receipt["sha256"] = sha256(b64decode(capture_data["body_b64"])).hexdigest()
        capture_data.update(observed_at=receipt["observed_at"], fetched_at=receipt["observed_at"],
                            processed_at=first["panel"]["known_at"], url=receipt["url"])
        event.update(shown_at=first["panel"]["known_at"])
        panel = request([event])
        with TemporaryDirectory() as root:
            db = Path(root) / "ledger.sqlite"
            with Ledger(db) as store:
                store.publish(first)
            self.assertEqual(reconcile_ledger(panel, db)["revisions"], 1)
            plan = dict(action="migrate", retention="approved_private", batch_size=1,
                        steps=["expand", "finish", "cutover"], scopes=[first["scope"]])
            apply_revision(plan, database=db)
            self.assertEqual(reconcile_ledger(panel, db)["revisions"], 1)
            with sqlite3.connect(db) as con:
                con.execute("DROP TRIGGER immutable_revision")
            con.close()
            with self.assertRaisesRegex(ValueError, "Schema checksum"):
                reconcile_ledger(panel, db)

    def test_ledger_reuses_only_current_deadline_receipt(self):
        first = notice()
        unit = dict(first["scope"], origin="https://board.example", source="Bridge")
        event = capture(unit, 1, dict(deadline="2026-05-10T14:00"))
        receipt = first["panel"]["invitation"]["events"][0]["evidence"]
        receipt["sha256"] = event["observation"]["sha256"]
        event["observation"].update(url=receipt["url"], observed_at=receipt["observed_at"],
                                    fetched_at=receipt["observed_at"], processed_at=first["panel"]["known_at"])
        event["shown_at"] = first["panel"]["known_at"]
        update = amend(first, "p2 | 8 | specification | Galvanized steel | Steel plate")
        with TemporaryDirectory() as root:
            db = Path(root) / "ledger.sqlite"
            with Ledger(db) as store:
                store.publish(first)
                store.publish(update)
            second = capture(unit, 2, dict(status="open"), day=14)
            second["shown_at"] = update["panel"]["known_at"]
            second["observation"].update(observed_at=second["shown_at"], fetched_at=second["shown_at"],
                                         processed_at=second["shown_at"])
            self.assertEqual(reconcile_ledger(request([event, second]), db)["revisions"], 2)
            stale = deepcopy(second)
            stale["observation"]["fields"] = deepcopy(event["observation"]["fields"])
            stale["paragraphs"] = event["paragraphs"]
            for key in ("body_b64", "sha256"):
                stale["observation"][key] = event["observation"][key]
            with self.assertRaisesRegex(ValueError, "Ledger evidence differs"):
                reconcile_ledger(request([event, stale]), db)

    def test_files(self):
        with TemporaryDirectory() as root, redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            dest = Path(root)
            source = dest / "request.json"
            cmd = ["trail", "reconstruct", "--input", str(source), "--out", root]
            for data in ('{"a":1,"a":2}', "x"*1048577):
                source.write_text(data)
                self.assertEqual(main(cmd), 1)
            source.write_text(json.dumps(fixture(9)))
            self.assertEqual(main(cmd), 0)
            old = (dest/REPORT).read_bytes()
            self.assertEqual(main(cmd), 1)
            self.assertEqual(old, (dest/REPORT).read_bytes())
            alias = dest / "alias"
            alias.symlink_to(source)
            self.assertEqual(main([*cmd[:3], str(alias), "--out", str(dest/"alias-out")]), 1)
            def compete(i):
                try:
                    _save(dest/"race", dict(result=i))
                    return True
                except FileExistsError:
                    return False
            with ThreadPoolExecutor(max_workers=3) as pool:
                self.assertEqual(1, sum(pool.map(compete, range(3))))
