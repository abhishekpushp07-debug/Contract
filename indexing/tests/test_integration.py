"""Real caller paths, public archive guardrails and replay of written receipts."""
from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from geocoder import assign_locations
from geocoder.examples import panel as geography, unit
from identity import resolve
from identity.model import encode
from taxonomy import classify_work
from taxonomy.fixtures import example_detail
from timeline import project
from timeline.fixtures import panel as lifecycle, TODAY, cancel

from indexing import archive, archive_revision, index_projection
from indexing.cli import main, REPORT
from indexing.examples import row, find


class Inputs(unittest.TestCase):
    def test_identity_and_geocoder(self):
        request = geography(unit("02", work_district="Darbhanga", buyer_office="City Patna"))
        notice = request["invitation"]["delivery"]
        identity, = resolve(dict(deliveries=[notice]))["public_identity"]
        geo = assign_locations(request)
        self.assertEqual(identity["tender_id"], geo["scope"]["tender_id"])
        site, = [s for s in geo["locations"] if s["role"] == "worksite"]
        item = row(tender_id=identity["tender_id"], buyer="civil", source_id="board",
                   selector="east", reference=geo["scope"]["reference"], lot=site["lot"],
                   title="Works notice", lifecycle="unknown", deadline=None,
                   locations=[dict(lot=site["lot"], role=site["role"], key=site["district"],
                                   citation=site["assertions"][0])])
        self.assertEqual(geo["scope"]["source_key"], item["source_key"])
        report = index_projection(dict(revisions=[item],
                                       queries=[find(item, district="state:BR/district:DB"),
                                                find(item, district="state:BR/district:PT")]))
        self.assertEqual("02", report["results"][0][0]["lot"])
        self.assertEqual([], report["results"][1])

    def test_timeline_cancellation(self):
        events = lifecycle()
        cancel(events)
        report = project(events, TODAY)
        binding = report["scope"]
        lot = report["lots"]["A"]
        revision = row(buyer="parks", source_id="issuer", tenant="north", selector=binding["selector"],
                       tender_id=binding["tender_id"], reference=binding["reference"],
                       title=lot["label"], lifecycle=lot["status"], deadline=lot["deadline"],
                       observed_at=report["as_of"], citation=lot["reason"]["events"][0])
        self.assertEqual(binding["source_key"], revision["source_key"])
        out = index_projection(revision)
        self.assertEqual([], out["documents"])
        self.assertEqual("cancelled", out["tombstones"][0]["lifecycle"])

    def test_taxonomy_ancestors_and_secondary_work(self):
        title = "Construction of road plus drainage"
        request = dict(records=[dict(detail=example_detail(title))])
        tender, = classify_work(request)["tenders"]
        labels = [dict(lot="A", category=a["category"], citation=a["support"][0]["evidence"]["sha256"])
                  for a in tender["current"]["assignments"]]
        item = row(tenant="central", source_id="purchases", title=title, categories=labels,
                   reference=tender["ref"]["official_id"])
        self.assertEqual(tender["ref"]["source_key"], item["source_key"])
        results = index_projection(dict(revisions=[item],
                                        queries=[find(item, category=c)
                                                 for c in ["works", "road", "drainage", "goods"]]))
        self.assertEqual([1, 1, 1, 0], list(map(len, results["results"])))

    def test_public_correction_and_sibling(self):
        newer, older = [archive_revision("bsbccl-nit04-2026", "02", v) for v in (3, 2)]
        self.assertEqual("2026-06-15T15:00", older["deadline"])
        self.assertLess(newer["observed_at"], older["observed_at"])
        view = index_projection(dict(revisions=[newer, older]))
        self.assertEqual(["indexed", "stale"], [w["status"] for w in view["writes"]])
        records = archive(view)
        tender, = [t for t in records if t["id"] == "bsbccl-nit04-2026"]
        self.assertEqual(["2026-06-10T15:00", "2026-06-22T15:00"],
                         [lot["deadline"] for lot in tender["lots"]])
        self.assertEqual(newer["evidence"]["citation"], tender["lots"][1]["changes"][1]["evidence"]["url"])
        self.assertEqual(json.loads((Path(__file__).resolve().parents[2] / "data/sample.json").read_text()),
                         records)
        for bad in (index_projection(older), index_projection(row()),
                    index_projection(dict(newer, extra={"private": "never transfer"})),
                    index_projection(dict(newer, deadline="2026-06-15T15:00"))):
            with self.assertRaises(ValueError):
                archive(bad)

    def test_other_public_chain(self):
        revision = archive_revision("nlsiu-academic-2025", "works", 2)
        t, = [x for x in archive(index_projection(revision)) if x["id"] == revision["tender_id"]]
        self.assertEqual("2025-03-28T17:00", t["lots"][0]["deadline"])
        with self.assertRaises(ValueError):
            archive_revision(t["id"], "works", 3)


class CLI(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)

    def run_cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return main(["indexing", "index-projection", *map(str, args), "--out", str(self.path)])

    def test_bounded_private_input(self):
        source = self.path / "caller.json"
        for invalid in ['{"revisions":[],"revisions":[]}', '{"revisions":[NaN]}', ' '*1048577]:
            source.write_text(invalid)
            self.assertEqual(1, self.run_cli("--input", source))
        source.write_text(encode(row()))
        linked = self.path / "linked"
        linked.symlink_to(source)
        self.assertEqual(1, self.run_cli("--input", linked))
        self.assertEqual(0, self.run_cli("--input", source))
        target = self.path / REPORT
        self.assertEqual(0o600, target.stat().st_mode & 0o777)
        before = target.read_bytes()
        source.write_text(encode(row(2)))
        self.assertEqual(1, self.run_cli("--input", source))
        self.assertEqual(before, target.read_bytes())

    def test_saved_receipts(self):
        self.assertEqual(0, self.run_cli("--case", "all"))
        written = sorted(self.path.glob("P*/" + REPORT))
        self.assertEqual(26, len(written))
        for i, name in enumerate(written, 1):
            report = json.loads(name.read_text())
            self.assertEqual(f"C074.{i-(i>15):02}", report["pocket"])
            self.assertEqual(f"P074.{i:02}", report["case"])
            payload = encode(report["fixture"]).encode()
            self.assertEqual(sha256(payload).hexdigest(), report["input_sha256"])
            self.assertEqual(report["decision"], index_projection(report["fixture"]))
            self.assertTrue(report["mutation_detected"])

    def test_pair(self):
        self.assertEqual(0, self.run_cli("--case", "C074.15"))
        self.assertEqual(["P074.15", "P074.16"], sorted(p.name for p in self.path.iterdir()))
        self.assertEqual(1, self.run_cli("--case", "P074.16"))
