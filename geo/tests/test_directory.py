"""Independent checks for release integrity, source retention and selective replay."""

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from geo import Directory, DirectoryError, as_of, diff, replay, worksite_filter


BEFORE = "2024-02-29"
AFTER = "2024-03-01"
BUNDLED = Path(__file__).resolve().parents[1] / "data" / "directory.json"


def region(key, kind, parent=None, **fields):
    row = dict(key=key, kind=kind, label=key, parent=parent, start="2020-01-01",
               evidence="register/" + key, verified=True)
    if kind == "district":
        row["state_code"] = parent
    row.update(fields)
    return row


def release(*regions, snapshot=BEFORE, name="old", changes=None):
    return dict(release=name, snapshot=snapshot, regions=list(regions), source="register/" + name,
                changes=changes or [])


def claim(raw, date=BEFORE, **options):
    return dict({"id": raw, "source": "notice/1", "date": date, "raw": raw}, **options)


class ReleaseTests(unittest.TestCase):
    def test_public_directory_at_edition_date(self):
        directory = Directory(json.loads(BUNDLED.read_text(encoding="utf-8")))
        stamp = directory.snapshot
        self.assertEqual(directory.coverage(stamp, "state")["named"], 28)
        self.assertEqual(directory.coverage(stamp, "ut")["named"], 8)
        district_keys = directory.coverage(stamp)["named_keys"]
        self.assertEqual(sum(key.startswith("IN-BR-") for key in district_keys), 38)
        for spelling in ("दरभंगा", "Darbhanga", "Darbhangā"):
            found = directory.resolve(claim(spelling, stamp, parent="IN-BR", kind="district"))
            self.assertEqual(found["key"], "IN-BR-DARBHANGA")
            self.assertEqual(found["raw"], spelling)
            self.assertNotEqual(found["evidence"], found["source"])
        self.assertEqual(directory.search("Purnea", stamp)[0]["key"], "IN-BR-PURNIA")
        self.assertEqual(directory.search("Darbhanga", BEFORE), [])

    def test_snapshot_and_effective_date_are_independent(self):
        old = release(region("A", "ut"))
        new = release(region("B", "ut"), name="new", snapshot=AFTER)
        self.assertEqual(as_of([new, old], BEFORE).release, "old")
        self.assertEqual(as_of([old, new], AFTER).search("B", BEFORE)[0]["kind"], "ut")
        with self.assertRaisesRegex(DirectoryError, "no_snapshot"):
            as_of([new], BEFORE)
        with self.assertRaisesRegex(DirectoryError, "duplicate_snapshot"):
            as_of([old, new, dict(new, release="future")], BEFORE)
        with self.assertRaisesRegex(DirectoryError, "duplicate_snapshot"):
            as_of([old, dict(new, release="old")], AFTER)

    def test_import_rejects_overlap_gap_wrong_type_and_cycle(self):
        first = region("A", "state", end=BEFORE)
        second = region("A", "state", start=AFTER)
        district = region("D", "district", "A")
        valid = Directory(release(first, second, district))
        self.assertEqual(valid.search("D", AFTER)[0]["state_code"], "A")
        cases = [
            ("overlap", first, dict(second, start=BEFORE)),
            ("invalid_interval", dict(first, start=AFTER)),
            ("invalid_parent", dict(first, end="2024-02-28"), second, district),
            ("invalid_parent", first, district),
            ("invalid_parent", second, district),
            ("invalid_parent", region("A", "state"), dict(district, state_code="X")),
            ("invalid_parent", region("A", "state"), region("T", "town", "A")),
            ("cycle", region("A", "state", "D"), district),
            ("cycle", region("D", "district", "D")),
            ("changed_kind", first, dict(second, kind="ut")),
            ("overlap", region("A", "national"), region("B", "national")),
        ]
        for code, *rows in cases:
            with self.subTest(code=code, rows=rows), self.assertRaisesRegex(DirectoryError, code):
                Directory(release(*rows))

    def test_dated_state_move_checks_all_descendant_versions(self):
        roots = [region("A", "state"), region("B", "state")]
        parents = [region("D", "district", "A", end=BEFORE),
                   region("D", "district", "B", start=AFTER)]
        child = region("T", "town", "D")
        d = Directory(release(*roots, *parents, child))
        self.assertEqual(d.search("T", BEFORE)[0]["ancestors"], ["D", "A"])
        self.assertEqual(d.search("T", AFTER)[0]["ancestors"], ["D", "B"])
        with self.assertRaisesRegex(DirectoryError, "invalid_parent"):
            Directory(release(*roots, *parents, dict(child, state_code="A")))

    def test_events_and_boundary_dates(self):
        rows = [region("S", "state"), region("D", "district", "S", end=BEFORE),
                region("E", "district", "S", start=AFTER)]
        link = dict(before="D", after="E", date=AFTER)
        d = Directory(release(*rows, changes=[link]))
        self.assertEqual(d.predecessors("E")[0]["end"], BEFORE)
        self.assertEqual(d.successors("D")[0]["date"], AFTER)
        self.assertEqual(d.search("D", AFTER), [])
        self.assertEqual(d.search("E", BEFORE), [])
        for invalid in ([dict(link, date=BEFORE)], [dict(link, after="Z")], [link, link]):
            with self.assertRaises(DirectoryError):
                Directory(release(*rows, changes=invalid))

    def test_verification_requires_evidence_and_counts_only_active_keys(self):
        state = region("S", "state")
        rows = [state, region("D", "district", "S", end=BEFORE),
                region("E", "district", "S", verified=False),
                region("F", "district", "S", start=AFTER, verified=False)]
        directory = Directory(release(*rows))
        self.assertEqual(directory.coverage(BEFORE)["verified_keys"], ["D"])
        self.assertEqual(directory.coverage(AFTER)["named_keys"], ["E", "F"])
        self.assertEqual(directory.coverage(AFTER)["verified"], 0)
        self.assertEqual(directory.notice([claim("E")])["status"], "review")
        for fields in ({"evidence": None}, {"evidence": " "}, {"verified": "yes"}):
            with self.assertRaises(DirectoryError):
                Directory(release(dict(state, **fields)))


