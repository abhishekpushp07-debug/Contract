from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from adapter import replay
from documents.fixtures import pdf
from identity.model import encode
from versions.fixtures import observation
from versions import review_digest
from amendments import discover_amendments, validate
from amendments.cli import main, CASES, REPORT
from amendments.fixtures import CURRENT, NOW, fixture, row, stream, file_history


def run(*scans, **kw):
    return discover_amendments(dict(as_of=NOW, scans=list(scans), **kw))


def replace_html(page, before, after):
    capture = page["capture"]
    raw = b64decode(capture["body_b64"])
    if before not in raw:
        raise AssertionError("No matching source")
    body = raw.replace(before, after)
    capture.update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())


class DiscoveryTests(unittest.TestCase):
    def test_three_channels_two_discoveries(self):
        new = stream("corrections", [[row("T92", "A-018", body="Corrected notice")]], [[]])
        cosmetic = stream("notices", [[row("T92", body="Try   again")]], [[row("T92", body="Try again")]])
        result = run(new, cosmetic, files=file_history())
        self.assertEqual(["new_id", "file_hash"], [c["trigger"] for c in result["candidates"]])
        self.assertEqual(1, len(result["cosmetic"]))
        self.assertFalse(result["queue"])
        self.assertFalse(result["network_started"] or result["publication_allowed"])
        self.assertNotIn("body_b64", encode(result))

    def test_same_id_in_other_tenant_lot_and_parent(self):
        rows = [row("R44", "007", lot="02"), row("R44", "007", lot="2"), row("R45", "007", lot="2")]
        d = run(stream("corrections", [rows]), stream("corrections", [rows], tenant="west"))
        self.assertEqual(6, len({c["id"] for c in d["candidates"]}))
        self.assertEqual(6, len(d["queue"]))

    def test_unreviewed_syndication_kept_separate(self):
        data = fixture(12)
        del data["syndications"]
        self.assertEqual(2, len(discover_amendments(data)["candidates"]))

    def test_mismatched_citation_does_not_join_buyers(self):
        data = fixture(12)
        other = stream("corrections", [[row(native="C-8", published="2026-04-07T10:00:00Z")]],
                       buyer="gardens", portal="district")
        data["scans"][1] = other
        ref = replay(other["current"][0])["observations"][0]["reference"]
        data["syndications"][0]["secondary"] = ref
        with self.assertRaisesRegex(ValueError, "syndication"):
            discover_amendments(data)

    def test_daily_and_archive_keep_identity(self):
        item = row("B1", "CR-02")
        result = run(stream("archive", [[item]]), stream("corrections", [[item]]))
        self.assertEqual(2, len(result["candidates"][0]["observations"]))
        self.assertEqual([], result["reconciliation"])
        self.assertEqual([], run(stream("archive", [[item]]),
                                 stream("corrections", [[item]], [[item]]))["candidates"])

    def test_repeated_boundary_same_id_conflict_and_moved_page(self):
        original = row("B1", "CR-02")
        board = stream("corrections", [[original], [original]])
        d = run(board)
        self.assertEqual(1, len(d["candidates"]))
        self.assertEqual(2, len(d["checks"][0]["current"]["pages"]))
        replace_html(board["current"][1], b"20 April", b"27 April")
        with self.assertRaisesRegex(ValueError, "Conflicting observations"):
            run(board)

    def test_checkpoint_is_output_bound_and_tail_is_read(self):
        a, b, c = (row("R", n) for n in ("V1", "V2", "V3"))
        item = stream("corrections", [[a], [b], [c]], [[a], [b]])
        d = run(dict(channel="corrections", current=item["previous"]))
        item["cursor"] = json.loads(encode(d["checks"][0]["current"]["cursor"]))
        current = run(item)
        self.assertEqual([2, 1, 3], current["checks"][0]["inspected_pages"])
        self.assertEqual("V3", current["candidates"][0]["identity"]["native"])
        item["cursor"]["page"] = 1
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            run(item)

    def test_tampered_and_truncated_pages(self):
        for variation in ("wrong_hash", "missing", "wrong_route", "bad_link", "wrong_tenant", "login"):
            item = stream("corrections", [[row(native="C1")], [row(native="C2")]])
            first, second = item["current"]
            if variation == "wrong_hash":
                first["capture"]["sha256"] = "0"*64
            elif variation == "missing":
                item["current"].pop()
            elif variation == "wrong_route":
                replace_html(first, b"corrections/2", b"notices/2")
            elif variation == "bad_link":
                replace_html(second, b"C2.pdf", b"C2.pdf?signature=private")
            elif variation == "wrong_tenant":
                second["request"]["tenant"] = "wrong"
            else:
                replace_html(second, b"<table>", b"<h1>Login required</h1><table>")
            with self.subTest(variation=variation), self.assertRaises(ValueError):
                run(item)

    def test_unrelated_snapshots_and_bad_clocks(self):
        for variation in ("scope", "future", "zone", "stale", "outage"):
            data = fixture(25)
            item = data["scans"][0]
            if variation == "scope":
                item["previous"] = stream("notices", [[row()]], at="2026-04-07T09:00:00Z",
                                          tenant="south")["current"]
            elif variation == "future":
                item["current"] = stream("notices", [[row(changed="2026-04-07T12:10:00Z")]])["current"]
            elif variation == "zone":
                item["current"] = stream("notices", [[row(changed="2026-04-07T09:10:00")]])["current"]
            elif variation == "stale":
                item["previous"] = item["current"]
            else:
                data["outages"] = fixture(22)["outages"]
                data["outages"][0]["end"] = "2026-04-07T11:20:00Z"
            with self.subTest(variation=variation), self.assertRaises(ValueError):
                discover_amendments(data)

    def test_clocks_do_not_substitute_for_each_other(self):
        item = stream("corrections", [[row(native="K2", visible="2026-04-07T10:10:00Z")]])
        item["current"][0]["capture"].update(fetched_at="2026-04-07T10:13:01Z",
                                            processed_at="2026-04-07T11:40:00Z")
        result = run(item)
        self.assertEqual(181, result["candidates"][0]["lag_seconds"])
        self.assertIsNone(result["candidates"][0]["published_at"])
        self.assertEqual(CURRENT, result["candidates"][0]["first_seen"])

    def test_partial_manifest_no_disappearance(self):
        before = row(documents=["SBD", "BOQ"])
        partial = row(documents=["SBD"], extent="partial")
        d = run(stream("notices", [[partial]], [[before]]))
        self.assertEqual([], d["candidates"])
        self.assertTrue(d["warnings"])
        changed = row(documents=["BOQ", "SBD"])
        self.assertEqual([], run(stream("notices", [[changed]], [[before]]))["candidates"])
        moved = stream("notices", [[changed]], [[before]])
        replace_html(moved["current"][0], b"/docs/SBD.pdf", b"/docs/SBD2.pdf")
        self.assertEqual(["SBD"], run(moved)["candidates"][0]["changes"][0]["moved"])

    def test_only_whitespace_with_token_boundaries_preserved(self):
        panel = stream("notices", [[row(body=" A\t50  INR ")]], [[row(body="A 50 INR")]])
        self.assertEqual(1, len(run(panel)["cosmetic"]))
        panel = stream("notices", [[row(body="A 50 INR")]], [[row(body="A 5 0 INR")]])
        self.assertEqual("body_hash", run(panel)["candidates"][0]["trigger"])

    def test_other_lots_mirrors_and_alternate_urls(self):
        def sample(ref, minute, text, **kw):
            return observation(ref, minute, pdf([text]), role="nit", name="notice.pdf", **kw)
        a = sample("original", 2, "old")
        rows = [a, sample("other", 9, "other", lot="2"), sample("mirror", 15, "bogus", mirror=True),
                sample("alternate", 24, "old", path="docs/relay.pdf"),
                sample("new", 36, "corrected"), sample("relay", 40, "old", path="docs/relay.pdf")]
        d = run(files=dict(as_of=NOW, observations=list(reversed(rows))))
        candidate, = d["candidates"]
        self.assertTrue(candidate["same_url"])
        self.assertEqual(["original", "new"], candidate["observations"])

    def test_modified_bytes_and_expired_rights(self):
        for variation in ("bytes", "rights", "cutoff"):
            data = fixture(5)
            first = data["files"]["observations"][0]
            if variation == "bytes":
                first["source"]["body_b64"] = b64encode(pdf(["Replaced"])).decode()
            elif variation == "rights":
                rules = first["source"]["policy"]["snapshots"][0]["rules"]
                next(r for r in rules if r["action"] == "retain")["end"] = "2026-04-07T12:20:00Z"
            else:
                data["as_of"] = "2026-04-07T14:12:00Z"
            first["review_sha256"] = review_digest(first)
            with self.subTest(variation=variation), self.assertRaises(ValueError):
                discover_amendments(data)

    def test_no_extra_inputs_or_mutations(self):
        data = fixture(9)
        prior = deepcopy(data)
        decision = discover_amendments(data)
        decision["candidates"][0]["applied"] = 0
        with self.assertRaisesRegex(ValueError, "Changed candidates"):
            validate(data, decision)
        self.assertEqual(prior, data)
        for bad in (None, [], dict(data, mock=1), dict(data, scans=[]),
                    dict(data, scans=data["scans"]*17), dict(data, as_of="0"*4194305)):
            with self.assertRaises(ValueError):
                discover_amendments(bad)


class CommandTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.prefix = ["amendments", "discover-amendments", "--out", str(self.root)]

    def test_reload_every_saved_result_and_reversed_maps(self):
        self.assertEqual((10, 11), CASES["C061.10"])
        with redirect_stdout(StringIO()):
            self.assertEqual(0, main(self.prefix + ["--case", "all"]))
        for i in range(1, 27):
            path = self.root / f"P061.{i:02}" / REPORT
            stored = json.loads(path.read_bytes(), object_pairs_hook=lambda pairs: dict(reversed(pairs)))
            self.assertEqual(f"C061.{i - int(i>10):02}", stored["pocket"])
            self.assertIn(i, CASES[stored["pocket"]])
            self.assertEqual(encode(stored["decision"]), encode(discover_amendments(stored["fixture"])))

    def test_private_caller_and_exclusive_competing_writes(self):
        src = self.root / "source.json"
        src.write_text(encode(fixture(14)), encoding="utf-8")
        args = self.prefix + ["--input", str(src)]
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), ThreadPoolExecutor(2) as pool:
            self.assertEqual([0, 1], sorted(pool.map(main, [args, args])))
        out = self.root / REPORT
        self.assertEqual(0o600, out.stat().st_mode & 0o777)
        self.assertTrue(validate(fixture(14), json.loads(out.read_bytes())))

    def test_duplicate_keys_and_oversized_files(self):
        src = self.root / "input.json"
        for body in ('{"scans":[],' + encode(fixture(1))[1:], " " * 4194305):
            src.write_text(body, encoding="utf-8")
            with redirect_stderr(StringIO()):
                self.assertEqual(1, main(self.prefix + ["--input", str(src)]))
            self.assertFalse((self.root / REPORT).exists())
