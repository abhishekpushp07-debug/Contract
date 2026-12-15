"""R04 group 4 (site compatibility): A, B and A-prime runs on synthetic traces and a synthetic archive site."""
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote_plus

from v3.r04 import main_site as S

ORIGIN = "http://archive.example.invalid"
HINDI = "सड़क निर्माण"
BUYER = "Bihar State Building Construction Corporation Ltd."


def _view(query, ids, precomposed=False):
    text = query.replace("\u0921\u093c", "\u095c") if precomposed else query
    return {"url": ORIGIN + "/?q=" + quote_plus(text), "input": query, "ids": list(ids)}


class TestR04_16(unittest.TestCase):
    """R04.16 A Hindi query and its visible results survive opening a result and going Back."""

    def test_a_original(self):
        before = _view("construction", ["synthetic-1", "synthetic-2"])
        result = S.history_check("construction", before, dict(before))
        self.assertEqual((result["survived"], result["reasons"]), (True, []))

    def test_b_changed(self):
        english = S.history_check("construction", _view("construction", ["synthetic-1"]),
                                  _view("construction", ["synthetic-1"]))
        before = _view(HINDI, ["synthetic-road-61", "synthetic-road-62"])
        after = _view(HINDI, ["synthetic-road-61", "synthetic-road-62"], precomposed=True)
        self.assertIn("%E0%A5%9C", after["url"])
        self.assertIn("%E0%A4%A1%E0%A4%BC", before["url"])
        result = S.history_check(HINDI, before, after)
        self.assertEqual((result["survived"], result["reasons"]), (True, []))
        lost = S.history_check(HINDI, before, dict(after, url=ORIGIN + "/"))
        self.assertEqual(lost["reasons"], ["query-lost-in-url"])
        mangled = dict(after, url=ORIGIN + "/?q=" + quote_plus(HINDI.encode().decode("latin-1")))
        self.assertEqual(S.history_check(HINDI, before, mangled)["reasons"], ["query-lost-in-url"])
        still_open = dict(after, url=after["url"] + "&tender=synthetic-road-62")
        self.assertEqual(S.history_check(HINDI, before, still_open)["reasons"], ["detail-still-open"])
        emptied = dict(after, input="")
        self.assertEqual(S.history_check(HINDI, before, emptied)["reasons"], ["query-lost-in-box"])
        box_mangled = dict(after, input=HINDI.encode().decode("latin-1"))
        self.assertEqual(S.history_check(HINDI, before, box_mangled)["reasons"], ["query-lost-in-box"])
        replaced = dict(after, ids=["synthetic-road-61", "synthetic-road-99"])
        self.assertEqual(S.history_check(HINDI, before, replaced)["reasons"], ["results-changed"])
        self.assertEqual(S.history_check(HINDI, before, dict(after, ids=[]))["reasons"], ["results-changed"])
        self.assertEqual(S.history_check("construction", _view("construction", ["synthetic-1"]),
                                         _view("construction", ["synthetic-1"])), english)

    def test_a_replay(self):
        before = _view("construction", ["synthetic-1", "synthetic-2"])
        first = S.history_check("construction", before, dict(before))
        self.assertEqual(S.history_check("construction", before, dict(before)), first)


class TestR04_17(unittest.TestCase):
    """R04.17 National scope and the selected department stay independent after a reload."""

    def test_a_original(self):
        url = ORIGIN + "/?buyer=" + quote_plus(BUYER)
        result = S.scope_check({"scope": "", "buyer": BUYER}, url, {"national": False, "department": BUYER})
        self.assertEqual(result, {"independent": True, "reasons": []})

    def test_b_changed(self):
        url = ORIGIN + "/?scope=national&buyer=" + quote_plus(BUYER)
        result = S.scope_check({"scope": "national", "buyer": BUYER}, url, {"national": True, "department": BUYER})
        self.assertEqual(result, {"independent": True, "reasons": []})
        dropped = S.scope_check({"scope": "national", "buyer": BUYER}, ORIGIN + "/?scope=national",
                                {"national": True, "department": "All departments"})
        self.assertEqual(dropped["reasons"], ["buyer-param", "department-control"])
        unchecked = S.scope_check({"scope": "national", "buyer": BUYER}, url, {"national": False, "department": BUYER})
        self.assertEqual(unchecked["reasons"], ["national-control"])
        sibling = S.scope_check({"scope": "", "buyer": BUYER}, ORIGIN + "/?buyer=" + quote_plus(BUYER),
                                {"national": False, "department": BUYER})
        self.assertTrue(sibling["independent"])

    def test_a_replay(self):
        url = ORIGIN + "/?buyer=" + quote_plus(BUYER)
        runs = [S.scope_check({"scope": "", "buyer": BUYER}, url, {"national": False, "department": BUYER})
                for _ in range(2)]
        self.assertEqual(runs[0], runs[1])


class TestR04_18(unittest.TestCase):
    """R04.18 A stalled first response offers manual retry and is ignored when it arrives late."""

    def test_a_original(self):
        trace = S.stalled_retry(["synthetic-a"], ["synthetic-b"], stall=False)
        self.assertEqual(trace, {"retry_offered": False, "rendered": ["synthetic-a"], "ignored": []})

    def test_b_changed(self):
        trace = S.stalled_retry(["synthetic-late-original"], ["synthetic-retry"], stall=True)
        self.assertEqual(trace["ignored"], [["synthetic-late-original"]])
        self.assertTrue(S.stale_check(trace, ["synthetic-retry"], ["synthetic-late-original"])["pass"])
        self.assertFalse(S.stale_check(dict(trace, rendered=["synthetic-late-original"]), ["synthetic-retry"],
                                       ["synthetic-late-original"])["pass"])
        self.assertEqual(S.stalled_retry(["synthetic-a"], ["synthetic-b"], stall=False)["rendered"], ["synthetic-a"])

    def test_a_replay(self):
        first = S.stale_check(S.stalled_retry(["synthetic-a"], ["synthetic-b"], stall=False), ["synthetic-a"], [])
        again = S.stale_check(S.stalled_retry(["synthetic-a"], ["synthetic-b"], stall=False), ["synthetic-a"], [])
        self.assertEqual(again["digest"], first["digest"])