class ResolutionTests(unittest.TestCase):
    def test_label_and_alias_have_different_validity(self):
        old = region("S", "state", label="North", aliases=["Legacy"], end=BEFORE)
        new = region("S", "state", label="Hill", hi="पहाड़ी", start=AFTER)
        directory = Directory(release(old, new))
        self.assertEqual(directory.search("Legacy", BEFORE)[0]["label"], "North")
        self.assertEqual(directory.search("Legacy", AFTER), [])
        self.assertEqual(directory.search("पहाड़ी", AFTER)[0]["key"], "S")
        self.assertEqual(directory.search("पहाड़ी", BEFORE), [])
        self.assertEqual(directory.search("North", AFTER)[0]["label"], "Hill")
        row = directory.search("Hill", BEFORE)[0]
        self.assertEqual(row["label"], "North")
        self.assertEqual(row["name_source"]["start"], AFTER)

    def test_source_retention_and_ambiguous_names(self):
        first = region("A", "state", label="  North  Bank", aliases=["Shore"])
        second = region("B", "ut", label="Shore")
        directory = Directory(release(first, second))
        first["aliases"].clear()
        assertion = claim(" SHORE  ")
        row = directory.resolve(assertion)
        self.assertEqual(row["status"], "ambiguous")
        self.assertEqual([c["key"] for c in row["candidates"]], ["A", "B"])
        self.assertIsNone(row["key"])
        row["candidates"][0]["aliases"].clear()
        assertion["raw"] = "Changed"
        self.assertEqual(row["assertion"]["raw"], " SHORE  ")
        self.assertEqual(directory.search("Shore", BEFORE, "state")[0]["aliases"], ["Shore"])
        self.assertEqual(directory.search("north bank", BEFORE)[0]["label"], "  North  Bank")
        self.assertEqual(directory.resolve(claim("Shore", key="bad"))["status"], "unmapped")

    def test_explicit_national_scope_and_required_source(self):
        directory = Directory(release(region("N", "national"), region("A", "state")))
        self.assertEqual(directory.resolve(claim("", id="a"))["status"], "unmapped")
        national = directory.resolve(claim("", id="a", nationwide=True))
        self.assertEqual(national["kind"], "national")
        self.assertIsNone(national["state_code"])
        for override in (dict(date=None), dict(date="2023-02-29"), dict(date="20240229"),
                         dict(source=" "), dict(raw=None), dict(role="unknown"),
                         dict(nationwide=True, parent="A"), dict(fallback="A")):
            with self.assertRaises(DirectoryError):
                directory.resolve(dict(claim("N"), **override))

    def test_disputed_assertions_are_not_silently_joined(self):
        directory = Directory(release(region("S", "state"), region("A", "district", "S"),
                                      region("B", "district", "S"), region("T", "town", "B")))
        notice = directory.notice([claim("A", role="district"), claim("T")])
        self.assertEqual(notice["status"], "disputed")
        self.assertEqual(notice["review"], ["A", "T"])
        self.assertEqual(worksite_filter([notice], "B"), [])
        ok = directory.notice([claim("A", role="issuer"), claim("S", role="responsibility"),
                               claim("B", role="district"), claim("T")])
        self.assertEqual(ok["status"], "ok")
        self.assertEqual(worksite_filter([ok], "A"), [])
        self.assertEqual(worksite_filter([ok], "B"), [ok])

    def test_unverified_worksite_or_ancestor_stays_in_review(self):
        for state_ok, district_ok in [(False, True), (True, False)]:
            directory = Directory(release(region("S", "state", verified=state_ok),
                                          region("D", "district", "S", verified=district_ok)))
            notice = directory.notice([claim("D")])
            self.assertEqual(notice["status"], "review")
            self.assertEqual(notice["review"], ["D"])
            self.assertEqual(notice["assertions"][0]["verified"], district_ok)
            self.assertFalse(notice["assertions"][0]["chain_verified"])
            self.assertEqual(directory.coverage(BEFORE)["verified"], 0)
            self.assertEqual(worksite_filter([notice], "S"), [])
            self.assertEqual(worksite_filter([notice], "D"), [])

    def test_invalid_notice_and_inconsistent_district_role(self):
        directory = Directory(release(region("S", "state")))
        for group in ([], {}, None, [None], [claim("S"), claim("S")],
                      [claim("S", kind="state", role="district")]):
            with self.assertRaises(DirectoryError):
                directory.notice(group)
        self.assertEqual(directory.resolve(claim("S", role="district"))["status"], "unmapped")


