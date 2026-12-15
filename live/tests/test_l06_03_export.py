"""L06.03 Export: the L06.02 state as a Bihar source edition (E/bihar/), shaped like gepnic records."""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
import os
from unittest.mock import patch

import _l06_support as f
from live import eproc2 as p
from live import eproc2_export as ee
from live import eproc2_fetch as ef
from live import gepnic_export as ex
from live import gepnic_store as st

NOTE = ("Bihar eProcurement tender ID {}, reference {}. Open Latest Tenders on the portal and search the "
        "reference; the portal has no stable public link to one tender.")
LISTED = "Listed under Bihar: published on the Government of Bihar portal. The exact worksite is not confirmed."
SOURCE = "https://eproc2.bihar.gov.in/EPSV2Web/openarea/tenderListingPage.action"
CHECKED = "2026-12-20T06:00:00+00:00"
EXCLUDED = {"cancelled": 1, "closed": 1, "no-department": 1, "not-open": 1, "published-in-future": 1}
ROAD = {"id": "bihar-900002", "reference": "DRD/DEMO/NIT-07/2026", "title": "Construction of road at Demo Ward 4",
        "buyer": "Demo Roads Department", "division": "Demo Roads Division North", "category": "Road works",
        "source": SOURCE, "checked": CHECKED, "issued": "2026-12-16",
        "lots": [{"id": "notice", "title": "Construction of road at Demo Ward 4", "deadline": "2026-12-22T15:30",
                  "timeZone": "IST", "evidence": [], "changes": [], "notes": [NOTE.format(900002, "DRD/DEMO/NIT-07/2026"), LISTED],
                  "aliases": ["900002", "DRD/DEMO/NIT-07/2026"], "state": "Bihar"}]}


def summary(**change):
    return {"changed": True, "edition": None, "excluded": EXCLUDED, "exported": 3, "status": "written"} | change


class Export(f.Offline):
    def setUp(self):
        super().setUp()
        f.run(self.state)

    def export(self, now=f.NOW, editions=None, state=None):
        return ee.export(state or self.state, editions or self.editions, now)

    def edition(self, name="bihar"):
        return json.loads((self.editions / name / json.loads((self.editions / name / "current.json").read_text())["file"]).read_text())

    def reseal(self, **change):
        path = self.state / "bihar.json"
        path.write_bytes(st._seal("bihar", ef.load_state(path) | change))


class Fixed(Export):
    def test_the_state_becomes_the_exact_edition_and_manifest(self):
        code, out = self.export()
        digest = out["edition"]
        self.assertEqual((code, out), (0, summary(edition=digest)))
        folder = self.editions / "bihar"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["bihar-" + digest[:16] + ".json", "current.json"])
        self.assertEqual((folder / f"bihar-{digest[:16]}.json").read_bytes(), f.EDITION.read_bytes())
        self.assertEqual((folder / "current.json").read_bytes(), f.MANIFEST.read_bytes())
        self.assertEqual(json.loads(f.MANIFEST.read_bytes()),
                         {"count": 3, "edition": digest, "file": f"bihar-{digest[:16]}.json",
                          "generated_at": f.STAMP, "stale_after": "2026-12-20T12:00:00Z"})

    def test_the_records_are_exact_sorted_by_deadline_and_valid(self):
        self.export()
        records = self.edition()
        self.assertEqual([(r["id"], r["lots"][0]["deadline"]) for r in records],
                         [("bihar-900002", "2026-12-22T15:30"), ("bihar-900001", "2026-12-24T17:00"),
                          ("bihar-900008", "2026-12-30T11:00")])
        self.assertEqual(records[0], ROAD)
        water = records[1]
        self.assertEqual((water["buyer"], water["category"], water["issued"], water["title"]),
                         ("Demo Water Department", "Water systems", "2026-12-15", "Supply of water pipeline fittings for Demo town"))
        self.assertNotIn("division", water)
        self.assertEqual(water["lots"][0]["aliases"], ["900001", "DWD/DEMO/001/2026-27"])
        root = records[2]
        self.assertEqual((root["buyer"], root["category"], root["reference"]), ("Government of Bihar", "Staffing", "DEMO/ROOT/08"))
        self.assertTrue(all(ex.valid(r) for r in records))
        self.assertTrue(all(set(r) <= ex._TENDER_KEYS and not {"state", "district", "city"} & set(r) for r in records))

    def test_the_lot_and_manifest_times_follow_the_fetch_instant(self):
        self.export(f.NOW + timedelta(hours=1))
        manifest = json.loads((self.editions / "bihar" / "current.json").read_text())
        self.assertEqual((manifest["generated_at"], manifest["stale_after"]), ("2026-12-20T06:00:00Z", "2026-12-20T12:00:00Z"))  # the fetch instant, not the export time
        self.assertEqual({r["checked"] for r in self.edition()}, {CHECKED})


