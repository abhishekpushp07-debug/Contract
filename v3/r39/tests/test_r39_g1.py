"""R39 group 1 (report form): A, B and A-prime runs on a synthetic search shell and intake store."""
import os
import re
import tempfile
import unittest

from v3.r39 import fixtures as F
from v3.r39 import intake as I
from v3.r39.core import Clock, PrivateRecord, Rejected, digest


def minutes(n, hour=10):
    return [f"2026-12-14T{hour + (m // 60):02d}:{m % 60:02d}:00Z" for m in range(n)]


def store(seed=39, token=None, **kw):
    return I.CaseStore(Clock(*minutes(30)), token or I.seeded_tokens(seed), **kw)


class TestR39_01(unittest.TestCase):
    """R39.01 The report action sits in the shared search shell, so an empty search still shows it."""

    def test_a_original(self):
        view = I.shell({"total": 2, "query": "Saharsa"})
        self.assertEqual(view["body"], {"kind": "results", "items": 2})
        self.assertEqual(view["toolbar"], ["watches", "sort", "layout", "report_missing"])
        self.assertIn("report_missing", I.visible_actions(view))
        self.assertEqual(I.REPORT_ACTION["label"], "Report missing tender or department")

    def test_b_changed(self):
        listed = I.shell({"total": 2, "query": "Saharsa"})
        empty = I.shell({"total": 0, "query": "zzqx no such department"})
        self.assertEqual(empty["body"], {"kind": "empty", "actions": ["clear_filters", "check_coverage"]})
        self.assertEqual(I.visible_actions(empty).count("report_missing"), 1)
        self.assertEqual(empty["toolbar"], listed["toolbar"])  # same shell for list and empty state
        self.assertEqual(empty["query"], "zzqx no such department")  # the search is kept, not cleared
        failed = I.shell({"total": 0, "failed": True, "query": "x"})
        self.assertIn("report_missing", I.visible_actions(failed))
        self.assertEqual(failed["body"]["actions"], ["retry"])
        self.assertEqual(I.shell({"total": 2, "query": "Saharsa"}), listed)  # sibling list view unchanged

    def test_a_replay(self):
        first = digest(I.shell({"total": 2, "query": "Saharsa"}))
        I.shell({"total": 0, "query": "zzqx no such department"})
        again = I.shell({"total": 2, "query": "Saharsa"})
        self.assertEqual(digest(again), first)
        self.assertEqual(I.visible_actions(again).count("report_missing"), 1)

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r39.site import observe
        seen = observe()
        self.assertEqual(seen["Saharsa"]["heading"], "1 tender")
        empty = seen["zzqx no such department"]
        self.assertEqual((empty["heading"], empty["empty"]), ("0 tenders", ["No matches in this archive"]))
        self.assertIn("Clear search and filters", empty["actions"])
        # Recorded product gap (pre-R06 hold): the served shell has no report action in either state.
        self.assertEqual((seen["Saharsa"]["report"], empty["report"]), ([], []))


class TestR39_02(unittest.TestCase):
    """R39.02 A trimmed department name alone is a valid report; the schema has no credential fields."""

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form(department="  Example Water Resources Department  ",
                                    url="https://water.bihar-example.invalid/tenders/"))
        case = s.cases[got["reference"]]
        self.assertEqual(case["report"]["department"], "Example Water Resources Department")
        self.assertEqual(case["report"]["url"], {"text": "https://water.bihar-example.invalid/tenders/",
                                                 "verified": False})
        with self.assertRaises(Rejected) as login:
            s.submit("S1", F.form(password="synthetic-not-a-secret", username="synthetic-user"))
        self.assertEqual(login.exception.detail["errors"], {"password": "credential_field",
                                                            "username": "credential_field"})
        self.assertNotIn("synthetic-not-a-secret", s.log.text() + str(login.exception.detail))
        self.assertEqual(len(s.cases), 1)

    def test_b_changed(self):
        s = store()
        first = s.submit("S1", F.form(url="https://water.bihar-example.invalid/tenders/"))
        before = digest(s.cases[first["reference"]])
        got = s.submit("S2", {"department": " Example Rural Roads Department "})
        self.assertEqual(got["status"], "received")
        report = s.cases[got["reference"]]["report"]
        self.assertEqual((report["department"], report["url"], report["reference"]),
                         ("Example Rural Roads Department", None, None))
        self.assertEqual(digest(s.cases[first["reference"]]), before)  # sibling case untouched
        self.assertEqual(s.queue, [first["reference"], got["reference"]])
        with self.assertRaises(Rejected) as nothing:
            s.submit("S3", {"state": "Bihar"})
        self.assertEqual(nothing.exception.detail["errors"], {"department": "department_or_reference_required"})

    def test_a_replay(self):
        s1, s2 = store(), store()
        a = s1.submit("S1", F.form(url="https://water.bihar-example.invalid/tenders/"))
        s2.submit("S1", F.form(url="https://water.bihar-example.invalid/tenders/"))
        self.assertEqual(digest(s2.snapshot()), digest(s1.snapshot()))
        again = s1.submit("S1", F.form(url="https://water.bihar-example.invalid/tenders/"))
        self.assertEqual((again["reference"], again["status"], len(s1.cases), len(s1.queue)),
                         (a["reference"], "already_received", 1, 1))


