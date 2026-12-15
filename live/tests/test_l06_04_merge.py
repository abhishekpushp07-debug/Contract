"""L06.04 Merge: source editions (E/gepnic, E/bihar) become the one edition the site serves."""
import contextlib
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import os

import _l04_support as l4
import _l06_support as f
from live import edition_files as files
from live import editions as ed
from live import gepnic_export as ex
from live import gepnic_store as st

NOW = datetime(2026, 12, 20, 7, 0, tzinfo=timezone.utc)
MERGED = f.FIXTURES / "merged-edition.json"
MERGED_MANIFEST = f.FIXTURES / "merged-current.json"
ORDER = ["gepnic-demo-2026_DEMO_100002_1", "gepnic-demo-2026_DEMO_100001_1", "bihar-900002",
         "gepnic-alt-2026_ALT_200001_1", "bihar-900001", "bihar-900008"]


def put(root, name, records, stale="2026-12-20T12:00:00Z", **change):
    """A valid source edition and manifest in root/name (the manifest keys can be changed)."""
    folder = root / name
    folder.mkdir(exist_ok=True)
    payload = st.canon(records)
    digest = sha256(payload).hexdigest()
    manifest = {"count": len(records), "edition": digest, "file": f"{name}-{digest[:16]}.json",
                "generated_at": "2026-12-20T06:00:00Z", "stale_after": stale} | change
    (folder / f"{name}-{digest[:16]}.json").write_bytes(payload)
    (folder / "current.json").write_bytes(st.canon(manifest))
    return folder


def sources(root):
    """The gepnic and bihar fixture editions, laid out as their exporters leave them."""
    for name, edition, manifest in (("gepnic", l4.FIXTURE, l4.MANIFEST), ("bihar", f.EDITION, f.MANIFEST)):
        folder = root / name
        folder.mkdir()
        (folder / json.loads(manifest.read_bytes())["file"]).write_bytes(edition.read_bytes())
        (folder / "current.json").write_bytes(manifest.read_bytes())


def record(ident, deadline="2026-12-22T10:00", **change):
    base = {"id": ident, "reference": "R/" + ident, "title": "Supply of chairs", "buyer": "Demo Department",
            "category": "Furniture", "source": "https://etenders.demo.example/", "checked": "2026-12-20T06:00:00+00:00",
            "lots": [{"id": "notice", "title": "Supply of chairs", "evidence": [], "changes": [], "notes": [],
                      "aliases": [], "timeZone": "IST"} | ({"deadline": deadline} if deadline else {})]}
    return base | change


class Merge(f.Offline):
    def setUp(self):
        super().setUp()
        sources(self.editions)

    def run_merge(self, now=NOW, names=("gepnic", "bihar"), editions=None):
        return ed.run(editions or self.editions, list(names), now)

    def served(self):
        manifest = json.loads((self.editions / "current.json").read_text())
        return manifest, json.loads((self.editions / manifest["file"]).read_text())


class Fixed(Merge):
    def test_two_sources_become_the_exact_merged_edition_and_manifest(self):
        code, out = self.run_merge()
        digest = out["edition"]
        self.assertEqual((code, out), (0, {"changed": True, "dropped": {}, "edition": digest, "exported": 6,
                                           "sources": {"bihar": 3, "gepnic": 3}, "status": "written"}))
        self.assertEqual((self.editions / f"edition-{digest[:16]}.json").read_bytes(), MERGED.read_bytes())
        self.assertEqual((self.editions / "current.json").read_bytes(), MERGED_MANIFEST.read_bytes())
        self.assertEqual(json.loads(MERGED_MANIFEST.read_bytes()),
                         {"count": 6, "edition": digest, "file": f"edition-{digest[:16]}.json",
                          "generated_at": "2026-12-20T07:00:00Z", "stale_after": "2026-12-20T12:00:00Z"})
        self.assertEqual([r["id"] for r in json.loads(MERGED.read_bytes())], ORDER)
        self.assertEqual(sorted(p.name for p in self.editions.iterdir()),
                         ["bihar", "current.json", f"edition-{digest[:16]}.json", "gepnic"])

    def test_the_merged_records_are_the_source_records_unchanged(self):
        self.run_merge()
        records = {r["id"]: r for r in self.served()[1]}
        own = json.loads(f.EDITION.read_bytes()) + json.loads(l4.FIXTURE.read_bytes())
        self.assertEqual(sorted(records), sorted(r["id"] for r in own))
        self.assertTrue(all(records[r["id"]] == r for r in own))
        self.assertTrue(all(ex.valid(r) for r in records.values()))

    def test_ties_sort_by_id_and_a_record_without_a_deadline_comes_last(self):
        put(self.editions, "one", [record("b-2"), record("a-9", deadline=None), record("a-1"), record("c-0", "2026-12-21T09:00")])
        code, out = self.run_merge(names=("one",))
        self.assertEqual((code, out["exported"]), (0, 4))
        self.assertEqual([r["id"] for r in self.served()[1]], ["c-0", "a-1", "b-2", "a-9"])

    def test_the_manifest_goes_stale_with_the_earliest_source(self):
        put(self.editions, "one", [record("x-1")], stale="2026-12-20T09:30:00Z")
        self.run_merge(names=("gepnic", "bihar", "one"))
        self.assertEqual(self.served()[0]["stale_after"], "2026-12-20T09:30:00Z")


