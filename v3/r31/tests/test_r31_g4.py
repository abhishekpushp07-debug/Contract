"""R31 group 4 (controlled retrieval): A, B and A-prime runs on an offline transport and injected clock."""
import os
import tempfile
import unittest
from pathlib import Path

from v3.r31 import discovery as D
from v3.r31 import fixtures as F
from v3.r31 import grants as G
from v3.r31 import retrieval as R
from v3.r31.core import Rejected, digest, sha

CDN = "https://cdn.portal.invalid"
ROUTES = [(G.ORIGIN, "/docs/"), (CDN, "/files/")]
U0 = G.ORIGIN + "/docs/n1/l1/drg-01.pdf"
U1 = CDN + "/files/drg-01.pdf"
U2 = CDN + "/files/v2/drg-01.pdf"
SIBLING = G.ORIGIN + "/docs/n1/l1/boq.xlsx"


def redirect(location):
    return {"status": 302, "headers": {"location": location}}


def routes(second_hop="/files/v2/drg-01.pdf"):
    return {U0: redirect(U1), U1: redirect(second_hop), U2: {"status": 200, "headers": {}},
            SIBLING: {"status": 200, "headers": {}}}


class TestR31_16(unittest.TestCase):
    """R31.16 A redirect to an unlisted destination stops before that destination is contacted."""

    def test_a_original(self):
        t = R.Transport(routes())
        got = R.follow(U0, t, ROUTES)
        self.assertEqual((got["state"], got["url"], got["hops"]), ("response", U2, 2))
        self.assertEqual(t.contacts, [U0, U1, U2])
        cold = R.Transport(routes())
        self.assertEqual(R.follow("https://elsewhere.invalid/docs/x.pdf", cold, ROUTES)["reason"],
                         "destination_not_approved")
        self.assertEqual(cold.contacts, [])

    def test_b_changed(self):
        t = R.Transport(routes(second_hop="https://unlisted.invalid/drg-01.pdf"))
        got = R.follow(U0, t, ROUTES)
        self.assertEqual(got, {"state": "stopped", "reason": "redirect_not_approved",
                               "stopped_before": "https://unlisted.invalid/drg-01.pdf", "hops": 2})
        self.assertEqual(t.contacts, [U0, U1])
        sibling = R.follow(SIBLING, t, ROUTES)
        self.assertEqual((sibling["state"], sibling["hops"]), ("response", 0))
        self.assertEqual(t.contacts, [U0, U1, SIBLING])

    def test_a_replay(self):
        first_t = R.Transport(routes())
        first = R.follow(U0, first_t, ROUTES)
        R.follow(U0, R.Transport(routes(second_hop="https://unlisted.invalid/drg-01.pdf")), ROUTES)
        again_t = R.Transport(routes())
        self.assertEqual(digest(R.follow(U0, again_t, ROUTES)), digest(first))
        self.assertEqual(again_t.contacts, first_t.contacts)


class TestR31_17(unittest.TestCase):
    """R31.17 Oversized or stalled bodies stop at the configured byte or time limit without a length header."""

    def read(self, delays, max_bytes=5000, deadline=10.0):
        clock = R.FakeClock()
        return R.bounded_read(R.Stream([(d, bytes([65 + i]) * 400) for i, d in enumerate(delays)], clock),
                              max_bytes, deadline, clock)

    def test_a_original(self):
        got = self.read([1, 1, 1, 1])
        self.assertEqual((got["state"], got["bytes"], got["elapsed"]), ("complete", 1600, 4.0))
        oversized = self.read([1, 1, 1, 1, 1], max_bytes=1500)
        self.assertEqual((oversized["state"], oversized["reason"], oversized["bytes"]),
                         ("stopped", "size_exceeded", 1600))

    def test_b_changed(self):
        got = self.read([1, 1, 1, 30])
        self.assertEqual((got["state"], got["reason"], got["bytes"], got["elapsed"]),
                         ("stopped", "deadline_exceeded", 1200, 10.0))
        sibling = self.read([1, 1, 1, 1])
        self.assertEqual((sibling["state"], sibling["sha256"]), ("complete", self.read([1, 1, 1, 1])["sha256"]))

    def test_a_replay(self):
        first = self.read([1, 1, 1, 1])
        self.read([1, 1, 1, 30])
        plain = lambda r: {k: v for k, v in r.items() if k != "body"}
        self.assertEqual(digest(plain(self.read([1, 1, 1, 1]))), digest(plain(first)))
        self.assertEqual(self.read([1, 1, 1, 1])["body"], first["body"])


