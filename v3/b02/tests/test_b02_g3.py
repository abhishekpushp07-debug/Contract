"""B02 group 3 (listing parser): A, B and A-prime runs on synthetic NIC-style listing pages."""
from v3.b02 import fixtures as F
from v3.b02 import listing as L
from v3.b02.common import digest
from v3.b02.tests.base import B02Case

D11 = "40f006a6f5491459328b2001acdc0888d7bd695f128cd9fbf013e74ac46f98df"
D12 = "fcbef0b530e4bc62f5d9a9b760c1be44456fe9d5251325cd8bf6655527ff20b5"
D13 = "da48ecc72ca2951a860353c24a7cf4161c1fb395012d23d2f1ea6ce72baa20a7"
D14 = "055c4fb1907a08c6c2e77c217cb4cedcbac9b79683caf17302cb0896ec7efa0d"
D15 = "ce4fb8ec4994cc1af2d5cfa8153dfdfb090c53254c9d4faad334047be63d4cae"
DG3 = "ce4fb8ec4994cc1af2d5cfa8153dfdfb090c53254c9d4faad334047be63d4cae"
P = F.LISTING_PROFILE


def run_11():
    pages = {"listing": F.listing_page(), "login": F.login_page(), "shell": F.shell_page()}
    return {name: L.classify_page(200, body, P) for name, body in pages.items()}


def run_12():
    return {"mixed": L.mixed_title(F.TITLE_MIXED, "utf-8"), "broken": L.mixed_title(F.TITLE_BROKEN, "utf-8")}


def run_13(body=None):
    return L.extract_rows(body or F.listing_page())


def run_14(hrefs=None):
    rows = L.extract_rows(F.listing_page(hrefs=hrefs))
    return {r["reference"]: L.resolve_detail(r["hrefs"][0], F.PAGE_URL, P["tenant_path"]) for r in rows}


def run_15(control=None):
    filtered = [{"session": "S1", "status": 200, "body": F.empty_page()}]
    return L.zero_result(filtered, control or F.control_found(), P)


def unfiltered():
    pages = [{"session": "S1", "status": 200, "body": F.listing_page(rows=F.ROWS[:2], pager=(1, 2))},
             {"session": "S1", "status": 200, "body": F.listing_page(rows=F.ROWS[2:], pager=(2, 2))}]
    return L.zero_result(pages, F.control_found(), P)


class TestB02_11(B02Case):
    """B02.11 Login forms, empty shells and expired sessions served with 200 leave coverage unknown."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["listing"]["outcome"], out["listing"]["rows"]), ("listing", 3))
        self.assertEqual((out["login"]["outcome"], out["login"]["reason"], out["login"]["coverage"]),
                         ("inconclusive", "login-form", "unknown"))
        self.assertEqual((out["shell"]["reason"], out["shell"]["coverage"]), ("empty-shell", "unknown"))
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        expired = L.classify_page(200, F.expired_page(), P)
        self.assertEqual((expired["outcome"], expired["reason"], expired["coverage"], expired["rows"]),
                         ("inconclusive", "stale_session", "unknown", 0))
        self.assertEqual(L.classify_page(200, F.listing_page(), P), original["listing"])
        self.assertEqual(digest(run_11()), digest(original))

    def test_a_replay(self):
        again = self.assert_replay("pages-rcd", run_11, D11)
        self.assertEqual(again["listing"]["pager"], [1, 1])


class TestB02_12(B02Case):
    """B02.12 Mixed Hindi and English titles keep both scripts and the printed reference unchanged."""

    def test_a_original(self):
        out = run_12()
        mixed = out["mixed"]
        self.assertEqual(mixed["original"], F.TITLE_MIXED.decode("utf-8"))
        self.assertEqual(mixed["scripts"], ["Devanagari", "Latin"])
        self.assertEqual(mixed["references"], ["RCD/PTN/2026-27/045"])
        self.assertIn("सूची", mixed["tokens"])
        self.assertFalse(mixed["loss"])
        self.assertEqual((out["broken"]["loss"], out["broken"]["references"]), (True, ["RCD/PTN/2026-27/046"]))
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        signed = L.mixed_title(F.TITLE_MIXED_SIGN, "utf-8")
        self.assertTrue(signed["original"].endswith("045े"))
        self.assertEqual(signed["scripts"], ["Devanagari", "Latin"])
        self.assertEqual(signed["references"], ["RCD/PTN/2026-27/045"])
        self.assertEqual(signed["tokens"][-2:], ["rcd/ptn/2026-27/045", "े"])
        self.assertIn("सूची", signed["tokens"])
        self.assertEqual(L.mixed_title(F.TITLE_BROKEN, "utf-8"), original["broken"])

    def test_a_replay(self):
        again = self.assert_replay("title-045", run_12, D12)
        self.assertEqual(again["mixed"]["tokens"][-1], "rcd/ptn/2026-27/045")


class TestB02_13(B02Case):
    """B02.13 Header-mapped columns keep the reference and full wrapped title when a serial column appears."""

    def test_a_original(self):
        rows = run_13()
        self.assertEqual([r["reference"] for r in rows], ["2026_RCD_101_1", "2026_RCD_102_1", "2026_RCD_100_1"])
        self.assertEqual(rows[0]["title"], "Construction of bridge over canal at km 4 on the district road")
        self.assertEqual([r["serial"] for r in rows], [None, None, None])
        self.assertEqual(digest(rows), D13)

    def test_b_changed(self):
        original = run_13()
        changed = run_13(F.listing_page(serial=True, wrap=True))
        self.assertEqual([r["serial"] for r in changed], ["11", "12", "13"])
        keep = ("reference", "title", "closing", "hrefs")
        self.assertEqual([{k: r[k] for k in keep} for r in changed], [{k: r[k] for k in keep} for r in original])
        self.assertEqual(changed[0]["title"], "Construction of bridge over canal at km 4 on the district road")

    def test_a_replay(self):
        again = self.assert_replay("rows-rcd", run_13, D13)
        self.assertEqual(len(again), 3)


class TestB02_14(B02Case):
    """B02.14 Relative detail links resolve against the recorded tenant page or stay unresolved."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["2026_RCD_101_1"], {"status": "resolved",
                                                 "url": F.NIC + "/rcd/app?component=view&id=101"})
        self.assertEqual(out["2026_RCD_102_1"]["url"], F.NIC + "/rcd/app?component=view&id=102")
        self.assertEqual({v["status"] for v in out.values()}, {"resolved"})
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        dots = run_14({"2026_RCD_101_1": "../bsphcl/app?component=view&id=101"})
        self.assertEqual((dots["2026_RCD_101_1"]["status"], dots["2026_RCD_101_1"]["reason"]),
                         ("unresolved", "invalid_path"))
        rooted = run_14({"2026_RCD_101_1": "/bsphcl/app?component=view&id=101"})
        self.assertEqual(rooted["2026_RCD_101_1"]["reason"], "outside-tenant-path")
        self.assertNotIn("url", rooted["2026_RCD_101_1"])
        for out in (dots, rooted):
            self.assertEqual(out["2026_RCD_102_1"], original["2026_RCD_102_1"])
            self.assertEqual(out["2026_RCD_100_1"], original["2026_RCD_100_1"])

    def test_a_replay(self):
        again = self.assert_replay("links-rcd", run_14, D14)
        self.assertEqual(len(again), 3)