class Map(f.Offline):
    DEPTS = {1: ("Gov", 0), 2: ("Dept", 1), 3: ("Sub", 2), 4: ("Unit", 3), 5: ("Office", 4)}
    AT = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)

    def row(self, **change):
        base = dict(id=7, ref="R/7", title="Supply of chairs", dept=2, published=1797309000000, end=1798111800000,
                    status=3, cancelled=False)
        return p.Row(**(base | change))

    def test_the_buyer_and_division_follow_the_chain(self):
        cases = ((1, "Gov", None), (2, "Dept", None), (3, "Dept", "Sub"), (4, "Dept", "Unit"), (5, "Dept", "Office"))
        for dept, buyer, division in cases:
            with self.subTest(dept=dept):
                record = ee.to_tender(self.row(dept=dept), self.DEPTS, self.AT)
                self.assertEqual((record["buyer"], record.get("division")), (buyer, division))

    def test_a_reference_equal_to_the_id_is_one_alias_and_ist_dates_cross_midnight(self):
        record = ee.to_tender(self.row(ref="7", published=1797265800000, end=1798144200000), self.DEPTS, self.AT)
        # 2026-12-14T16:30Z is 22:00 IST; 2026-12-24T20:30Z is 02:00 IST on the 25th
        self.assertEqual((record["lots"][0]["aliases"], record["issued"], record["lots"][0]["deadline"]),
                         (["7"], "2026-12-14", "2026-12-25T02:00"))
        self.assertEqual((record["lots"][0]["notes"], record["lots"][0]["state"]), ([NOTE.format(7, "7"), LISTED], "Bihar"))
        self.assertEqual((record["id"], record["source"], record["category"]), ("bihar-7", SOURCE, "Furniture"))

    def test_the_exclusion_order_and_the_time_edges(self):
        at = self.AT
        ms = lambda moment: int((moment - ee.EPOCH).total_seconds() * 1000)  # noqa: E731
        cases = (
            ("cancelled", dict(cancelled=True, status=4)), ("not-open", dict(status=4)), ("not-open", dict(status=2)),
            ("no-department", dict(dept=99)), ("published-in-future", dict(published=ms(at) + 1)),
            ("published-in-future", dict(published=ms(at) + 1, end=ms(at) - 5)),
            ("closes-before-published", dict(published=ms(at) - 10, end=ms(at) - 11)),
            ("closed", dict(end=ms(at))), ("closed", dict(published=ms(at) - 10, end=ms(at) - 10)),
            (None, dict(published=ms(at), end=ms(at) + 1)))
        for want, change in cases:
            with self.subTest(change=change):
                self.assertEqual(ee.exclusion(self.row(**change), self.DEPTS, at), want)

    def test_a_chain_that_never_reaches_a_root_has_no_department(self):
        cyc = {2: ("A", 3), 3: ("B", 2)}
        self.assertEqual(ee.exclusion(self.row(), cyc, self.AT), "no-department")


