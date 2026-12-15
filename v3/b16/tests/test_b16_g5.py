"""B16 group 5 (Maharashtra omissions): A, B and A-prime runs on synthetic coverage, pages, links, files and gaps."""
import tempfile

from v3.b16 import fixtures as F
from v3.b16 import offices as OF
from v3.b16 import omissions as O
from v3.b16.common import digest, fold
from v3.b16.tests.base import B16Case

D21 = "7612992e96c05d6e1bb6156967060d548d65dff9cbe269e0de7cd27a72b84d8e"
D22 = "c55982fc907e053e1aad63e9d6656a061661d5ef722e791081d11d1488e525dd"
D23 = "2f580805dad2245ba372b32ecac973a01d0d80f8bcd87eee78b06eb318d44fa0"
D24 = "8139161036249f9f1f85a435298f6c7c7f630bf951baba88dcdc3fedf5a63a90"
D25 = "9041f365ec524fd12d51a7e264534f656b3aedb62a120bfea187c928e3a1632a"
DG5 = "e54b9d85117006561d81055cef37c6db079b1cbe29f7b2cd763d16a65fcbd7e2"
TODAY = "2026-12-14"
OWNER = "data-owner role"
TOURISM = "पर्यटन विभाग"
ICT_PDF = "https://mahatenders.invalid/files/ict08/tender.pdf"
ICT_CORR = "https://mahatenders.invalid/files/ict08/corrigendum_1.pdf"


def heading_texts():
    return [h["mr"] for h in OF.read_headings(F.directory_html(), F.SEARCH_LABELS)["headings"]]


def run_21(drop=None):
    return O.coverage(heading_texts(), F.coverage_checks(drop), F.ROUTES, F.EVENTS)


def run_22(insert_beed_ashti=False):
    return O.reconcile_pages(F.municipal_pages(insert_beed_ashti))


def run_23(yavtmal=False):
    return O.check_rural_links(F.rural_links(yavtmal), F.local_registers()["districts"]["rows"], F.LOWER_TIER)


def run_24(replaced=False):
    with tempfile.TemporaryDirectory() as tmp:
        history = O.NoticeHistory(tmp, F.PERMITTED_HOSTS)
        out = {"pass1": history.observe(F.notice_files()), "pass2": history.observe(F.notice_files(replaced))}
        out["queue"] = history.queue()
        out["alerts_before_review"] = len(history.alerts.rows())
        if replaced:
            out["confirm"] = history.confirm("N-ICT-08", ICT_PDF, 2, "reviewer role")
            out["pass3"] = history.observe(F.notice_files(replaced))
            before = history.alerts.bytes()
            out["confirm_again"] = history.confirm("N-ICT-08", ICT_PDF, 2, "reviewer role")
            out["alerts_unchanged"] = history.alerts.bytes() == before
        out["alerts"] = [r["key"] for r in history.alerts.rows()]
        out["versions"] = [r["record"] for r in history.versions.rows()]
        return out


def base_items():
    return [{"id": "EX-PORTAL-ORGLIST", "kind": "portal-register", "owner": OWNER, "evidence": "MH08"},
            {"id": "EX-ROUTE-MYBMC", "kind": "blocked-route", "owner": OWNER, "evidence": "MH09"},
            {"id": "EX-COUNT-RURAL", "kind": "local-count", "owner": OWNER, "evidence": "MH03-MH05"},
            {"id": "EX-COUNT-CORPORATIONS", "kind": "local-count", "owner": OWNER, "evidence": "MH03-MH05"}]


def run_25(resolve_portal=False):
    register = O.exceptions(base_items(), TODAY)
    if resolve_portal:
        register = O.resolve(register, "EX-PORTAL-ORGLIST", "SYN-OBS-ORGLIST-LISTED")
    return {"register": register, "claim": O.completeness_claim(register)}


def run_g5():
    registers = OF.compare_registers(F.local_registers(), F.overview())
    pages = O.reconcile_pages(F.municipal_pages())
    rural = O.check_rural_links(F.rural_links(), F.local_registers()["districts"]["rows"], F.LOWER_TIER)
    items = O.local_count_items(registers, pages, rural, OWNER, "MH03-MH06")
    register = O.exceptions(base_items()[:2] + items, TODAY)
    municipal = O.completeness_claim(register, scope="municipal", kinds=("local-count",))
    for item_id in ("EX-PORTAL-ORGLIST", "EX-ROUTE-MYBMC", "EX-COUNT-CORPORATIONS"):
        register = O.resolve(register, item_id, "SYN-RESOLVED-" + item_id)
    return {"items": [i["id"] for i in register["items"]], "municipal_first": municipal,
            "statewide_after": O.completeness_claim(register),
            "municipal_after": O.completeness_claim(register, scope="municipal", kinds=("local-count",))}