class Refusal(Merge):
    """One domain mutation: the same tender id in two sources. Refused, and every byte stays."""
    def test_a_duplicate_id_across_sources_refuses_the_merge_and_changes_nothing(self):
        self.run_merge()
        bihar = json.loads(f.EDITION.read_bytes())
        bihar[0]["id"] = "gepnic-demo-2026_DEMO_100001_1"
        put(self.editions, "bihar", bihar)
        before = f.files(self.dir)
        code, out = self.run_merge()
        self.assertEqual((code, out["status"], out["reasons"], out["edition"], out["changed"], out["exported"]),
                         (2, "refused", ["duplicate-id"], None, False, 0))
        self.assertEqual(out["sources"], {"bihar": 3, "gepnic": 3})
        self.assertEqual(f.files(self.dir), before)

    def test_a_refusal_on_a_fresh_directory_creates_nothing(self):
        bihar = json.loads(f.EDITION.read_bytes())
        bihar[0]["id"] = "gepnic-demo-2026_DEMO_100001_1"
        put(self.editions, "bihar", bihar)
        before = f.files(self.dir)
        self.assertEqual(self.run_merge()[0], 2)
        self.assertEqual(f.files(self.dir), before)
        self.assertFalse((self.editions / "current.json").exists())

    def test_the_same_id_twice_inside_one_source_drops_that_source_alone(self):
        put(self.editions, "bihar", [record("dup-1"), record("dup-1", "2026-12-23T10:00")])
        code, out = self.run_merge()
        self.assertEqual((code, out["dropped"], out["sources"], out["exported"]), (0, {"corrupt": 1}, {"gepnic": 3}, 3))


class Replay(Merge):
    def test_the_same_merge_again_writes_nothing(self):
        self.run_merge()
        before = f.files(self.dir)
        code, out = self.run_merge()
        self.assertEqual((code, out["status"], out["changed"], out["exported"]), (0, "unchanged", False, 6))
        self.assertEqual(f.files(self.dir), before)

    def test_the_same_sources_later_keep_the_manifest_as_it_is(self):
        self.run_merge()
        before = f.files(self.dir)
        for hours in (1, 3, 4, 4.9):
            self.assertEqual(self.run_merge(NOW + timedelta(hours=hours))[1]["changed"], False)
        self.assertEqual(f.files(self.dir), before)

    def test_a_damaged_merged_edition_or_manifest_is_put_right_again(self):
        self.run_merge()
        name = self.served()[0]["file"]
        good = (self.editions / name).read_bytes()
        (self.editions / name).write_bytes(good + b" ")
        self.assertEqual((self.run_merge()[1]["changed"], (self.editions / name).read_bytes()), (True, good))
        inode = (self.editions / name).stat().st_ino
        for broken in (b"{}", b"x", (self.editions / "current.json").read_bytes().replace(b"T12:00", b"T13:00")):
            (self.editions / "current.json").write_bytes(broken)
            self.assertEqual(self.run_merge()[1]["changed"], True)
            self.assertEqual((self.editions / "current.json").read_bytes(), MERGED_MANIFEST.read_bytes())
        self.assertEqual((self.editions / name).stat().st_ino, inode)

    def test_only_three_merged_files_stay_and_the_current_one_always(self):
        seen = []
        for number in range(5):
            put(self.editions, "one", [record(f"n-{number}")])
            code, out = self.run_merge(names=("one",))
            seen.append(out["edition"])
            self.assertEqual(self.served()[0]["file"], f"edition-{out['edition'][:16]}.json")
        kept = sorted(p.name for p in self.editions.glob("edition-*.json"))
        self.assertEqual(kept, sorted(f"edition-{d[:16]}.json" for d in seen[2:]))
        self.assertTrue((self.editions / "gepnic" / "current.json").exists())  # sources are never pruned

    def test_old_temp_files_are_swept_after_a_write(self):
        old, new = self.editions / ".gepnic-old.tmp", self.editions / ".gepnic-new.tmp"
        old.write_bytes(b"x"), new.write_bytes(b"x")
        os.utime(old, (1, 1))
        self.run_merge()
        self.assertEqual((old.exists(), new.exists()), (False, True))


