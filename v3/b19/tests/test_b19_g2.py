"""B19 group 2 (procurement instances): A, B and A-prime runs on synthetic portal probes, exports, chains and files."""
from v3.b19 import fixtures as F
from v3.b19 import instances as I
from v3.b19.common import Ledger, digest
from v3.b19.tests.base import B19Case

D06 = "d7d6ff9ea16c61c015cc715620f450b1cfc81c5dda3a241d995de9bda441e0a2"
D07 = "819369e21317281ecf2d0a3c76849fce628b3e2d4a7c5f20de8b5050d823fff9"
D08 = "82415bb20666525d235b86785c2e908bdba61583997f766e18903055d099aa23"
D09 = "83999ed1c19dd33b967bebfba59406f53d604f3f2d0786fa82f45ca3dc494282"
D10 = "38e2aa1827c9d3969fd4c342c6ee17ddb09280cea22b02a9f31b14a5102814a6"
DG2 = "6618a7aad07dda73c088fbb3e9725b515c8fc0dab3caae96fd883f2e6fb809f0"
SEARCH_ALIASES = {"WBSED": "AUTH-WBSEDCL", "WBSMB": "ISS-SYN-WBSMB"}
RAMPURHAT_PDF_URL = "https://wbsedcl.invalid/tenders/rampurhat/nit-9.pdf"


def run_06(session_expired=False):
    return I.access_check(F.responses(session_expired), F.TERMS, F.METHOD_RESOURCES, F.METHOD_REQUESTS, F.AT)


def run_07(omit_page=None):
    return I.enumerate_offices(F.org_exports(omit_page), F.PRIOR_SNAPSHOTS)


def run_08(code_only=False):
    return I.map_chains(F.buyer_chains(), F.office_records(code_only), SEARCH_ALIASES)


def run_09(exchange=False):
    return I.trace_notice(F.KAKDWIP_PDF_URL, F.KAKDWIP_PDF, F.kakdwip_text(exchange), F.KAKDWIP_CHAIN, F.DESTINATION)


def run_10(gem_link=False):
    return I.classify_channels(F.channel_docs(gem_link))


def run_g2(extra_mover=False):
    return I.instance_report(F.responses(), F.host_sightings(extra_mover), F.MIGRATION_NOTICES)


