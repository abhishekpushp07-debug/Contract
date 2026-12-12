"""Archive buyer bridge tests use synthetic evidence and the public sample only."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .buyer_review import ROOT, evaluate, review, write_review
else:
    from buyer_review import ROOT, evaluate, review, write_review


def encode(data):
    return json.dumps(data, ensure_ascii=False).encode()


def notice(key, host="portal.invalid", label=" विभाग  X "):
    return dict(id=key, source=f"https://{host}/list", reference="NIT-25", buyer=label,
                checked="2025-04-10T13:00:00+05:30")


def edition():
    # Two distinct bodies share a printed label, reference and supplier portal.
    buyers = [dict(id=b, name="Board", evidence=f"registry/{b}") for b in ("A", "B")]
    offices = [dict(id="O" + b, name="Division", buyer_id=b, evidence=f"order/{b}") for b in ("A", "B")]
    links = {}
    for key, body in (("n1", "A"), ("n2", "B")):
        row = notice(key)
        links[key] = dict(source=row["source"], printed_name=row["buyer"], reference=row["reference"],
                          office_id="O" + body, evidence=f"notice/{key}/page/1")
    return dict(legal_buyers=buyers, offices=offices, links=links)


class BuyerReviewTests(unittest.TestCase):
    def test_public_sample_preserves_every_notice_and_attachment(self):
        archive = (ROOT / "data/sample.json").read_bytes()
        records = json.loads(archive)
        queue, panel = review(archive)
        self.assertEqual(queue["archive_sha256"], sha256(archive).hexdigest())
        self.assertEqual(queue["counts"]["unresolved"], len(records))
        items = [n for group in queue["groups"] for n in group["notices"]]
        self.assertCountEqual([n["id"] for n in items], [r["id"] for r in records])
        by_id = {item["id"]: item for item in items}
        for row, result in zip(records, evaluate(panel)["results"], strict=True):
            self.assertEqual(result["reason"], "missing_office")
            self.assertEqual(result["observation"], dict(id=row["id"], printed_name=row["buyer"],
                                                          source=row["source"]))
            item = by_id[row["id"]]
            self.assertEqual(item["checked"], row["checked"])
            self.assertEqual(item["lots"], [dict(id=lot["id"], evidence=lot["evidence"])
                                            for lot in row["lots"]])

    def test_partial_links_do_not_propagate_within_or_across_groups(self):
        archive = encode([notice("n1"), notice("n3", "other.invalid"), notice("n2"),
                          notice("n4"), notice("n5", label="विभाग X")])
        registry = encode(edition())
        queue, panel = review(archive, registry)
        self.assertEqual(queue["edition_sha256"], sha256(registry).hexdigest())
        self.assertEqual(queue["counts"], dict(notices=5, groups=3, resolved=2, unresolved=3, dated=0))
        self.assertEqual([(g["printed_name"], g["source_host"]) for g in queue["groups"]],
                         [(" विभाग  X ", "portal.invalid"), (" विभाग  X ", "other.invalid"),
                          ("विभाग X", "portal.invalid")])
        a, b, c = queue["groups"][0]["notices"]
        self.assertEqual((a["buyer_id"], b["buyer_id"], c["buyer_id"]), ("A", "B", None))
        self.assertEqual(a["link"], edition()["links"]["n1"])
        self.assertEqual([r["buyer_id"] for r in evaluate(panel)["results"]], ["A", None, "B", None, None])

    def test_mismatched_stale_or_uncited_assertions_fail(self):
        archive = encode([notice("n1"), notice("n2")])
        for field, value in [("source", "https://portal.invalid/different"),
                             ("printed_name", "विभाग X"), ("reference", "NIT-26"),
                             ("issued", "2025-04-10"), ("evidence", " "), ("office_id", None)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                registry = edition()
                registry["links"]["n1"][field] = value
                review(archive, encode(registry))
        with self.assertRaises(ValueError):
            review(encode([notice("n1")]), encode(edition()))
        with self.assertRaises(ValueError):
            review(encode([notice("n1"), notice("n1")]))
        with self.assertRaises(ValueError):
            review(archive, encode(edition()).replace(b'"n1":', b'"n1":null, "n1":'))

    def test_registry_uses_issue_day_only_and_keeps_conflicting_links(self):
        archive = encode([dict(notice("n1"), issued="2023-01-01"), notice("n2")])
        registry = edition()
        for office in registry["offices"]:
            office["deactivated_on"] = "2024-01-01"
        with self.assertRaises(ValueError):
            review(archive, encode(registry))
        registry["links"]["n1"]["issued"] = "2023-01-01"
        queue, panel = review(archive, encode(registry))
        first, second = queue["groups"][0]["notices"]
        self.assertEqual(first["buyer_id"], "A")
        self.assertEqual(second["reason"], "missing_notice_date")
        self.assertEqual(panel["observations"][0]["notice_date"], "2023-01-01")
        self.assertNotIn("notice_date", panel["observations"][1])
        registry["links"]["n1"]["buyer_id"] = "B"
        queue, _ = review(archive, encode(registry))
        first = queue["groups"][0]["notices"][0]
        self.assertEqual(first["reason"], "conflicting_parent")
        self.assertIsNone(first["buyer_id"])

    def test_no_overwrite_and_no_output_on_rejected_edition(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive, registry, out = root / "queue.json", root / "panel.json", root / "run"
            data, source = encode([notice("n1"), notice("n2")]), encode(edition())
            archive.write_bytes(data)
            registry.write_bytes(source)
            write_review(archive, out, registry)
            for destination in (root, out, archive, registry):
                with self.assertRaises(FileExistsError):
                    write_review(archive, destination, registry)
            self.assertEqual((archive.read_bytes(), registry.read_bytes()), (data, source))
            for path, expected in zip(("queue.json", "panel.json"), review(data, source), strict=True):
                self.assertEqual(json.loads((out / path).read_bytes()), expected)
            archive.write_bytes(encode([notice("n1")]))
            with self.assertRaises(ValueError):
                write_review(archive, root / "bad", registry)
            self.assertFalse((root / "bad").exists())


if __name__ == "__main__":
    unittest.main()