class TestR31_18(unittest.TestCase):
    """R31.18 A changed ETag discards partial bytes before the permitted download restarts."""

    OLD, NEW = F.drawing("Site plan", 1200), F.drawing("Site plan revised", 1300)
    OTHER = F.drawing("Culvert section", 900)
    U = G.ORIGIN + "/docs/n1/l1/drg-01.pdf"
    V = G.ORIGIN + "/docs/n1/l2/drg-22.pdf"

    def partial(self, url=None, body=None, etag='"v1"'):
        body = body or self.OLD
        return {"url": url or self.U, "etag": etag, "offset": 600, "bytes": body[:600]}

    def test_a_original(self):
        server = R.RangeServer({self.U: ('"v1"', self.OLD)})
        got = R.resume(self.partial(), server)
        self.assertEqual((got["state"], got["restarted"], got["body"]), ("resumed", False, self.OLD))
        self.assertEqual(server.requests, [(self.U, 600, '"v1"')])
        with self.assertRaises(Rejected) as refused:
            R.resume(self.partial(etag='W/"v1"'), server)
        self.assertEqual(refused.exception.reason, "weak_validator")

    def test_b_changed(self):
        server = R.RangeServer({self.U: ('"v2"', self.NEW), self.V: ('"k1"', self.OTHER)})
        part = self.partial()
        got = R.resume(part, server)
        self.assertEqual((got["state"], got["reason"], got["etag"]), ("restarted", "validator_changed", '"v2"'))
        self.assertEqual(got["body"], self.NEW)
        self.assertNotEqual(got["body"], self.OLD[:600] + self.NEW[600:])
        self.assertEqual((part["bytes"], part["offset"]), (b"", 0))
        self.assertEqual(server.requests, [(self.U, 600, '"v1"'), (self.U, None, None)])
        polite = R.resume(self.partial(), R.RangeServer({self.U: ('"v2"', self.NEW)}, honour_if_range=True))
        self.assertEqual((polite["reason"], polite["body"]), ("validator_changed", self.NEW))
        sibling = R.resume(self.partial(self.V, self.OTHER, '"k1"'), server)
        self.assertEqual((sibling["state"], sibling["body"]), ("resumed", self.OTHER))

    def test_a_replay(self):
        first = R.resume(self.partial(), R.RangeServer({self.U: ('"v1"', self.OLD)}))
        R.resume(self.partial(), R.RangeServer({self.U: ('"v2"', self.NEW)}))
        server = R.RangeServer({self.U: ('"v1"', self.OLD)})
        self.assertEqual(digest({k: v for k, v in R.resume(self.partial(), server).items() if k != "body"}),
                         digest({k: v for k, v in first.items() if k != "body"}))
        self.assertEqual(len(server.requests), 1)


class TestR31_19(unittest.TestCase):
    """R31.19 An expired link is replaced only from a current row with the same notice, lot and reference."""

    EXPIRED = {"notice": F.NOTICE, "lot": "L2", "ref": "DRG-21", "filename": "layout.pdf",
               "url": F.DOCS + "l2/drg-21.pdf"}
    NIT = {"notice": F.NOTICE, "lot": "L1", "ref": "NIT-1", "filename": "nit.pdf", "url": F.DOCS + "l1/nit.pdf"}

    def current(self, reuse_name=False, drop_own_row=False):
        lots = F.edit(F.base_lots(), "DRG-21", href=F.DOCS + "l2/drg-21-r2.pdf")
        lots = F.edit(lots, "NIT-1", href=F.DOCS + "l1/nit-r1.pdf")
        if reuse_name:
            lots = F.edit(lots, "DRG-01", file="layout.pdf", href=F.DOCS + "l1/layout.pdf")
        if drop_own_row:
            lots = [(lot, [r for r in rows if r["ref"] != "DRG-21"]) for lot, rows in lots]
        return D.read_attachments(F.detail_page(lots), F.page_decision())

    def test_a_original(self):
        got = R.refresh_locator(self.EXPIRED, self.current())
        self.assertEqual((got["url"], got["refreshed_from"]), (F.DOCS + "l2/drg-21-r2.pdf", F.NOTICE + "#lot=L2&row=1"))

    def test_b_changed(self):
        listing = self.current(reuse_name=True)
        self.assertEqual([i["lot"] for i in listing["items"] if i["filename"] == "layout.pdf"], ["L1", "L2"])
        got = R.refresh_locator(self.EXPIRED, listing)
        self.assertEqual((got["lot"], got["url"]), ("L2", F.DOCS + "l2/drg-21-r2.pdf"))
        with self.assertRaises(Rejected) as refused:
            R.refresh_locator(self.EXPIRED, self.current(reuse_name=True, drop_own_row=True))
        self.assertEqual(refused.exception.reason, "no_matching_reference")
        self.assertEqual(R.refresh_locator(self.NIT, listing), R.refresh_locator(self.NIT, self.current()))

    def test_a_replay(self):
        first = R.refresh_locator(self.EXPIRED, self.current())
        R.refresh_locator(self.EXPIRED, self.current(reuse_name=True))
        self.assertEqual(digest(R.refresh_locator(self.EXPIRED, self.current())), digest(first))
        self.assertEqual(self.EXPIRED["url"], F.DOCS + "l2/drg-21.pdf")