class TestB19_06(B19Case):
    """B19.06 A JavaScript shell or a 200 session-expired page never counts as a tender list; methods are recorded."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual({k: (v["state"], v["success"]) for k, v in out["probes"].items()},
                         {"wbtenders-active": ("tender-list", True), "wbtenders-closed-search": ("empty-result", True),
                          "wbsdc-active": ("js-shell", False)})
        self.assertEqual(out["probes"]["wbtenders-active"]["refs"], [F.KAKDWIP_ID, F.NSTIAM_ID, F.TRAINING_B_ID])
        self.assertEqual({k: (v["status"], v["reason"]) for k, v in out["methods"].items()},
                         {"listing": ("allow", "granted"), "detail": ("allow", "granted"),
                          "retrieve": ("deny", "prohibited")})
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(session_expired=True)
        active = out["probes"]["wbtenders-active"]
        self.assertEqual((active["status"], active["state"], active["success"], active["refs"]),
                         (200, "session-error", False, []))
        self.assertEqual({k: v for k, v in out["probes"].items() if k != "wbtenders-active"},
                         {k: v for k, v in original["probes"].items() if k != "wbtenders-active"})
        self.assertEqual(out["methods"], original["methods"])

    def test_a_replay(self):
        again = self.assert_replay("b19-06", run_06, D06)
        self.assertTrue(again["probes"]["wbtenders-active"]["success"])


class TestB19_07(B19Case):
    """B19.07 A snapshot is promoted only when pages and ranges reach the visible total; otherwise the prior stays."""

    def test_a_original(self):
        out = run_07()
        w = out["WBSEDCL"]
        self.assertEqual((w["state"], w["promoted"], w["total"], w["captured"], w["pages_declared"]),
                         ("verified", True, 27, 27, 3))
        self.assertEqual((w["current"]["dated"], w["current"]["count"]), (F.OBSERVED_ON, 27))
        self.assertEqual(w["diff"], {"added": ["WBSEDCL||Distribution||Office 27"], "removed": []})
        self.assertEqual((out["IRRIGATION"]["state"], out["IRRIGATION"]["total"]), ("verified", 12))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(omit_page=2)
        w = out["WBSEDCL"]
        self.assertEqual((w["state"], w["promoted"], w["captured"], w["missing_pages"], w["missing_ranges"]),
                         ("unverified", False, 17, [2], [[11, 20]]))
        self.assertEqual(w["current"], {"dated": "2026-11-01", "offices": F.WBSEDCL_OFFICES[:26], "count": 26,
                                        "state": "prior-retained"})
        self.assertIsNone(w["diff"])
        self.assertEqual(out["IRRIGATION"], original["IRRIGATION"])

    def test_a_replay(self):
        again = self.assert_replay("b19-07", run_07, D07)
        self.assertTrue(again["WBSEDCL"]["promoted"])


class TestB19_08(B19Case):
    """B19.08 Full buyer paths map through cited office records; WBSMB and WBSED never supply a parent alone."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["units"], {F.IRRIGATION: ["Kangsabati Circle"],
                                        "AUTH-WBSEDCL": ["Kakdwip Division", "Rampurhat Division"]})
        self.assertEqual(out["unmatched"], [{"chain": F.NSTIAM_CHAIN, "reason": "no-cited-office-record"},
                                            {"chain": F.TRAINING_B_CHAIN, "reason": "no-cited-office-record"}])
        nst = out["chains"][F.NSTIAM_CHAIN]
        self.assertEqual((nst["authority"], nst["unit"], nst["alias"]),
                         (None, "NSTIAM", {"code": "WBSMB", "search_hint": "ISS-SYN-WBSMB"}))
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(code_only=True)
        ram = out["chains"][F.RAMPURHAT_CHAIN]
        self.assertEqual((ram["state"], ram["authority"], ram["reason"], ram["alias"]["search_hint"]),
                         ("unmatched", None, "short-code-only", "AUTH-WBSEDCL"))
        self.assertEqual(out["units"]["AUTH-WBSEDCL"], ["Kakdwip Division"])
        self.assertEqual({k: v for k, v in out["chains"].items() if k != F.RAMPURHAT_CHAIN},
                         {k: v for k, v in original["chains"].items() if k != F.RAMPURHAT_CHAIN})

    def test_a_replay(self):
        again = self.assert_replay("b19-08", run_08, D08)
        self.assertEqual(len(again["unmatched"]), 2)


