"""B04 group 3 (efficient fetch): A, B and A-prime runs over synthetic validators, copies, files and transfers."""
from v3.b04 import fetch as X
from v3.b04 import fixtures as F
from v3.b04.common import digest, plus, sha
from v3.b04.tests.base import B04Case

D11 = "f42952da3936a7e3a27706751315cd6fc0b70f3b74dea9dc3116e0267c2444d7"
D12 = "2667c50b3d73868af64ee74d69f04e6a79fdbea3ed68e5ecb7433bc11fb1dc67"
D13 = "4c40c38983a558fcc8cec2cdb706d1cda3e689539cb4da893c62318a7ca67dcf"
D14 = "2e11f9626aef4c2315c8b082fa0f591b86936f754f2fc433910e6f1aa044cc1f"
D15 = "0a02ca7b29b5a39519e6945842d936166d4da076e065629e481ea0d06049097c"
DG3 = "35d2104478f045377974bd8dd8fb96f97827911e2d1f101b844bdda10a801d17"
BR_KEY, GEM_KEY = f"{F.BR}:listing|en", f"{F.GEM}:listing|en"
FRESH = {f"{F.LISTING_URL}|en": "2026-06-14T05:45:00Z", f"{F.LISTING_URL}|hi": "2026-06-14T05:45:00Z"}


def run_11(folder=None, switched=False, rows=10):
    supported = {"last_modified"} if switched else {"etag"}
    response = F.full_listing(rows=rows) if switched else {"status": 304, "headers": {"etag": '"v7"'}}
    result, store = X.check_route(dict(F.STORED), BR_KEY, supported, response)
    return {"result": result, "store": store}


def run_12(folder=None, variant="en"):
    request = {"url": F.LISTING_URL, "variant": variant}
    bound, fresh = X.bind_304(F.copies(), request, {"status": 304, "headers": {"etag": '"en-7"'}}, F.T0, FRESH)
    return {"bound": bound, "freshness": fresh}


def run_13(folder=None, replaced=False):
    prior = X.scan_listing({}, F.LISTING_BODY, F.attachments())["state"]
    out = X.scan_listing(prior, F.LISTING_BODY, F.attachments(replaced))
    return {"prior": prior, "scan": out}


def run_14(folder, together=False):
    path = folder / "extraction.sqlite"
    a = X.open_jobs(path)
    doc = sha(F.PDF_BYTES)
    out = {"peeks": None}
    if together:
        b = X.open_jobs(path)
        out["peeks"] = [X.peek(a, doc, "boq-v2", "pdf-1.4"), X.peek(b, doc, "boq-v2", "pdf-1.4")]
        out["first"] = [X.request_extraction(a, doc, "boq-v2", "pdf-1.4", "worker-1"),
                        X.request_extraction(b, doc, "boq-v2", "pdf-1.4", "worker-2")]
        b.close()
    else:
        out["first"] = [X.request_extraction(a, doc, "boq-v2", "pdf-1.4", "worker-1")]
    out["sibling"] = X.request_extraction(a, doc, "boq-v2", "pdf-1.5", "worker-1")
    out["replay"] = X.request_extraction(a, doc, "boq-v2", "pdf-1.4", "worker-3")
    out["ledger"] = X.ledger(a)
    a.close()
    return out


def run_15(folder=None, partial=False):
    return X.byte_savings(F.byte_checks(partial), F.BASELINES)


class TestB04_11(B04Case):
    """B04.11 Only supported validators are sent, and a full response is still checked for completeness."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["result"], {"route": BR_KEY, "sent": {"If-None-Match": '"v7"'}, "omitted": ["last_modified"],
                                         "status": 304, "result": "not-modified"})
        self.assertEqual(out["store"], F.STORED)
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(switched=True)
        self.assertEqual(out["result"]["sent"], {"If-Modified-Since": F.LM_OLD})
        self.assertEqual(out["result"]["omitted"], ["etag"])
        self.assertEqual(out["result"]["completeness"], {"complete": True, "rows": 10, "declared": 10,
                                                         "missing_pages": []})
        self.assertEqual(out["store"][BR_KEY], {"last_modified": F.LM_NEW})
        short = run_11(switched=True, rows=9)
        self.assertEqual((short["result"]["result"], short["store"][BR_KEY]), ("incomplete", F.STORED[BR_KEY]))
        self.assertEqual(out["store"][GEM_KEY], original["store"][GEM_KEY])

    def test_a_replay(self):
        again = self.assert_replay("b04-11", run_11, D11)
        self.assertEqual(again["result"]["result"], "not-modified")


class TestB04_12(B04Case):
    """B04.12 A 304 without a matching complete copy of the same variant stays inconclusive."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["bound"], {"key": f"{F.LISTING_URL}|en", "result": "reused", "digest": "en-digest-synthetic"})
        self.assertEqual(out["freshness"][f"{F.LISTING_URL}|en"], "2026-06-14T06:00:00Z")
        archive, fresh = X.bind_304(F.copies(), {"url": "https://eproc.synthetic.invalid/archive", "variant": "en"},
                                    {"status": 304, "headers": {"etag": '"ar-1"'}}, F.T0, FRESH)
        self.assertEqual((archive["result"], archive["reason"], fresh), ("inconclusive", "prior-incomplete", FRESH))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(variant="hi")
        self.assertEqual(out["bound"], {"key": f"{F.LISTING_URL}|hi", "result": "inconclusive",
                                        "reason": "validator-mismatch"})
        self.assertEqual(out["freshness"], FRESH)
        self.assertEqual(original["freshness"][f"{F.LISTING_URL}|hi"], FRESH[f"{F.LISTING_URL}|hi"])

    def test_a_replay(self):
        again = self.assert_replay("b04-12", run_12, D12)
        self.assertEqual(again["bound"]["result"], "reused")


