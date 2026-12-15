"""R32 group 5 (reuse accounting): A, B and A-prime runs on a private store and extraction cache."""
import math
from pathlib import Path
import tempfile
import unittest

from v3.r32 import fixtures as F
from v3.r32.archives import passive_workbook
from v3.r32.core import Rejected, TickClock, digest, sha
from v3.r32.pages import read_pages
from v3.r32.reuse import ExtractionCache, Extractions, Parser, cache_key, measured_run, read_all, run_packet
from v3.r32.storage import ContentStore

NOW = "2026-05-01T12:00:00Z"
NIT = F.numbered_pages(0, count=20)  # 8,732 bytes: three 4 KiB reads
BOQ = F.rates_xlsx()


def pdf_parser(version="2.0.0", output_version=None):
    return Parser("pdf_text", version, lambda data, options: read_pages(data),
                  output_version=output_version, output_options=("layout",))


def workbook_parser(version="1.4.0", output_version=None):
    return Parser("workbook", version, lambda data, options: passive_workbook(data)["cells"],
                  output_version=output_version)


class Bench(unittest.TestCase):
    def service(self, abort_at=None):
        handle = tempfile.TemporaryDirectory()
        self.addCleanup(handle.cleanup)
        store = ContentStore(Path(handle.name))
        grant = dict(actions=["read", "process"], expires_at="2026-12-31T00:00:00Z")
        for source_id, body in (("nit", NIT), ("nit-mirror", NIT), ("boq", BOQ)):
            store.attach(source_id, body, "private-retained", grant)
        clock = TickClock()
        opener = lambda data: F.AbortingStream(data, clock, abort_at=abort_at, tick=0.5)
        return Extractions(store, ExtractionCache(), clock, open_stream=opener)


class TestR32_21(Bench):
    """R32.21 A parser version bump makes incompatible earlier extracts unavailable."""

    def run_original(self):
        svc = self.service()
        first = svc.extract("nit", pdf_parser(), {}, NOW)
        repeat = svc.extract("nit", pdf_parser(), {}, NOW)
        boq = svc.extract("boq", workbook_parser(), {}, NOW)
        return svc, first, repeat, boq

    def test_a_original(self):
        svc, first, repeat, boq = self.run_original()
        self.assertEqual((first["cached"], repeat["cached"], boq["cached"]), (False, True, False))
        self.assertEqual(first["key"], cache_key(first["sha256"], pdf_parser(), {}))
        self.assertEqual(repeat["output_sha256"], first["output_sha256"])
        self.assertEqual(svc.extractions, 2)

    def test_b_changed(self):
        svc, first, _, boq = self.run_original()
        bumped = svc.extract("nit", pdf_parser("3.0.0"), {}, NOW)  # same PDF, new parser version
        self.assertNotEqual(bumped["key"], first["key"])
        self.assertEqual((bumped["cached"], bumped["parser_version"]), (False, "3.0.0"))
        self.assertEqual(svc.extractions, 3)
        self.assertIn(first["key"], svc.cache.entries)  # kept, but never served to 3.0.0
        self.assertTrue(svc.extract("nit", pdf_parser(), {"log_level": "debug"}, NOW)["cached"])
        self.assertFalse(svc.extract("nit", pdf_parser(), {"layout": "raw"}, NOW)["cached"])
        # Sibling: the workbook extract is still a hit with its original output.
        again = svc.extract("boq", workbook_parser(), {}, NOW)
        self.assertEqual((again["cached"], again["output_sha256"]), (True, boq["output_sha256"]))

    def test_a_replay(self):
        _, first, _, boq = self.run_original()
        svc, _, _, _ = self.run_original()
        svc.extract("nit", pdf_parser("3.0.0"), {}, NOW)
        svc, again, _, boq2 = self.run_original()
        self.assertEqual(digest([again["key"], again["output_sha256"], boq2["output_sha256"]]),
                         digest([first["key"], first["output_sha256"], boq["output_sha256"]]))
        self.assertEqual(svc.extractions, 2)