class TestB19_09(B19Case):
    """B19.09 Division NIT keeps its own PDF hash, memo, NIT and one full GePNIC ID; a swapped memo/NIT pair is held."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["pdf"], {"url": F.KAKDWIP_PDF_URL, "sha256": F.pdf_sha()})
        self.assertEqual((out["memo"], out["nit"]), (F.KAKDWIP_MEMO, F.KAKDWIP_NIT))
        self.assertTrue(out["memo"].endswith("/1780") and out["nit"].endswith("/14"))
        self.assertEqual(out["destination"], {"system": "GePNIC", "host": "wbtenders.invalid"})
        self.assertEqual(out["tender_id"], F.KAKDWIP_ID)
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        register = I.TraceRegister(self.tmpdir() / "traces.jsonl")
        self.assertEqual(register.record(F.KAKDWIP_PDF_URL, F.KAKDWIP_PDF, F.kakdwip_text(), F.KAKDWIP_CHAIN,
                                         F.DESTINATION)["outcome"], "written")
        sibling = register.record(RAMPURHAT_PDF_URL, F.KAKDWIP_PDF, F.RAMPURHAT_TEXT, F.RAMPURHAT_CHAIN,
                                  F.DESTINATION)["trace"]
        before = register.ledger.bytes()
        out = register.record(F.KAKDWIP_PDF_URL, F.KAKDWIP_PDF, F.kakdwip_text(exchange=True), F.KAKDWIP_CHAIN,
                              F.DESTINATION)
        self.assertEqual((out["outcome"], out["reason"]), ("held", "memo-nit-exchanged"))
        self.assertEqual((out["detail"]["memo"], out["detail"]["nit"]), (F.KAKDWIP_NIT, F.KAKDWIP_MEMO))
        self.assertEqual(register.ledger.bytes(), before)
        self.assertEqual(register.get(F.KAKDWIP_PDF_URL), run_09())
        self.assertEqual(register.get(RAMPURHAT_PDF_URL), sibling)
        self.assertEqual(sibling["tender_id"], "2026_WBSED_1029020_1")

    def test_a_replay(self):
        again = self.assert_replay("b19-09", run_09, D09)
        register = I.TraceRegister(self.tmpdir() / "traces.jsonl")
        args = (F.KAKDWIP_PDF_URL, F.KAKDWIP_PDF, F.kakdwip_text(), F.KAKDWIP_CHAIN, F.DESTINATION)
        self.assertEqual([register.record(*args)["outcome"], register.record(*args)["outcome"]],
                         ["written", "duplicate"])
        self.assertEqual(len(register.ledger.rows()), 1)
        self.assertEqual(again["tender_id"], F.KAKDWIP_ID)


class TestB19_10(B19Case):
    """B19.10 GeM, central, state, own-site and manual channels each need a clause; a website link proves nothing."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual({b: sorted(v["channels"]) for b, v in out.items()},
                         {"AUTH-SYN-CPSU": ["central"], "AUTH-SYN-HOSP": ["manual", "own-site"],
                          "AUTH-WBSEDCL": ["gem", "state-eproc"]})
        self.assertEqual([(c["role"], c["doc"]) for c in out["AUTH-WBSEDCL"]["channels"]["gem"]],
                         [("submission", "wbsedcl-gem-bid"), ("award", "wbsedcl-award")])
        self.assertIn(F.GEM_NO, out["AUTH-WBSEDCL"]["channels"]["gem"][1]["clause"])
        self.assertEqual([v["links_only"] for v in out.values()], [[], [], []])
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(gem_link=True)
        hosp = out["AUTH-SYN-HOSP"]
        self.assertNotIn("gem", hosp["channels"])
        self.assertEqual(hosp["channels"], original["AUTH-SYN-HOSP"]["channels"])
        self.assertEqual(hosp["links_only"], [{"doc": "hospital-quotation", "channel": "gem",
                                               "href": "https://gem.invalid/"}])
        self.assertEqual({k: v for k, v in out.items() if k != "AUTH-SYN-HOSP"},
                         {k: v for k, v in original.items() if k != "AUTH-SYN-HOSP"})

    def test_a_replay(self):
        again = self.assert_replay("b19-10", run_10, D10)
        self.assertEqual(again["AUTH-SYN-HOSP"]["links_only"], [])


class TestGroupB19_2(B19Case):
    """B19-2 Each host is tested on its own; only the authority named in a dated notice moves; replay is unchanged."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual({h: v["state"] for h, v in out["hosts"].items()},
                         {"wbtenders.invalid": "verified", "wbsdc-eproc.invalid": "unverified"})
        self.assertEqual(out["hosts"]["wbsdc-eproc.invalid"]["probes"], {"wbsdc-active": "js-shell"})
        self.assertEqual(out["moves"], [{"authority": "AUTH-WBSEDCL", "from": "wbtenders.invalid",
                                         "to": "wbsdc-eproc.invalid", "notice": "SYN-IT-TRANSITION-2026-03",
                                         "effective": "2026-12-01"}])
        self.assertEqual(out["unverified_moves"], [])
        inferred = run_g2(extra_mover=True)
        self.assertEqual(inferred["moves"], out["moves"])
        self.assertEqual(inferred["unverified_moves"], [{"authority": F.IRRIGATION,
                                                         "hosts": ["wbsdc-eproc.invalid", "wbtenders.invalid"],
                                                         "reason": "co-listed-without-dated-notice"}])
        self.assertEqual(digest(out), DG2)
        ledger = Ledger(self.tmpdir() / "g2.jsonl")
        self.assertEqual(ledger.put("b19-g2", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b19-g2", run_g2()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