class TestB02_15(B02Case):
    """B02.15 Zero results need the official marker, full pagination and a passing known-record control."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out, {"claim": "zero", "count": 0, "coverage": "observed", "reasons": []})
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        sibling = unfiltered()
        out = run_15(F.control_timeout())
        self.assertEqual(out, {"claim": "unknown", "count": None, "coverage": "unknown",
                               "reasons": ["known-control:timeout"]})
        self.assertEqual(unfiltered(), sibling)
        self.assertEqual((sibling["claim"], sibling["count"]), ("rows", 3))
        # The other two legs of the Pass line, each failing alone with a passing known-record control.
        missing_page = L.zero_result([{"session": "S1", "status": 200, "body": F.empty_page(pager=(1, 2))}],
                                     F.control_found(), P)
        self.assertEqual(missing_page, {"claim": "unknown", "count": None, "coverage": "unknown",
                                        "reasons": ["pagination-incomplete"]})
        unofficial = F.empty_page().replace(b"No Tenders Found", b"Nothing to show")
        no_marker = L.zero_result([{"session": "S1", "status": 200, "body": unofficial}], F.control_found(), P)
        self.assertEqual(no_marker, {"claim": "unknown", "count": None, "coverage": "unknown",
                                     "reasons": ["page-1:empty-shell", "no-official-empty-marker"]})

    def test_a_replay(self):
        self.assert_replay("zero-rcd", run_15, D15)


def run_g3(first=None):
    pages = [{"session": "S1", "status": 200, "body": first or F.empty_page()}]
    return L.zero_result(pages, F.control_found(), P)


class TestGroupB02_3(B02Case):
    """B02-3 Login or timed-out pages served with 200 never yield a zero count."""

    def test_group(self):
        original = run_g3()
        self.assertEqual((original["claim"], original["count"]), ("zero", 0))
        self.assertEqual(digest(original), DG3)
        login = run_g3(F.login_page())
        self.assertEqual((login["claim"], login["count"]), ("unknown", None))
        self.assertIn("page-1:login-form", login["reasons"])
        expired = run_g3(F.expired_page())
        self.assertEqual(expired["reasons"], ["page-1:stale_session", "no-official-empty-marker"])
        partial = L.zero_result([{"session": "S1", "status": 200, "body": F.empty_page(pager=(1, 2))}],
                                F.control_found(), P)
        self.assertEqual(partial["reasons"], ["pagination-incomplete"])
        self.assert_replay("group-b02-3", run_g3, DG3)