class ReplayTests(unittest.TestCase):
    def test_alias_collision_removal_new_hit_and_rollback(self):
        a = region("A", "state", aliases=["Removed"])
        b = region("B", "ut", label="River")
        old = Directory(release(a, b))
        new = Directory(release(dict(a, aliases=["River", "Added"]), b,
                                name="new", snapshot=AFTER))
        rows = [claim(value) for value in ["River", "Removed", "Added", "Other"]]
        rows.append(claim("River", kind="ut", id="filtered"))
        original = [old.resolve(row) for row in rows]
        with patch.object(new, "resolve", wraps=new.resolve) as run:
            updated = replay(old, new, original)
            self.assertEqual(run.call_count, 3)
        self.assertEqual(updated["reprocessed"], ["River", "Removed", "Added"])
        self.assertEqual(updated["skipped"], ["Other", "filtered"])
        self.assertEqual(updated["results"], [new.resolve(row) for row in rows])
        self.assertEqual(replay(new, old, updated["results"])["results"], original)
        updated["results"][-1]["candidates"].clear()
        self.assertTrue(original[-1]["candidates"])
        with self.assertRaisesRegex(DirectoryError, "wrong_baseline"):
            replay(new, old, original)
        with self.assertRaisesRegex(DirectoryError, "duplicate_assertion"):
            replay(old, new, original * 2)

    def test_parent_move_uses_dated_dependencies_and_ancestor_filters(self):
        rows = [region("A", "state"), region("B", "state"), region("D", "district", "A"),
                region("T", "town", "D")]
        old = Directory(release(*rows))
        edited = deepcopy(rows)
        edited[2]["end"] = BEFORE
        edited.append(region("D", "district", "B", start=AFTER))
        new = Directory(release(*edited, name="new", snapshot=AFTER))
        self.assertEqual(diff(old, new)["changed"], ["D"])
        claims = [claim("T", parent="A", id="past"), claim("T", AFTER, parent="A", id="out"),
                  claim("T", AFTER, parent="B", id="in"), claim("T", AFTER, id="site")]
        result = replay(old, new, [old.resolve(a) for a in claims])
        self.assertEqual(result["reprocessed"], ["out", "in", "site"])
        self.assertEqual(result["skipped"], ["past"])
        self.assertEqual(result["results"], [new.resolve(a) for a in claims])

    def test_rename_and_added_and_removed_keys(self):
        old = Directory(release(region("A", "state", label="River"), region("B", "ut")))
        new = Directory(release(region("A", "state", label="Hill"), region("C", "ut"),
                                name="new", snapshot=AFTER))
        delta = diff(old, new)
        self.assertEqual(delta["added"], ["C"])
        self.assertEqual(delta["deleted"], ["B"])
        self.assertEqual(delta["renamed"], [dict(key="A", before="River", after="Hill")])
        rows = [claim(raw) for raw in ("A", "B", "C", "River", "Hill")]
        result = replay(old, new, [old.resolve(a) for a in rows])
        self.assertEqual(result["results"], [new.resolve(a) for a in rows])


if __name__ == "__main__":
    unittest.main()