class TestR39_03(unittest.TestCase):
    """R39.03 A reference or official page is stored as unverified text and never reaches acquisition."""

    def run_ref(self, s, **extra):
        return s.submit("S1", {"reference": "WRD/SAH/15/2026-27", **extra})

    def test_a_original(self):
        s = store(acquisition=[])
        got = self.run_ref(s)
        case = s.cases[got["reference"]]
        self.assertEqual(case["report"]["reference"], {"text": "WRD/SAH/15/2026-27", "verified": False})
        self.assertIsNone(case["report"]["url"])
        self.assertEqual((s.queue, s.acquisition), ([got["reference"]], []))

    def test_b_changed(self):
        import socket
        import urllib.request
        from unittest import mock
        s = store(acquisition=[])
        sibling = s.submit("S9", F.form())
        before = digest(s.cases[sibling["reference"]])
        no_net = AssertionError("network used")
        with mock.patch.object(socket.socket, "connect", side_effect=no_net) as net, \
                mock.patch.object(socket, "getaddrinfo", side_effect=no_net) as dns, \
                mock.patch.object(socket, "create_connection", side_effect=no_net) as conn, \
                mock.patch.object(urllib.request, "urlopen", side_effect=no_net) as fetch:
            got = self.run_ref(s, url="https://water.bihar-example.invalid/tenders/notice-15")
        self.assertEqual((net.call_count, dns.call_count, conn.call_count, fetch.call_count), (0, 0, 0, 0))
        report = s.cases[got["reference"]]["report"]
        self.assertEqual(report["url"], {"text": "https://water.bihar-example.invalid/tenders/notice-15",
                                         "verified": False})
        self.assertEqual(report["reference"]["verified"], False)
        self.assertEqual(s.acquisition, [])  # nothing queued for retrieval
        self.assertEqual(s.queue, [sibling["reference"], got["reference"]])
        self.assertEqual(digest(s.cases[sibling["reference"]]), before)

    def test_a_replay(self):
        first = store(acquisition=[])
        self.run_ref(first)
        again = store(acquisition=[])
        self.run_ref(again)
        self.assertEqual(digest(again.snapshot()), digest(first.snapshot()))
        self.assertEqual(self.run_ref(again)["status"], "already_received")
        self.assertEqual((len(again.cases), again.acquisition), (1, []))


class TestR39_04(unittest.TestCase):
    """R39.04 State and district are separately nullable; a state alone still narrows the candidates."""

    def test_a_original(self):
        s = store()
        got = s.submit("S1", F.form())
        report = s.cases[got["reference"]]["report"]
        self.assertEqual((report["state"], report["district"]), ("Bihar", "Saharsa"))
        self.assertEqual(I.narrow(F.authorities(), report["state"], report["district"]),
                         ["auth-bihar-water", "auth-bihar-buildings"])

    def test_b_changed(self):
        s = store()
        sibling = s.submit("S1", F.form())
        before = digest(s.cases[sibling["reference"]])
        got = s.submit("S2", F.form(district=None, department="Example Rural Roads Department"))
        report = s.cases[got["reference"]]["report"]
        self.assertEqual((report["state"], report["district"]), ("Bihar", None))
        self.assertEqual(I.narrow(F.authorities(), report["state"], report["district"]),
                         ["auth-bihar-water", "auth-bihar-buildings", "auth-bihar-roads"])
        self.assertNotIn("auth-up-irrigation", I.narrow(F.authorities(), "Bihar", None))
        self.assertEqual(len(I.narrow(F.authorities(), None, None)), 4)
        self.assertEqual(digest(s.cases[sibling["reference"]]), before)

    def test_a_replay(self):
        first = I.narrow(F.authorities(), "Bihar", "Saharsa")
        I.narrow(F.authorities(), "Bihar", None)
        self.assertEqual(I.narrow(F.authorities(), "Bihar", "Saharsa"), first)
        s1, s2 = store(), store()
        s1.submit("S1", F.form())
        s2.submit("S1", F.form())
        self.assertEqual(digest(s1.snapshot()), digest(s2.snapshot()))


