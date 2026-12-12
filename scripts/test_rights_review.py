"""The portal directory supplies leads only. No test contacts an issuer."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

if __package__:
    from . import rights_review as queue
else:
    import rights_review as queue


def entry(key="one", path="/Notices"):
    return dict(id=key, name="Board", area="Example", kind="Test", tags=["Tender"],
                url="https://board.test" + path, evidence="https://other.test/source?page=2")


def encode(*entries):
    return json.dumps(dict(asOf="2026-01-01", entries=entries)).encode()


class RightsReviewTests(unittest.TestCase):
    def test_dated_directory_preserves_every_endpoint_and_reference(self):
        data = (queue.ROOT / "public/portals.json").read_bytes()
        result = queue.review(data)
        self.assertEqual(result["as_of"], json.loads(data)["asOf"])
        self.assertEqual(result["directory_sha256"], sha256(data).hexdigest())
        self.assertEqual(result["counts"], dict(portals=127, hosts=125, shared_hosts=2,
                         unsupported_query=1, unsupported_path=0, pending=127,
                         grants=0, scheduled=0, mirrored=0))
        self.assertEqual(set(result["missing_evidence"]), {"terms", "owner", "content_classes",
                                                           "robots", "grants"})
        groups = {group["host"]: group["entries"] for group in result["groups"]}
        self.assertEqual({h for h in groups if len(groups[h]) > 1},
                         {"eprocure.gov.in", "darbhanga.nic.in"})
        for row in json.loads(data)["entries"]:
            url = row["url"]
            parts = urlsplit(url)
            self.assertIn(dict(id=row["id"], url=url, reference=row["evidence"],
                               origin="https://" + parts.hostname,
                               path=None if "?" in url else parts.path,
                               scope="unsupported_query" if "?" in url else "path",
                               status="pending", schedule=False, mirror=False),
                          groups[parts.hostname])

    def test_query_variants_and_unsupported_paths_never_become_path_candidates(self):
        paths = ["/Notices", "/Notices?", "/Notices?b=2&a=a%2Fb", "/Notices?a=1&a=2",
                 "/Notices%2Ffiles", "/Notices/../files"]
        source = [entry(str(i), p) for i, p in enumerate(paths)]
        result = queue.review(encode(*source))
        items = result["groups"][0]["entries"]
        self.assertEqual([item["url"] for item in items], [row["url"] for row in source])
        self.assertEqual([item["scope"] for item in items],
                         ["path"] + ["unsupported_query"] * 3 + ["unsupported_path"] * 2)
        self.assertEqual([item["path"] for item in items], ["/Notices"] + [None] * 5)
        self.assertTrue(all(item["status"] == "pending" and not item["schedule"]
                            and not item["mirror"] for item in items))

    def test_invalid_or_ambiguous_directory_is_rejected(self):
        row = entry()
        for data in [encode(), encode(row, entry(path="/other")), encode(row, entry("two")),
                     encode(entry(path=""), entry("two", "/")), encode(dict(row, grants=[])),
                     encode(dict(row, tags=["Board", "Board"])), encode(dict(row, id="")),
                     encode(row).replace(b"01-01", b"02-31"),
                     encode(row).replace(b'"id":', b'"id": "duplicate", "id":')]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                queue.review(data)
        for url in ("http://board.test", "https://x@board.test/a?q=1", "https://board.test:443/",
                    "https://board.test\\x", "https://board.test/\n", "https://board.test/#", None):
            for field in ("url", "evidence"):
                with self.subTest(field=field, url=url), self.assertRaises(ValueError):
                    queue.review(encode(dict(row, **{field: url})))

    def test_private_repeatable_output_no_replacement_or_partial_invalid_run(self):
        with TemporaryDirectory() as tmp, patch.object(queue, "ROOT", Path(tmp)):
            root = Path(tmp)
            directory = root / "portals.json"
            data = encode(entry())
            directory.write_bytes(data)
            first, second = root / "private/run", root / "evidence/run"
            for out in (first, second):
                self.assertEqual(queue.write_review(directory, out), queue.review(data)["counts"])
            payload = (first / "queue.json").read_bytes()
            self.assertEqual(payload, (second / "queue.json").read_bytes())
            self.assertEqual(json.loads(payload), queue.review(data))
            with self.assertRaises(FileExistsError):
                queue.write_review(directory, first)
            (root / "public").mkdir()
            (root / "private/alias").symlink_to(root / "public", target_is_directory=True)
            for out in (directory, root / "public/run", root / "private/alias/run"):
                with self.assertRaises(ValueError):
                    queue.write_review(directory, out)
            self.assertEqual(directory.read_bytes(), data)
            self.assertEqual((first / "queue.json").read_bytes(), payload)
            with self.assertRaises(ValueError):
                queue.write_review(first / "queue.json", root / "private/bad")
            self.assertFalse((root / "private/bad").exists())
            self.assertFalse((root / "public/run").exists())


if __name__ == "__main__":
    unittest.main()