class Drops(Merge):
    def merged_only(self, reason, name="bihar", now=NOW):
        code, out = self.run_merge(now)
        self.assertEqual((code, out["dropped"], out["sources"], out["exported"]), (0, {reason: 1}, {"gepnic": 3}, 3), reason)
        manifest, records = self.served()
        self.assertEqual((manifest["stale_after"], len(records)), ("2026-12-21T14:00:00Z", 3))
        self.assertTrue(all(r["id"].startswith("gepnic-") for r in records))

    def test_a_stale_source_is_dropped_at_its_stale_after_and_not_before(self):
        self.assertEqual(self.run_merge(datetime(2026, 12, 20, 11, 59, 59, tzinfo=timezone.utc))[1]["dropped"], {})
        self.merged_only("stale", now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))

    def test_a_missing_manifest_or_folder_drops_the_source(self):
        (self.editions / "bihar" / "current.json").unlink()
        self.merged_only("missing")
        for path in (self.editions / "bihar").iterdir():
            path.unlink()
        (self.editions / "bihar").rmdir()
        self.merged_only("missing")

    def test_a_corrupt_manifest_or_edition_drops_the_source(self):
        manifest = json.loads(f.MANIFEST.read_bytes())
        name = manifest["file"]
        folder = self.editions / "bihar"
        good = (folder / name).read_bytes()
        records = json.loads(good)
        bad_record = [dict(records[0], buyer=" padded ")] + records[1:]
        no_url = [dict(records[0], source="not a url")] + records[1:]
        cases = {
            "not json": lambda: (folder / "current.json").write_bytes(b"nope"),
            "empty": lambda: (folder / "current.json").write_bytes(b""),
            "not an object": lambda: (folder / "current.json").write_bytes(b"[]"),
            "huge": lambda: (folder / "current.json").write_bytes(b"{" + b" " * 5000 + b"}"),
            "missing key": lambda: (folder / "current.json").write_bytes(st.canon({k: v for k, v in manifest.items() if k != "stale_after"})),
            "extra key": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"x": 1})),
            "short digest": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"edition": "ab"})),
            "other digest": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"edition": "0" * 64})),
            "bad count": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"count": 4})),
            "bool count": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"count": True})),
            "negative count": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"count": -1})),
            "bad stamp": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"stale_after": "2026-12-20"})),
            "bad generated_at": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"generated_at": 5})),
            "path in file": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"file": "../gepnic/" + name})),
            "non-ASCII file name": lambda: ((folder / "\u00e9.json").write_bytes(good),
                                           (folder / "current.json").write_bytes(st.canon(manifest | {"file": "\u00e9.json"}))),
            "file is current.json": lambda: (folder / "current.json").write_bytes(st.canon(manifest | {"file": "current.json"})),
            "no edition file": lambda: (folder / name).unlink(),
            "edition changed": lambda: (folder / name).write_bytes(good.replace(b"Demo", b"Demx", 1)),
            "edition empty": lambda: (folder / name).write_bytes(b""),
            "edition not json": lambda: (folder / name).write_bytes(b"[" + good),
            "edition not a list": lambda: put(self.editions, "bihar", {"a": 1}),
            "edition of non-objects": lambda: put(self.editions, "bihar", [1, 2, 3]),
            "record invalid": lambda: put(self.editions, "bihar", bad_record),
            "source invalid": lambda: put(self.editions, "bihar", no_url),
            "a directory": lambda: ((folder / name).unlink(), (folder / name).mkdir()),
            "a symlink to the same bytes": lambda: ((folder.parent / "elsewhere.json").write_bytes(good), (folder / name).unlink(),
                                                    (folder / name).symlink_to(folder.parent / "elsewhere.json")),
            "a valid edition over the size limit": lambda: self.oversized(folder, manifest, good),
        }
        for label, damage in cases.items():
            with self.subTest(label):
                for path in list(folder.iterdir()):
                    if path.is_dir() and not path.is_symlink():
                        path.rmdir()
                    else:
                        path.unlink()
                (folder / name).write_bytes(good)
                (folder / "current.json").write_bytes(f.MANIFEST.read_bytes())
                damage()
                self.merged_only("corrupt")
                for path in self.editions.glob("edition-*.json"):
                    path.unlink()
                (self.editions / "elsewhere.json").unlink(missing_ok=True)

    def oversized(self, folder, manifest, good):
        """The same records and a matching digest, padded with whitespace past the 64 MiB the site accepts."""
        payload = good + b" " * (ex.LIMIT + 1 - len(good))
        (folder / manifest["file"]).write_bytes(payload)
        (folder / "current.json").write_bytes(st.canon(manifest | {"edition": sha256(payload).hexdigest()}))

    def test_with_no_usable_source_nothing_is_written(self):
        self.run_merge()
        before = f.files(self.dir)
        code, out = self.run_merge(NOW + timedelta(days=3))
        self.assertEqual((code, out["reasons"], out["dropped"], out["sources"], out["status"]),
                         (2, ["no-sources"], {"stale": 2}, {}, "refused"))
        self.assertEqual(f.files(self.dir), before)
        code, out = self.run_merge(names=("nowhere",))
        self.assertEqual((code, out["reasons"], out["dropped"]), (2, ["no-sources"], {"missing": 1}))
        self.assertEqual(f.files(self.dir), before)