class TestB16_21(B16Case):
    """B16.21 All 46 headings stay in the coverage table, with explicit states for unobserved routes."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["count"], 46)
        self.assertEqual(out["unobserved_headings"], [])
        flagged = {r["heading"]: r["flags"] for r in out["rows"] if r["flags"]}
        self.assertEqual(flagged, {"मराठी भाषा विभाग": ["inactive"], "बंदरे विकास विभाग": ["unresolved"],
                                   "नागरी हवाई वाहतूक विभाग": ["inaccessible"]})
        tourism = next(r for r in out["rows"] if r["heading"] == TOURISM)
        self.assertEqual(tourism["routes"]["department-site"],
                         {"invitation": "unobserved", "corrigendum": "unobserved", "cancellation": "unobserved"})
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop=TOURISM)
        self.assertEqual(out["count"], 46)
        self.assertEqual(out["unobserved_headings"], [TOURISM])
        tourism = next(r for r in out["rows"] if r["heading"] == TOURISM)
        self.assertEqual({s for route in tourism["routes"].values() for s in route.values()}, {"unobserved"})
        self.assertEqual([r for r in out["rows"] if r["heading"] != TOURISM],
                         [r for r in original["rows"] if r["heading"] != TOURISM])
        stray = F.coverage_checks() + [{"heading": "अज्ञात", "route": "mahatenders", "event": "invitation",
                                        "state": "observed"}]
        self.assertEqual(self.rejected(O.coverage, heading_texts(), stray, F.ROUTES, F.EVENTS).reason,
                         "check-without-heading")

    def test_a_replay(self):
        again = self.assert_replay("b16-21", run_21, D21)
        self.assertEqual(again["count"], 46)


class TestB16_22(B16Case):
    """B16.22 395 rows reconcile across eight pages; Ashti in Wardha stays distinct from Ashti in Beed."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["pages"], out["rows"], out["stated"], out["distinct"]), (8, 395, [395], 395))
        self.assertEqual((out["state"], out["repeated"], out["shared_names"]), ("reconciled", [], {}))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        out = run_22(insert_beed_ashti=True)
        self.assertEqual((out["pages"], out["rows"], out["distinct"], out["state"]), (8, 396, 396, "reconciled"))
        self.assertEqual(out["shared_names"], {"ashti": ["Beed", "Wardha"]})
        before = {(r["district"], r["name"], r["class"]) for p in F.municipal_pages() for r in p["rows"]}
        after = {(r["district"], r["name"], r["class"]) for p in F.municipal_pages(True) for r in p["rows"]}
        self.assertEqual(after - before, {("Beed", "Ashti", "Nagar Panchayat")})
        self.assertLess(len({fold(r[1]) for r in after}), out["distinct"])
        shifted = F.municipal_pages()
        shifted[1]["rows"].insert(0, dict(shifted[0]["rows"][-1]))
        self.assertEqual(O.reconcile_pages(shifted)["problems"], ["stated-total", "repeated-rows"])

    def test_a_replay(self):
        again = self.assert_replay("b16-22", run_22, D22)
        self.assertEqual(again["rows"], 395)


class TestB16_23(B16Case):
    """B16.23 The Yavtmal label is verified against its destination; missing lower-tier lists stay unresolved."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["verdicts"], {"verified": 34})
        self.assertEqual(out["aliases"], {})
        self.assertEqual(out["unresolved_lower_tier"], 65)
        self.assertEqual(out["lower_tier"]["Gadchiroli"], {"panchayat_samiti": "unresolved", "villages": "unresolved"})
        self.assertEqual(out["lower_tier"]["Pune"], {"panchayat_samiti": "present", "villages": "present"})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(yavtmal=True)
        self.assertEqual(out["verdicts"], {"verified": 33, "verified-alias": 1})
        self.assertEqual(out["aliases"], {"Yavatmal": ["Yavtmal"]})
        self.assertEqual(out["links"]["Yavatmal"]["destination"]["district_code"], "SYN-D-36")
        self.assertEqual({k: v for k, v in out["links"].items() if k != "Yavatmal"},
                         {k: v for k, v in original["links"].items() if k != "Yavatmal"})
        self.assertEqual(out["lower_tier"], original["lower_tier"])
        wrong = F.rural_links()
        wrong[-1]["label"] = "Wardha Zilla Parishad"
        self.assertEqual(O.check_rural_links(wrong, F.local_registers()["districts"]["rows"],
                                             F.LOWER_TIER)["links"]["Yavatmal"]["verdict"], "mismatch")
        unrelated = F.rural_links()
        unrelated[-1]["label"] = "Totally Unrelated Zilla Parishad"
        loose = O.check_rural_links(unrelated, F.local_registers()["districts"]["rows"], F.LOWER_TIER)
        self.assertEqual((loose["links"]["Yavatmal"]["verdict"], loose["aliases"]), ("label-unmatched-review", {}))

    def test_a_replay(self):
        again = self.assert_replay("b16-23", run_23, D23)
        self.assertEqual(again["unresolved_lower_tier"], 65)


class TestB16_24(B16Case):
    """B16.24 A second pass adds no alerts; a replaced file at the same URL becomes a reviewable version alerted once."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((len(out["pass1"]["new"]), out["pass1"]["alerts"]), (3, 3))
        self.assertEqual(out["pass1"]["skipped"], [{"url": "https://unlicensed-mirror.invalid/copy.pdf",
                                                    "reason": "not-permitted"}])
        self.assertEqual((out["pass2"]["new"], out["pass2"]["revised"], out["pass2"]["alerts"]), ([], [], 0))
        self.assertEqual(len(out["pass2"]["unchanged"]), 3)
        self.assertEqual((len(out["alerts"]), out["queue"]), (3, []))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(replaced=True)
        self.assertEqual(out["pass2"]["revised"], [{"url": ICT_PDF, "version": 2, "state": "pending-review"}])
        self.assertEqual(out["queue"], [{"notice": "N-ICT-08", "url": ICT_PDF, "version": 2}])
        self.assertEqual(out["alerts_before_review"], 3)
        self.assertEqual((out["confirm"], out["confirm_again"], out["alerts_unchanged"]),
                         ("written", "duplicate", True))
        self.assertEqual((out["pass3"]["revised"], out["pass3"]["alerts"]), ([], 0))
        self.assertEqual(out["alerts"], original["alerts"] + ["revision|N-ICT-08|%s|v2" % ICT_PDF])
        self.assertEqual([v for v in out["versions"] if v["url"] == ICT_CORR],
                         [v for v in original["versions"] if v["url"] == ICT_CORR])

    def test_a_replay(self):
        again = self.assert_replay("b16-24", run_24, D24)
        self.assertEqual(len(again["alerts"]), 3)


