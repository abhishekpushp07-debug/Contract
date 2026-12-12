"""Synthetic lots only. The private archive is never needed by this suite."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .location_review import DIRECTORY, candidates, review, write_review
else:
    from location_review import DIRECTORY, candidates, review, write_review


def archive():
    return json.dumps([{
        "id": "notice1", "reference": "NIT-TEST", "source": "https://example.invalid/",
        "buyer": "Patna District", "title": "Construction in Patna District",
        "lots": [
            {"id": "known", "title": "Construction at Gaya District", "state": "Bihar"},
            {"id": "one", "title": "Repair at Purnea Distt.", "notes": ["Original note"]},
            {"id": "two", "title": "Road project", "state": "", "notes": ["Patna District"]},
        ],
    }]).encode()


class ReviewChecks(unittest.TestCase):
    def test_unassigned_lots_only_and_no_parent_or_note_inheritance(self):
        report = review(archive())
        self.assertEqual(report["counts"], {
            "lotsWithoutState": 2, "withCandidates": 1,
            "withoutCandidates": 1, "withNameCollisions": 0,
        })
        first, second = report["queue"]
        self.assertEqual((first["id"], first["lotId"]), ("notice1", "one"))
        self.assertEqual(first["source"], "https://example.invalid/")
        self.assertEqual(first["notes"], ["Original note"])
        self.assertEqual(first["title"], "Repair at Purnea Distt.")
        self.assertEqual(first["candidates"][0]["snippet"], "Purnea Distt")
        self.assertEqual(first["candidates"][0]["options"][0]["label"], "Purnia")
        self.assertEqual(second["candidates"], [])
        for row in report["queue"]:
            self.assertEqual(row["status"], "unconfirmed")
            self.assertNotIn("state", row)
            self.assertNotIn("district", row)

    def test_only_worksite_clauses(self):
        for title in [
            "Construction at Darbhanga House, Patna District",
            "Renovation at District Engineer office, Patna District",
            "Construction in Patna District for eligible contractors",
            "Construction notice for firms registered in Gaya District",
            "Construction tender submission in Patna District",
            "Repair at Patna District Court", "Works Department in Patna District",
            "Construction at Patna", "Construction at Unknown Patna District",
            "Construction of school || Meeting in Gaya District",
        ]:
            with self.subTest(title=title):
                self.assertEqual(list(candidates(title, DIRECTORY)), [])

    def test_distinct_phrases_and_exact_whole_names(self):
        title = "Construction at (site) Eastern West Khasi Hills District and in District- Patna"
        rows = list(candidates(title, DIRECTORY))
        self.assertEqual([r["snippet"] for r in rows],
                         ["Eastern West Khasi Hills District", "District- Patna"])
        self.assertEqual(rows[0]["options"][0]["label"], "Eastern West Khasi Hills")
        self.assertFalse(any(r["nameCollision"] for r in rows))

    def test_colliding_aliases_remain_separate_options(self):
        day = "2026-01-01"
        regions = []
        for key in ("AA", "BB"):
            regions.append(dict(key=key, kind="state", label=key, start=day))
            regions.append(dict(key=key + "-1", label=key + " One", kind="district",
                                state_code=key, parent=key, aliases=["Shared"], start=day))
        directory = type(DIRECTORY)(dict(snapshot=day, release="test", source="test", regions=regions))
        row, = candidates("Construction of school in Shared District", directory)
        self.assertTrue(row["nameCollision"])
        self.assertEqual([option["state_code"] for option in row["options"]], ["AA", "BB"])

    def test_repeatable_private_output_preserves_archive(self):
        with TemporaryDirectory() as root:
            source, out = Path(root) / "review.json", Path(root) / "private"
            source.write_bytes(archive())
            write_review(source, out)
            output = out / "review.json"
            before = output.read_bytes()
            write_review(source, out)
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(json.loads(before), review(archive()))
            with self.assertRaises(ValueError):
                write_review(source, source.parent)
            self.assertEqual(source.read_bytes(), archive())


if __name__ == "__main__":
    unittest.main()