class TestR31_20(unittest.TestCase):
    """R31.20 A 200 response one byte short of its declared length is never promoted to storage."""

    BODY, SIBLING = F.drawing("Culvert section", 1000), F.nit_combined()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.staging, self.store = Path(self.tmp.name, "staging"), Path(self.tmp.name, "store")
        self.staging.mkdir()
        self.store.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, fid, body, short=0):
        response = {"status": 200, "headers": {"content-length": str(len(body))}, "closed": "clean",
                    "chunks": [body[:500], body[500:len(body) - short]]}
        return R.stage_and_store(fid, response, self.staging, self.store)

    def test_a_original(self):
        got = self.put("DRG-22", self.BODY)
        self.assertEqual((got["state"], got["sha256"], got["written"]), ("stored", sha(self.BODY), True))
        self.assertEqual((self.store / sha(self.BODY)).read_bytes(), self.BODY)
        self.assertEqual(os.listdir(self.staging), [])

    def test_b_changed(self):
        sibling = self.put("NIT-1", self.SIBLING)
        got = self.put("DRG-22", self.BODY, short=1)
        self.assertEqual(got, {"file": "DRG-22", "state": "rejected", "reason": "length_mismatch",
                               "counted": len(self.BODY) - 1, "declared": len(self.BODY)})
        self.assertEqual(os.listdir(self.store), [sha(self.SIBLING)])
        self.assertEqual(os.listdir(self.staging), [])
        self.assertEqual(((self.store / sibling["sha256"]).read_bytes()), self.SIBLING)

    def test_a_replay(self):
        first = self.put("DRG-22", self.BODY)
        self.put("DRG-22", self.BODY, short=1)
        again = self.put("DRG-22", self.BODY)
        self.assertEqual((again["sha256"], again["written"]), (first["sha256"], False))
        self.assertEqual(os.listdir(self.store), [sha(self.BODY)])


class TestGroupR31_4(unittest.TestCase):
    """R31-4 A changed validator between chunks restarts the transfer; stored bytes are one version only."""

    OLD, NEW = F.drawing("Site plan", 1200), F.drawing("Site plan revised", 1300)

    def scenario(self, root, version):
        t = R.Transport(routes())
        hop = R.follow(U0, t, ROUTES)
        server = R.RangeServer({hop["url"]: version})
        partial = {"url": hop["url"], "etag": '"v1"', "offset": 600, "bytes": self.OLD[:600]}
        got = R.resume(partial, server)
        clock = R.FakeClock()
        body = got["body"]
        read = R.bounded_read(R.Stream([(0.5, body[i:i + 400]) for i in range(0, len(body), 400)], clock),
                              1 << 16, 10.0, clock)
        response = {"status": 200, "headers": {"content-length": str(len(body))}, "closed": "clean",
                    "chunks": [read["body"]]}
        Path(root, "staging").mkdir(exist_ok=True)
        Path(root, "store").mkdir(exist_ok=True)
        return got, R.stage_and_store("DRG-01", response, Path(root, "staging"), Path(root, "store"))

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            changed, stored = self.scenario(root, ('"v2"', self.NEW))
            self.assertEqual((changed["state"], changed["reason"]), ("restarted", "validator_changed"))
            self.assertEqual(stored["sha256"], sha(self.NEW))
            self.assertNotEqual(stored["sha256"], sha(self.OLD[:600] + self.NEW[600:]))
        with tempfile.TemporaryDirectory() as root:
            first, kept = self.scenario(root, ('"v1"', self.OLD))
            again, kept2 = self.scenario(root, ('"v1"', self.OLD))
            self.assertEqual((first["state"], kept["sha256"]), ("resumed", sha(self.OLD)))
            self.assertEqual((kept2["sha256"], kept2["written"]), (kept["sha256"], False))
            self.assertEqual(os.listdir(Path(root, "store")), [sha(self.OLD)])


if __name__ == "__main__":
    unittest.main()