RECORDS = [{"id": "bsbccl-nit43-2026", "synthetic": True}, {"id": "bsbccl-nit04-2026", "synthetic": True}]
PREVIEW = "/worksites/in-br"


class TestR04_19(unittest.TestCase):
    """R04.19 A missing Bihar detail record offers only a same-origin return to the preview."""

    def test_a_original(self):
        view = S.fallback_view(RECORDS, ORIGIN, PREVIEW, "bsbccl-nit43-2026")
        self.assertEqual((view["status"], view["actions"]), ("found", []))

    def test_b_changed(self):
        view = S.fallback_view(RECORDS, ORIGIN, PREVIEW, "bsbccl-nit99-2026")
        self.assertEqual((view["status"], view["actions"]), ("missing", [PREVIEW]))
        page = ORIGIN + PREVIEW + "?tender=bsbccl-nit99-2026"
        result = S.fallback_check(ORIGIN, page, PREVIEW, view["actions"])
        self.assertEqual((result["safe"], result["targets"]), (True, [ORIGIN + PREVIEW]))
        for unsafe in ("//preview.example.invalid" + PREVIEW, "javascript:history.back()", "?tender=bsbccl-nit99-2026"):
            self.assertFalse(S.fallback_check(ORIGIN, page, PREVIEW, [unsafe])["safe"], unsafe)
        self.assertFalse(S.fallback_check(ORIGIN, page, PREVIEW, [])["safe"])
        self.assertEqual(S.fallback_view(RECORDS, ORIGIN, PREVIEW, "bsbccl-nit04-2026")["status"], "found")

    def test_a_replay(self):
        first = S.fallback_view(RECORDS, ORIGIN, PREVIEW, "bsbccl-nit43-2026")
        self.assertEqual(S.fallback_view(RECORDS, ORIGIN, PREVIEW, "bsbccl-nit43-2026"), first)


FOLLOW_UP = ["/api/v1/tenders?q=%E0%A4%A8%E0%A4%BF%E0%A4%B0%E0%A5%8D%E0%A4%AE%E0%A4%BE%E0%A4%A3",
             "/api/v1/tenders/meghalaya-crif-61", "/?q=construction"]


class _Site(unittest.TestCase):
    def store(self, cls=S.ReportStore):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return cls(Path(tmp.name) / "private-reports")


class TestR04_20(_Site):
    """R04.20 A read-only report store leaves search and detail requests usable."""

    def test_a_original(self):
        site = S.SyntheticArchiveSite(self.store())
        result = S.isolate_report_failure(site, "synthetic report", FOLLOW_UP)
        self.assertEqual((result["report_status"], result["usable"], result["reports"]), (201, True, 1))

    def test_b_changed(self):
        healthy = S.SyntheticArchiveSite(self.store())
        site = S.SyntheticArchiveSite(self.store(S.ReadOnlyStore))
        status, body = site.post_report("synthetic report")
        self.assertEqual((status, json.loads(body)["code"]), (503, "EROFS"))
        result = S.isolate_report_failure(site, "synthetic report", FOLLOW_UP)
        self.assertEqual(result["follow_up"], [(r, 200) for r in FOLLOW_UP])
        self.assertEqual((result["usable"], result["reports"]), (True, 0))
        self.assertEqual([site.get(r) for r in FOLLOW_UP], [healthy.get(r) for r in FOLLOW_UP])

    def test_a_replay(self):
        first = S.isolate_report_failure(S.SyntheticArchiveSite(self.store()), "synthetic report", FOLLOW_UP)
        site = S.SyntheticArchiveSite(self.store())
        again = S.isolate_report_failure(site, "synthetic report", FOLLOW_UP)
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(site.post_report("synthetic report")[0], 200)
        self.assertEqual(site.store.count(), 1)


class TestGroupR04_4(_Site):
    """R04-4 A failed report submission cannot disable tender search."""

    def test_group_scenario(self):
        site = S.SyntheticArchiveSite(self.store(S.ReadOnlyStore))
        self.assertEqual(site.post_report("synthetic report " + HINDI)[0], 503)
        status, body = site.get("/api/v1/tenders?q=" + quote_plus(HINDI))
        self.assertEqual((status, [r["id"] for r in json.loads(body)["items"]]), (200, ["meghalaya-crif-61"]))
        before = _view(HINDI, ["meghalaya-crif-61"])
        self.assertTrue(S.history_check(HINDI, before, dict(before))["survived"])
        self.assertEqual(site.get("/api/v1/tenders/meghalaya-crif-61")[0], 200)
        self.assertEqual(S.isolate_report_failure(site, "synthetic report", FOLLOW_UP)["usable"], True)
        self.assertEqual(site.store.count(), 0)
        self.assertEqual([t for t in site.trace if t[0] == "POST"], [("POST", "/api/v1/reports", 503)] * 2)
        healthy = S.SyntheticArchiveSite(self.store())
        for _ in range(2):
            healthy.post_report("synthetic report")
        self.assertEqual(healthy.store.count(), 1)


if __name__ == "__main__":
    unittest.main()