class Select(Export):
    def test_a_buyer_the_site_would_refuse_is_excluded_alone(self):
        data = ef.load_state(self.state / "bihar.json")
        data["departments"]["2"] = ["D" * 257, 1]
        self.reseal(departments=data["departments"])
        code, out = self.export()
        self.assertEqual((code, out["exported"], out["excluded"]), (0, 2, EXCLUDED | {"buyer-invalid": 1}))
        self.assertEqual([r["id"] for r in self.edition()], ["bihar-900002", "bihar-900008"])

    def test_rows_the_fetch_refused_are_counted_as_parse_reasons(self):
        self.reseal(refused={"bad-title": 2})
        self.assertEqual(self.export()[1]["excluded"], EXCLUDED | {"parse-bad-title": 2})

    def test_a_state_with_no_open_row_is_an_empty_edition(self):
        self.reseal(rows=[])
        code, out = self.export()
        self.assertEqual((code, out["exported"], out["status"]), (0, 0, "written"))
        self.assertEqual(self.edition(), [])
        self.assertEqual(json.loads((self.editions / "bihar" / "current.json").read_text())["count"], 0)


class Refusal(Export):
    """A domain mutation: the state is too old to serve. Refused, and every byte stays."""
    def test_a_state_six_hours_old_is_refused_and_nothing_changes(self):
        self.export()
        before = f.files(self.dir)
        code, out = self.export(f.NOW + timedelta(hours=6))
        self.assertEqual((code, out["reasons"], out["status"], out["edition"]), (2, ["state-stale"], "refused", None))
        self.assertEqual(f.files(self.dir), before)

    def test_a_refusal_on_a_fresh_directory_creates_nothing(self):
        before = f.files(self.dir)
        for now, want in ((f.NOW + timedelta(hours=6), "state-stale"), (f.NOW - timedelta(seconds=1), "state-in-future"),
                          (f.NOW + timedelta(days=3), "state-stale")):
            self.assertEqual(self.export(now)[1]["reasons"], [want])
        self.assertEqual(f.files(self.dir), before)
        self.assertEqual(list(self.editions.iterdir()), [])

    def test_the_freshness_edge_is_exact(self):
        code, out = self.export(f.NOW + timedelta(hours=6) - timedelta(seconds=1))
        self.assertEqual((code, out["exported"]), (0, 3))
        self.assertEqual(json.loads((self.editions / "bihar" / "current.json").read_text())["stale_after"], "2026-12-20T12:00:00Z")

    def test_missing_corrupt_or_absent_inputs_are_refused(self):
        before = f.files(self.dir)
        self.assertEqual(self.export(editions=self.dir / "nowhere")[1]["reasons"], ["editions-dir-missing"])
        self.assertEqual(self.export(state=self.dir / "nowhere")[1]["reasons"], ["state-dir-missing"])
        empty = self.dir / "empty"
        empty.mkdir()
        self.assertEqual(self.export(state=empty)[1]["reasons"], ["state-missing"])
        empty.rmdir()
        path = self.state / "bihar.json"
        path.write_bytes(path.read_bytes().replace(b"Demo", b"Demx", 1))
        before = f.files(self.dir)
        self.assertEqual(self.export()[1]["reasons"], ["state-corrupt"])
        self.assertEqual(f.files(self.dir), before)
        self.assertEqual(list(self.editions.iterdir()), [])