class Arguments(Merge):
    def test_bad_names_and_directories_are_refused_before_anything_is_read(self):
        before = f.files(self.dir)
        for names in ([], ["gepnic", "gepnic"], ["../gepnic"], ["Gepnic"], [""], ["gepnic/"], ["a b"], ["x" * 33]):
            with self.subTest(names=names):
                self.assertEqual(self.run_merge(names=names)[1]["reasons"], ["bad-source-name"])
        self.assertEqual(self.run_merge(editions=self.dir / "nowhere")[1]["reasons"], ["editions-dir-missing"])
        self.assertEqual(f.files(self.dir), before)

    def test_a_write_error_is_an_io_error_and_keeps_the_last_edition(self):
        from unittest.mock import patch
        self.run_merge()
        put(self.editions, "one", [record("o-1")])
        before = f.files(self.editions)
        with patch("live.gepnic_export.write_atomic", side_effect=OSError("disk")):
            code, out = self.run_merge(names=("one",))
        self.assertEqual((code, out["status"]), (3, "io-error"))
        self.assertEqual(f.files(self.editions), before)


class Entry(Merge):
    def main(self, *extra, names=("gepnic", "bihar")):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = ed.main(["--editions-dir", str(self.editions), "--sources", *names, *extra])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def test_one_line_of_counts_and_no_tender_text(self):
        code, out = self.main("--now", "2026-12-20T12:30:00+05:30")
        digest = sha256(MERGED.read_bytes()).hexdigest()
        self.assertEqual((code, out), (0, '{"changed":true,"dropped":{},"edition":"%s","exported":6,'
                                          '"sources":{"bihar":3,"gepnic":3},"status":"written"}\n' % digest))
        for text in ("Demo", "DWD/", "pipeline", "900001", "laptops"):
            self.assertNotIn(text, out)

    def test_exit_codes_and_the_refusal_line(self):
        self.assertEqual(self.main("--now", "2026-12-20T07:00:00")[0], 2)  # an instant needs an offset
        code, out = self.main("--now", "2026-12-25T00:00:00Z")
        self.assertEqual((code, json.loads(out)), (2, {"changed": False, "dropped": {"stale": 2}, "edition": None, "exported": 0,
                                                        "reasons": ["no-sources"], "sources": {}, "status": "refused"}))
        self.assertEqual(self.main("--now", "2026-12-20T07:00:00Z")[0], 0)
        self.assertEqual(self.main("--now", "2026-12-20T07:00:00Z")[0], 0)
        self.assertEqual(self.main(names=("gepnic", "gepnic"))[0], 2)