class TestB04_13(B04Case):
    """B04.13 An unchanged listing digest does not hide a replaced attachment version."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["scan"]["listing_changed"], out["scan"]["queue"]), (False, []))
        self.assertEqual(out["scan"]["state"], out["prior"])
        self.assertEqual(len(out["prior"]["files"]), 3)
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(replaced=True)
        url = "https://eproc.synthetic.invalid/files/SYN-BR-2026-0105/nit.pdf"
        self.assertFalse(out["scan"]["listing_changed"])
        self.assertEqual([q["url"] for q in out["scan"]["queue"]], [url])
        self.assertNotEqual(out["scan"]["state"]["files"][url], original["prior"]["files"][url])
        for other, version in original["prior"]["files"].items():
            if other != url:
                self.assertEqual(out["scan"]["state"]["files"][other], version)
        self.assertEqual(out["scan"]["state"]["listing"], original["scan"]["state"]["listing"])

    def test_a_replay(self):
        again = self.assert_replay("b04-13", run_13, D13)
        self.assertEqual(again["scan"]["queue"], [])


class TestB04_14(B04Case):
    """B04.14 One extraction job and one charge per document digest, schema and parser version."""

    def test_a_original(self):
        out = run_14(self.folder())
        self.assertEqual([r["state"] for r in out["first"]], ["queued"])
        self.assertEqual((out["sibling"]["state"], out["replay"]["state"], out["replay"]["charged"]),
                         ("queued", "exists", 0))
        self.assertEqual((len(out["ledger"]["jobs"]), out["ledger"]["units"]), (2, 2))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14(self.folder())
        out = run_14(self.folder(), together=True)
        self.assertEqual(out["peeks"], [False, False])
        self.assertEqual([(r["state"], r["charged"], r["by"]) for r in out["first"]],
                         [("queued", 1, "worker-1"), ("exists", 0, "worker-2")])
        self.assertEqual(out["ledger"], original["ledger"])
        self.assertEqual(out["sibling"], original["sibling"])

    def test_a_replay(self):
        again = self.assert_replay("b04-14", run_14, D14)
        self.assertEqual(again["ledger"]["units"], 2)


class TestB04_15(B04Case):
    """B04.15 Byte savings count failed partial transfers and exclude checks with no known full baseline."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["full_equivalent"], out["transferred"], out["saved"]), (360000, 120700, 239300))
        self.assertEqual(out["excluded"], ["C4"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(partial=True)
        self.assertEqual((out["full_equivalent"], out["transferred"], out["saved"]), (360000, 160700, 199300))
        self.assertEqual(out["rows"][2], {"id": "C3", "full": 120000, "actual": 40350, "attempts": 2})
        self.assertEqual(out["rows"][:2], original["rows"][:2])
        self.assertEqual(out["excluded"], original["excluded"])

    def test_a_replay(self):
        again = self.assert_replay("b04-15", run_15, D15)
        self.assertEqual(again["saved"], 239300)


def run_group3(folder):
    conn = X.open_jobs(folder / "extraction.sqlite")
    state = {"copies": {}, "freshness": {}, "parses": 0}
    request = {"url": F.LISTING_URL, "variant": "en"}
    pages = [{"id": "P1", "request": request, "status": 200, "headers": {"etag": '"en-8"'}, "body": F.LISTING_BODY},
             {"id": "P2", "request": request, "status": 304, "headers": {"etag": '"en-8"'}},
             {"id": "P3", "request": request, "status": 200, "headers": {"etag": '"en-9"'}, "body": F.LISTING_BODY}]
    results = [X.process(state, conn, page, plus(F.T0, minutes=15 * n)) for n, page in enumerate(pages)]
    headers, _ = X.conditional_headers({"etag": state["copies"][f"{F.LISTING_URL}|en"]["etag"]}, {"etag"})
    prior = X.scan_listing({}, F.LISTING_BODY, F.attachments())["state"]
    files = X.scan_listing(prior, F.LISTING_BODY, F.attachments())
    out = {"results": results, "parses": state["parses"], "freshness": state["freshness"], "next_headers": headers,
           "file_queue": files["queue"], "ledger": X.ledger(conn),
           "bytes": X.byte_savings([{"id": p["id"], "representation": "BR-listing-en",
                                     "attempts": [{"bytes": len(p.get("body", b"")) + 300}]} for p in pages],
                                   {"BR-listing-en": len(F.LISTING_BODY) + 300})}
    conn.close()
    return out


class TestGroupB04_3(B04Case):
    """B04-3 An unchanged page, by 304 or by identical body, causes no second parse or AI job."""

    def test_group_scenario(self):
        out = run_group3(self.folder())
        self.assertEqual([(r["result"], r["parsed"], r["job"]) for r in out["results"]],
                         [("parsed", True, "queued"), ("reused", False, None), ("unchanged-body", False, None)])
        self.assertEqual(out["parses"], 1)
        self.assertEqual((len(out["ledger"]["jobs"]), out["ledger"]["units"]), (1, 1))
        self.assertEqual(out["freshness"], {f"{F.LISTING_URL}|en": "2026-06-14T06:30:00Z"})
        self.assertEqual(out["next_headers"], {"If-None-Match": '"en-9"'})
        self.assertEqual(out["file_queue"], [])
        self.assertEqual(out["bytes"]["saved"], len(F.LISTING_BODY))
        self.assert_replay("b04-g3", run_group3, DG3)