class Replay(Export):
    def test_the_same_state_and_time_writes_nothing(self):
        self.export()
        before = f.files(self.dir)
        code, out = self.export()
        self.assertEqual((code, out["status"], out["changed"], out["exported"]), (0, "unchanged", False, 3))
        self.assertEqual(f.files(self.dir), before)

    def test_the_same_state_hours_later_keeps_the_manifest_as_it_is(self):
        self.export()
        before = f.files(self.dir)
        for hours in (1, 3, 5):
            code, out = self.export(f.NOW + timedelta(hours=hours))
            self.assertEqual((code, out["changed"]), (0, False))
        self.assertEqual(f.files(self.dir), before)

    def test_a_later_fetch_of_the_same_rows_is_a_new_edition_with_a_later_checked_time(self):
        self.export()
        folder = self.editions / "bihar"
        first = json.loads((folder / "current.json").read_text())["file"]
        later = f.NOW + timedelta(minutes=30)
        f.run(self.state, clock=f.Clock(later))
        code, out = self.export(later)
        manifest = json.loads((folder / "current.json").read_text())
        self.assertEqual((code, out["changed"]), (0, True))
        self.assertNotEqual(manifest["file"], first)
        self.assertEqual((manifest["generated_at"], manifest["stale_after"]), ("2026-12-20T06:30:00Z", "2026-12-20T12:30:00Z"))
        self.assertEqual({r["checked"] for r in self.edition()}, {"2026-12-20T06:30:00+00:00"})
        self.assertTrue((folder / first).exists())  # the previous edition stays until pruned

    def test_a_damaged_edition_or_manifest_is_put_right_again(self):
        self.export()
        folder = self.editions / "bihar"
        name = json.loads((folder / "current.json").read_text())["file"]
        good = (folder / name).read_bytes()
        (folder / name).write_bytes(good[:-5])
        self.assertEqual((self.export()[1]["changed"], (folder / name).read_bytes()), (True, good))
        inode = (folder / name).stat().st_ino
        for broken in (b"{}", b"nonsense", (folder / "current.json").read_bytes().replace(b"2026-12-20T12", b"2026-12-20T13")):
            (folder / "current.json").write_bytes(broken)
            self.assertEqual(self.export()[1]["changed"], True)
            self.assertEqual((folder / "current.json").read_bytes(), f.MANIFEST.read_bytes())
        self.assertEqual((folder / name).stat().st_ino, inode)  # only the manifest was rewritten

    def test_changed_rows_make_a_new_edition_and_only_three_files_stay(self):
        folder = self.editions / "bihar"
        data = ef.load_state(self.state / "bihar.json")
        seen = []
        for ids in (None, (900002, 900001), (900001,), ()):  # 3, 2, 1 and 0 open rows
            if ids is not None:
                self.reseal(rows=[r for r in data["rows"] if r["id"] in ids])
            code, out = self.export()
            seen.append(out["edition"])
            self.assertEqual((code, out["changed"]), (0, True))
            current = json.loads((folder / "current.json").read_text())["file"]
            self.assertEqual(current, f"bihar-{out['edition'][:16]}.json")
        self.assertEqual(len(set(seen)), 4)
        self.assertEqual(sorted(p.name for p in folder.glob("bihar-*.json")),
                         sorted(f"bihar-{d[:16]}.json" for d in seen[1:]))

    def test_old_temp_files_are_swept_after_a_write(self):
        folder = self.editions / "bihar"
        folder.mkdir()
        old, new = folder / ".gepnic-old.tmp", folder / ".gepnic-new.tmp"
        old.write_bytes(b"x"), new.write_bytes(b"x")
        os.utime(old, (1, 1))
        self.export()
        self.assertEqual((old.exists(), new.exists()), (False, True))

    def test_a_write_error_is_an_io_error_and_keeps_the_last_edition(self):
        self.export()
        before = f.files(self.editions)
        self.reseal(rows=[])
        with patch("live.gepnic_export.write_atomic", side_effect=OSError("disk")):
            code, out = self.export()
        self.assertEqual((code, out["status"]), (3, "io-error"))
        self.assertEqual(f.files(self.editions), before)


class Entry(Export):
    def main(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = ee.main(["--state-dir", str(self.state), "--editions-dir", str(self.editions), *extra])
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue()

    def test_one_line_of_counts_and_no_tender_text(self):
        code, out = self.main("--now", "2026-12-20T11:30:00+05:30")
        digest = sha_of(f.EDITION)
        self.assertEqual((code, out), (0, '{"changed":true,"edition":"%s","excluded":{"cancelled":1,"closed":1,"no-department":1,'
                                          '"not-open":1,"published-in-future":1},"exported":3,"status":"written"}\n' % digest))
        for text in ("Demo", "DWD/", "pipeline", "900001"):
            self.assertNotIn(text, out)

    def test_exit_codes(self):
        self.assertEqual(self.main("--now", "2026-12-20T06:00:00")[0], 2)  # an instant needs an offset
        code, out = self.main("--now", "2026-12-21T06:00:00Z")
        self.assertEqual((code, json.loads(out)["reasons"]), (2, ["state-stale"]))
        self.assertEqual(self.main("--now", "2026-12-20T06:00:00Z")[0], 0)
        self.assertEqual(self.main("--now", "2026-12-20T06:00:00Z")[0], 0)


def sha_of(path):
    from hashlib import sha256
    return sha256(path.read_bytes()).hexdigest()