class TestR32_22(Bench):
    """R32.22 Revoked processing permission blocks access even to existing extracted text."""

    def run_original(self):
        svc = self.service()
        return svc, svc.extract("nit", pdf_parser(), {}, NOW)

    def test_a_original(self):
        svc, first = self.run_original()
        self.assertEqual((first["cached"], svc.extractions, svc.cache.lookups), (False, 1, 1))
        self.assertEqual(first["output"][4]["text"], "Clause body on printed page 5")

    def test_b_changed(self):
        svc, first = self.run_original()
        svc.store.revoke("nit", "process")
        lookups = svc.cache.lookups
        with self.assertRaises(Rejected) as refused:
            svc.extract("nit", pdf_parser(), {}, NOW)
        self.assertEqual(refused.exception.reason, "processing_not_permitted")
        self.assertEqual(refused.exception.detail["why"], "not_granted")
        self.assertEqual(svc.cache.lookups, lookups)  # authorisation came before any cache lookup
        self.assertIn(first["key"], svc.cache.entries)
        # Sibling: another permitted source of the same bytes still reuses the extract.
        mirror = svc.extract("nit-mirror", pdf_parser(), {}, NOW)
        self.assertEqual((mirror["cached"], mirror["output_sha256"]), (True, first["output_sha256"]))
        self.assertEqual(svc.extractions, 1)

    def test_a_replay(self):
        _, first = self.run_original()
        svc, _ = self.run_original()
        svc.store.revoke("nit", "process")
        svc, again = self.run_original()
        self.assertEqual(again["output_sha256"], first["output_sha256"])
        self.assertEqual((svc.extractions, svc.denials), (1, []))


class TestR32_23(Bench):
    """R32.23 Three tenders sharing one permitted attachment need one extraction and stay distinct."""

    def run_original(self):
        svc = self.service()
        links = [svc.link(F.TENDER, "lot-1", "nit", pdf_parser(), {}, NOW),
                 svc.link(F.GEM, "lot-3", "nit", pdf_parser(), {}, NOW)]
        return svc, links

    def test_a_original(self):
        svc, links = self.run_original()
        self.assertEqual(svc.extractions, 1)
        self.assertEqual(len({l["link_id"] for l in links}), 2)
        self.assertEqual(list(svc.tenders()), sorted([F.TENDER, F.GEM]))

    def test_b_changed(self):
        svc, links = self.run_original()
        third = svc.link("SYNTHETIC-TENDER-3", "lot-1", "nit", pdf_parser(), {}, NOW)
        self.assertEqual(svc.extractions, 1)
        self.assertEqual(len({l["link_id"] for l in svc.links.values()}), 3)
        self.assertEqual(third["extract_key"], links[0]["extract_key"])
        grouped = svc.tenders()
        self.assertEqual(sorted(grouped), sorted([F.TENDER, F.GEM, "SYNTHETIC-TENDER-3"]))
        self.assertEqual([len(v) for v in grouped.values()], [1, 1, 1])
        # Siblings: the first two tender links are unchanged records.
        self.assertEqual([grouped[F.TENDER][0], grouped[F.GEM][0]], links)

    def test_a_replay(self):
        _, links = self.run_original()
        svc, _ = self.run_original()
        svc.link("SYNTHETIC-TENDER-3", "lot-1", "nit", pdf_parser(), {}, NOW)
        svc, again = self.run_original()
        repeat = svc.link(F.TENDER, "lot-1", "nit", pdf_parser(), {}, NOW)
        self.assertEqual(digest(again), digest(links))
        self.assertEqual((repeat, len(svc.links), svc.extractions), (again[0], 2, 1))


