"""R32 exit (offline): one permitted file extracted once, reused on repeat, bad files quarantined."""
from pathlib import Path
import tempfile
import unittest

from v3.r32 import fixtures as F
from v3.r32.core import TickClock, digest, sha
from v3.r32.pipeline import Queue, bounded_pdf_parser, workbook_parser
from v3.r32.reuse import ExtractionCache, Extractions
from v3.r32.storage import ContentStore
from v3.r32.worker import BoundedWorker

NOW = "2026-05-01T12:00:00Z"
NIT = F.numbered_pages(1, count=4)


class TestExitR32(unittest.TestCase):
    """R32-exit Extract a permitted file once, skip extraction on repeat, keep the queue moving."""

    def build(self):
        handle = tempfile.TemporaryDirectory()
        self.addCleanup(handle.cleanup)
        store = ContentStore(Path(handle.name))
        grant = dict(actions=["read", "process"], expires_at="2026-12-31T00:00:00Z")
        queue = [dict(id="occ-1", source_id="nit", name="nit.pdf", data=NIT),
                 dict(id="occ-2", source_id="cor", name="corrigendum.pdf", data=F.broken_tree_pdf()),
                 dict(id="occ-3", source_id="cut", name="annex.pdf", data=F.truncated_pdf()),
                 dict(id="occ-4", source_id="exe", name="layout.dwg", data=F.inert_executable()),
                 dict(id="occ-5", source_id="boq", name="boq.xlsx", data=F.rates_xlsx())]
        for item in queue:
            store.attach(item["source_id"], item["data"], "private-retained", grant)
        worker = BoundedWorker(slots=1)
        service = Extractions(store, ExtractionCache(), TickClock())
        runner = Queue(service, dict(pdf_text=bounded_pdf_parser(worker), workbook=workbook_parser()))
        return runner, worker, queue

    def test_exit(self):
        runner, worker, queue = self.build()
        first = runner.run(queue, NOW)
        self.assertEqual([(r["occurrence"], r["outcome"]) for r in first["results"]], [
            ("occ-1", "extracted"), ("occ-2", "quarantined"), ("occ-3", "quarantined"),
            ("occ-4", "quarantined"), ("occ-5", "extracted")])
        self.assertEqual([r["reason"] for r in first["results"][1:4]], [
            "parser_error:pdf_page_count", "malformed:pdf_xref", "quarantined:executable_signature"])
        self.assertEqual(first["extractions"], 2)
        self.assertEqual([(e["kind"], e["outcome"]) for e in worker.log],
                         [("pdf_text", "done"), ("pdf_text", "error")])
        self.assertEqual(worker.busy, 0)
        nit, = [e for e in runner.service.cache.entries.values() if e["sha256"] == sha(NIT)]
        self.assertEqual(nit["output_sha256"], first["results"][0]["output_sha256"])
        self.assertEqual([p["label"] for p in nit["output"]], [None, "1", "2", "3", "4"])

        repeat = runner.run(queue, NOW)
        self.assertEqual(repeat["extractions"], 0)
        self.assertEqual([r.get("cached") for r in repeat["results"]], [True, None, None, None, True])
        self.assertEqual(repeat["digest"], first["digest"])
        self.assertEqual(len(worker.log), 2)  # the repeat started no parser at all
        self.assertEqual(sorted(runner.quarantine), sorted(sha(i["data"]) for i in queue[1:4]))

        # A fresh, independent replay of the untouched queue gives the same decisions.
        runner2, worker2, queue2 = self.build()
        self.assertEqual(runner2.run(queue2, NOW)["digest"], first["digest"])
        self.assertEqual(len(worker2.log), 2)


if __name__ == "__main__":
    unittest.main()