class TestB16_25(B16Case):
    """B16.25 The statewide completeness claim is withheld while a portal, route or local count gap stays open."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["claim"], {"scope": "statewide", "claim": "withheld",
                                        "blocking": ["blocked-route", "local-count", "portal-register"],
                                        "open": ["EX-COUNT-CORPORATIONS", "EX-COUNT-RURAL", "EX-PORTAL-ORGLIST",
                                                 "EX-ROUTE-MYBMC"]})
        self.assertEqual({i["retest"] for i in out["register"]["items"]}, {"2026-12-28"})
        self.assertEqual({i["owner"] for i in out["register"]["items"]}, {OWNER})
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(resolve_portal=True)
        portal = next(i for i in out["register"]["items"] if i["id"] == "EX-PORTAL-ORGLIST")
        self.assertEqual((portal["open"], portal["resolution"]), (False, "SYN-OBS-ORGLIST-LISTED"))
        self.assertEqual(out["claim"]["claim"], "withheld")
        self.assertEqual(out["claim"]["blocking"], ["blocked-route", "local-count"])
        self.assertEqual([i for i in out["register"]["items"] if i["id"] != "EX-PORTAL-ORGLIST"],
                         [i for i in original["register"]["items"] if i["id"] != "EX-PORTAL-ORGLIST"])
        register = out["register"]
        for item_id in ("EX-ROUTE-MYBMC", "EX-COUNT-CORPORATIONS"):
            register = O.resolve(register, item_id, "SYN-RESOLVED")
        self.assertEqual(O.completeness_claim(register)["blocking"], ["local-count"])
        self.assertEqual(O.completeness_claim(O.resolve(register, "EX-COUNT-RURAL", "SYN-RESOLVED"))["claim"],
                         "allowed")
        unowned = base_items()
        unowned[0]["owner"] = None
        self.assertEqual(self.rejected(O.exceptions, unowned, TODAY).reason, "exception-incomplete")
        self.assertEqual(self.rejected(O.resolve, out["register"], "EX-COUNT-RURAL", None).reason,
                         "resolution-without-evidence")

    def test_a_replay(self):
        again = self.assert_replay("b16-25", run_25, D25)
        self.assertEqual(again["claim"]["claim"], "withheld")


class TestGroupB16_5(B16Case):
    """B16-5 Unresolved local totals keep blanket municipal coverage withheld after other gaps close."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["items"], ["EX-COUNT-CORPORATIONS", "EX-COUNT-LOWER-TIER", "EX-COUNT-RURAL",
                                        "EX-PORTAL-ORGLIST", "EX-ROUTE-MYBMC"])
        self.assertEqual(out["municipal_first"]["claim"], "withheld")
        self.assertEqual(out["statewide_after"], {"scope": "statewide", "claim": "withheld", "blocking": ["local-count"],
                                                  "open": ["EX-COUNT-LOWER-TIER", "EX-COUNT-RURAL"]})
        self.assertEqual(out["municipal_after"]["open"], ["EX-COUNT-LOWER-TIER", "EX-COUNT-RURAL"])
        self.assert_replay("b16-g5", run_g5, DG5)