class TestR32_24(Bench):
    """R32.24 A partly processed document records the bytes actually read and the elapsed time."""

    def run_original(self, abort_at=None):
        clock = TickClock()
        stream = F.AbortingStream(NIT, clock, abort_at=abort_at, tick=0.5)
        return measured_run(stream, read_all, clock)

    def test_a_original(self):
        data, record = self.run_original()
        self.assertEqual(data, NIT)
        self.assertEqual((record["status"], record["bytes_read"], record["seconds"]), ("done", 8732, 1.5))

    def test_b_changed(self):
        _, complete = self.run_original()
        half = len(NIT) // 2
        data, record = self.run_original(abort_at=half)
        self.assertIsNone(data)
        self.assertEqual((record["status"], record["reason"]), ("aborted", "ConnectionAbortedError"))
        self.assertEqual((record["bytes_read"], record["seconds"]), (4366, math.ceil(half / 4096) * 0.5))
        # The same accounting inside the extraction service; nothing aborted is cached.
        svc = self.service(abort_at=half)
        with self.assertRaises(Rejected) as refused:
            svc.extract("nit", pdf_parser(), {}, NOW)
        self.assertEqual(refused.exception.reason, "extraction_aborted")
        self.assertEqual([(m["status"], m["bytes_read"], m["seconds"]) for m in svc.measurements],
                         [("aborted", 4366, 1.0)])
        self.assertEqual((svc.cache.entries, svc.extractions), ({}, 0))
        # Sibling: a complete read's record is unchanged by the aborted one.
        self.assertEqual(self.run_original()[1], complete)

    def test_a_replay(self):
        _, first = self.run_original()
        self.run_original(abort_at=100)
        data, again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(data), len(NIT))


class TestR32_25(Bench):
    """R32.25 A repeat of the same authorised packet runs no parser and totals the measured work it skipped."""

    PACKET = [("nit", pdf_parser(), {}), ("boq", workbook_parser(), {}), ("nit-mirror", pdf_parser(), {})]

    def run_original(self, evict=None):
        svc = self.service()
        first = run_packet(svc, self.PACKET, NOW)
        if evict:
            svc.cache.evict(evict)
        return svc, first, run_packet(svc, self.PACKET, NOW)

    def test_a_original(self):
        svc, first, replay = self.run_original()
        self.assertEqual((first["extractions"], first["unique_jobs"], first["hits"]), (2, 2, 1))
        self.assertEqual((replay["extractions"], replay["unique_jobs"], replay["hits"]), (0, 2, 3))
        self.assertEqual(replay["saved_bytes"], 2 * len(NIT) + len(BOQ))
        self.assertEqual(replay["saved_seconds"], 2 * 1.5 + 0.5)
        self.assertEqual(replay["digest"], first["digest"])

    def test_b_changed(self):
        boq_key = cache_key(sha(BOQ), workbook_parser(), {})
        svc, first, replay = self.run_original(evict=boq_key)  # one extract evicted before replay
        self.assertEqual((replay["extractions"], replay["hits"]), (1, 2))
        self.assertEqual((replay["saved_bytes"], replay["saved_seconds"]), (2 * len(NIT), 3.0))
        # Sibling: the PDF outputs are identical; overall outputs still match the first run.
        self.assertEqual(replay["outputs"], first["outputs"])
        self.assertEqual(svc.extractions, 3)

    def test_a_replay(self):
        _, first, replay = self.run_original()
        self.run_original(evict=cache_key(sha(BOQ), workbook_parser(), {}))
        _, first2, replay2 = self.run_original()
        self.assertEqual(digest([first2, replay2]), digest([first, replay]))


class TestGroupR32_5(Bench):
    """R32-5 A parser version change invalidates only the cached output it can no longer match."""

    def scenario(self):
        svc = self.service()
        before = run_packet(svc, [("nit", pdf_parser(), {}), ("boq", workbook_parser(), {})], NOW)
        release = [("nit", pdf_parser("2.0.1", output_version="2.0.0"), {}),  # declared same output
                   ("boq", workbook_parser("2.0.0"), {})]  # output may differ
        after = run_packet(svc, release, NOW)
        unchanged = run_packet(svc, release, NOW)
        return before, after, unchanged

    def test_group_check(self):
        before, after, unchanged = self.scenario()
        self.assertEqual(before["extractions"], 2)
        self.assertEqual((after["extractions"], after["hits"]), (1, 1))
        self.assertEqual(after["saved_bytes"], len(NIT))
        self.assertEqual(after["outputs"][0], before["outputs"][0])
        self.assertEqual((unchanged["extractions"], unchanged["hits"]), (0, 2))
        again = self.scenario()
        self.assertEqual(digest(again), digest([before, after, unchanged]))


if __name__ == "__main__":
    unittest.main()