class TestR39_05(unittest.TestCase):
    """R39.05 References are opaque, unique (retry on collision) and hold no reporter details."""

    def test_a_original(self):
        s = store()
        a = s.submit("session-alpha", F.form())
        b = s.submit("session-beta", {"department": "Example Rural Roads Department", "state": "Bihar"})
        self.assertNotEqual(a["reference"], b["reference"])
        for ref in (a["reference"], b["reference"]):
            self.assertRegex(ref, r"^CASE-[0-9a-z]{16}$")
            self.assertNotRegex(ref.lower(), r"water|roads|bihar|alpha|beta|session")
            self.assertNotIn("session", digest(s.cases[ref]) + str(s.cases[ref]))
        self.assertEqual(s.owners, {a["reference"]: "session-alpha", b["reference"]: "session-beta"})

    def test_b_changed(self):
        values = iter([7 ** 20, 7 ** 20, 11 ** 20])
        s = store(token=lambda: next(values))
        a = s.submit("session-alpha", F.form())
        before = digest(s.cases[a["reference"]])
        b = s.submit("session-beta", {"department": "Example Rural Roads Department"})
        self.assertNotEqual(a["reference"], b["reference"])
        self.assertEqual(s.collisions, 1)
        self.assertEqual(digest(s.cases[a["reference"]]), before)
        self.assertEqual(s.owners[a["reference"]], "session-alpha")
        stuck = store(token=lambda: 5 ** 30)
        stuck.submit("session-alpha", F.form())
        with self.assertRaises(Rejected) as full:
            stuck.submit("session-beta", {"department": "Example Rural Roads Department"})
        self.assertEqual((full.exception.reason, len(stuck.cases), stuck.collisions), ("reference_exhausted", 1, 3))

    def test_a_replay(self):
        def run():
            s = store()
            s.submit("session-alpha", F.form())
            s.submit("session-beta", {"department": "Example Rural Roads Department"})
            return s
        first, again = run(), run()
        self.assertEqual(sorted(again.cases), sorted(first.cases))
        self.assertEqual(digest(again.snapshot()), digest(first.snapshot()))
        self.assertEqual(len(again.cases), 2)


class TestGroupR39_1(unittest.TestCase):
    """R39-1 From an empty search, a contractor reports a missing department with no login details."""

    def scenario(self, root):
        view = I.shell({"total": 0, "query": "Example Rural Roads"})
        self.assertIn("report_missing", I.visible_actions(view))
        s = store()
        refused = None
        try:
            s.submit("contractor-1", {"department": "Example Rural Roads Department", "state": "Bihar",
                                      "login_id": "synthetic-id", "password": "synthetic-not-a-secret"})
        except Rejected as exc:
            refused = exc.detail["errors"]
        got = s.submit("contractor-1", {"department": "Example Rural Roads Department", "state": "Bihar"})
        case = s.open_case("contractor-1", got["reference"])
        result = {"action": I.REPORT_ACTION["id"], "refused": refused, "status": got["status"],
                  "reference_shape": bool(re.fullmatch(r"CASE-[0-9a-z]{16}", got["reference"])),
                  "report": case["report"], "log": s.log.lines}
        rec = PrivateRecord(root)
        wrote = (rec.write("r39-1-diff", {"case": case, "queue": s.queue}),
                 rec.write("r39-1-review", {"check": "R39-1", "result": digest(result), "reviewer": "pending"}))
        return result, wrote

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            result, wrote = self.scenario(root)
            self.assertEqual(result["refused"], {"login_id": "credential_field", "password": "credential_field"})
            self.assertEqual((result["status"], result["reference_shape"]), ("received", True))
            self.assertEqual(result["report"]["url"], None)
            self.assertEqual(result["report"]["department"], "Example Rural Roads Department")
            self.assertNotIn("synthetic", " ".join(result["log"]))
            self.assertEqual(wrote, (True, True))
            again, rewrote = self.scenario(root)  # untouched replay: same digest, no new record
            self.assertEqual(digest(again), digest(result))
            self.assertEqual(rewrote, (False, False))
            self.assertEqual(PrivateRecord(root).names(), ["r39-1-diff", "r39-1-review"])


if __name__ == "__main__":
    unittest.main()
