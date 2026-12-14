"""B17 group 2 (nProcure tenants): A, B and A-prime runs on synthetic bids, office pages, routes, traces and envelopes."""
from copy import deepcopy

from v3.b17 import fixtures as F
from v3.b17 import tenants as T
from v3.b17.common import Ledger, digest, host
from v3.b17.tests.base import B17Case

D06 = "c210a68a3712566f22b641da55eaa9c211b0b16c9669290ea1511f6c56e1b5d1"
D07 = "b70166e299db93c5390c56cc5a1c6f2ab740715d7529967f6b50f7d30321dc7f"
D08 = "ed92a60b3e883cb97c257f6bf5d7627779d0481da107ba768ad9d2febd181421"
D09 = "e5db011004c637beac37588c299da928d826e791b61e64e41e1e69479b56356f"
D10 = "44245ff8b1e21d7ab0e900f059cf852faeb0a76660ac4f7d5b223bd845677813"
DG2 = "bc3a7b1546cf7f988433c8ac551445cef319544b42da010d507c30c62429ec9e"
WHEN = "2026-12-10T05:00:00Z"
HOSTS = [F.GMDC_HOST, F.SMC_HOST, F.STATE_HOST]


def run_06(down=None):
    return T.inventory_hosts(F.BIDS, F.probes(down))


def run_07(drop=None, terms=None):
    return T.snapshot_offices(F.TENANTS, F.org_pages(drop), F.retrieval_log(), terms or F.org_terms(), WHEN)


def run_08(add_agent_only=False):
    return T.crosswalk(F.CROSS_DEPARTMENTS, F.CROSS_BUYERS, F.channel_routes(add_agent_only))


def run_09(swap_detail=False, down=None):
    return T.trace_all(F.TRACE_CASES, F.search_pages(swap_detail, down), F.DETAILS)


def run_10(technical_online=False):
    return T.envelope_rows(F.gmdc_fms3(technical_online))


def run_g2(down=F.GMDC_HOST):
    inventory, traces, rows = run_06(down), run_09(down=down), run_10()
    route = host(rows["rows"][0]["where"])
    return {"gmdc_route": route, "gmdc": T.qualify(route, inventory, traces),
            "surat": T.qualify(F.SMC_HOST, inventory, traces), "surat_trace": traces[F.SMC_HOST]["state"],
            "physical_rows": rows["channels"].get("physical", [])}


class TestB17_06(B17Case):
    """B17.06 Submission clauses give three full nProcure hostnames; a 503 stays an access gap with a dated retry."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual(sorted(out["hosts"]), HOSTS)
        self.assertEqual(out["hosts"][F.STATE_HOST]["bids"], ["BID-RNB-14", "BID-NWR-02"])
        self.assertEqual(out["hosts"][F.SMC_HOST]["bids"], ["BID-SMC-W3"])  # SMCTender in the clause folds to lower case
        self.assertEqual({h: (v["state"], v["next_check"]) for h, v in out["hosts"].items()},
                         {h: ("reachable", "2026-12-17") for h in HOSTS})
        self.assertEqual(out["gaps"], [])
        bad = [{"id": "BID-X", "buyer": "x", "clause": "Submit bids on the state portal."}]
        self.assertEqual(self.rejected(T.inventory_hosts, bad, F.probes()).reason, "no-submission-host")
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(down=F.SMC_HOST)
        self.assertEqual(out["hosts"][F.SMC_HOST], {"bids": ["BID-SMC-W3"], "buyers": ["Surat Municipal Corporation"],
                                                   "state": "access-gap", "http": 503, "observed": F.OBSERVED,
                                                   "next_check": "2026-12-11",
                                                   "export_request": {"state": "queued", "dated": "2026-12-10"}})
        self.assertEqual(out["gaps"], [F.SMC_HOST])
        for h in (F.STATE_HOST, F.GMDC_HOST):
            self.assertEqual(out["hosts"][h], original["hosts"][h])

    def test_a_replay(self):
        again = self.assert_replay("b17-06", run_06, D06)
        self.assertEqual(len(again["hosts"]), 3)


class TestB17_07(B17Case):
    """B17.07 Each permitted tenant's office tree is captured by cursor; a missing page rejects statewide completeness."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual((out["statewide"], out["reasons"]), ("complete", []))
        self.assertEqual({t: (v["state"], v["pages"], len(v["offices"])) for t, v in out["tenants"].items()},
                         {"tender": ("complete", ["p1", "p2"], 5), "gmdctender": ("complete", ["p1", "p2", "p3"], 6),
                          "smctender": ("complete", ["p1", "p2"], 3)})
        self.assertEqual(out["tenants"]["gmdctender"]["offices"]["GMDC-PROJ-PAN"],
                         {"parent": "GMDC-PROJ", "name": "Panandhro project office (synthetic)",
                          "aliases": ["Panandhro"], "retrieved": "2026-12-10", "cursor": "p3",
                          "path": "GMDC-HO/GMDC-PROJ/GMDC-PROJ-PAN"})
        terms = deepcopy(F.org_terms())
        terms["snapshots"][2]["rules"] = []
        unpermitted = run_07(terms=terms)
        self.assertEqual((unpermitted["tenants"]["smctender"], unpermitted["statewide"]),
                         ({"state": "not-permitted", "reason": "no_grant"}, "rejected"))
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(drop=("gmdctender", "p3"))
        self.assertEqual(out["statewide"], "rejected")
        self.assertEqual(out["reasons"], [{"reason": "page-missing", "cursors": ["p3"], "tenant": "gmdctender"},
                                          {"reason": "page-count", "declared": 3, "captured": 2,
                                           "tenant": "gmdctender"}])
        self.assertEqual((out["tenants"]["gmdctender"]["state"], out["tenants"]["gmdctender"]["pages"]),
                         ("incomplete", ["p1", "p2"]))
        for t in ("tender", "smctender"):
            self.assertEqual(out["tenants"][t], original["tenants"][t])

    def test_a_replay(self):
        again = self.assert_replay("b17-07", run_07, D07)
        self.assertEqual(again["statewide"], "complete")


class TestB17_08(B17Case):
    """B17.08 Routes match departments and buyers by principal ID both ways; agent-only rows are queued, never matched."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["departments"]["GJ-H-09"], {"own": ["R4"], "via_buyers": [], "unconfirmed_agent": []})
        self.assertEqual(out["departments"]["GJ-H-20"], {"own": ["R1"], "via_buyers": ["R2"], "unconfirmed_agent": []})
        self.assertEqual(out["departments"]["GJ-H-24"], {"own": [], "via_buyers": [], "unconfirmed_agent": ["R6"]})
        self.assertEqual(out["routes"]["R4"], "GJ-H-09")
        self.assertEqual(out["queue"], [{"item": "B-GCRI", "reason": "buyer-no-confirmed-route", "agent": None},
                                        {"item": "GJ-N-02", "reason": "department-no-route", "agent": None},
                                        {"item": "GJ-H-24", "reason": "via-agent-unconfirmed", "agent": "AG-GIL"}])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(add_agent_only=True)
        self.assertEqual([q for q in out["queue"] if q not in original["queue"]],
                         [{"item": "R8", "reason": "route-no-principal", "agent": "AG-GIL"}])
        self.assertEqual(out["departments"], original["departments"])
        self.assertEqual(out["routes"], dict(original["routes"], R8=None))

    def test_a_replay(self):
        again = self.assert_replay("b17-08", run_08, D08)
        self.assertEqual(len(again["queue"]), 3)


class TestB17_09(B17Case):
    """B17.09 Each host's result is followed to its own detail page; access failures never read as absence."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual({h: v["state"] for h, v in out.items()}, {h: "bound" for h in HOSTS})
        gmdc = out[F.GMDC_HOST]
        self.assertEqual((gmdc["result_id"], gmdc["ref"], gmdc["amendments"]), ("8812", F.GMDC_REF, ["I", "II", "III"]))
        self.assertEqual([f["name"] for f in gmdc["files"]], ["RFP.pdf", "Corrigendum-I.pdf", "Corrigendum-II.pdf",
                                                              "Corrigendum-III.pdf"])
        self.assertEqual((out[F.SMC_HOST]["result_id"], out[F.SMC_HOST]["ref"]), ("8812", F.SMC_REF))
        down = run_09(down=F.SMC_HOST)[F.SMC_HOST]
        self.assertEqual((down["state"], down["http"]), ("access-gap", 503))
        absent = T.trace_notice(F.GMDC_HOST, "GMDC/CO/IT/FMS/99/2026-27", F.search_pages(), F.DETAILS)
        self.assertEqual(absent["state"], "missing-record")
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(swap_detail=True)
        self.assertEqual(out[F.GMDC_HOST], {"host": F.GMDC_HOST, "ref": F.GMDC_REF, "state": "review",
                                            "reason": "cross-tenant-detail", "detail_host": F.SMC_HOST,
                                            "result_id": "8812"})
        for h in (F.STATE_HOST, F.SMC_HOST):
            self.assertEqual(out[h], original[h])

    def test_a_replay(self):
        again = self.assert_replay("b17-09", run_09, D09)
        self.assertEqual(again[F.GMDC_HOST]["state"], "bound")


class TestB17_10(B17Case):
    """B17.10 GMDC FMS III keeps an online price row and a physical technical row though both close 18:00 12 Jan 2027."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual([(r["row"], r["closes"]) for r in out["rows"]],
                         [("price/online", "2027-01-12T18:00:00+05:30"),
                          ("technical/physical", "2027-01-12T18:00:00+05:30")])
        self.assertEqual(out["coinciding"], [["price/online", "technical/physical"]])
        self.assertEqual(out["channels"], {"online": ["price"], "physical": ["technical"]})
        notice = F.gmdc_fms3()
        notice["envelopes"][1]["closes"] = None
        self.assertEqual(self.rejected(T.envelope_rows, notice).reason, "envelope-without-deadline")
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(technical_online=True)
        self.assertEqual([r["row"] for r in out["rows"]], ["price/online", "technical/online"])
        self.assertEqual(out["rows"][0], original["rows"][0])
        self.assertEqual(out["rows"][1]["closes"], "2027-01-12T18:00:00+05:30")
        self.assertEqual(out["channels"], {"online": ["price", "technical"]})

    def test_a_replay(self):
        again = self.assert_replay("b17-10", run_10, D10)
        self.assertEqual(len(again["rows"]), 2)


class TestGroupB17_2(B17Case):
    """B17-2 A Surat tenant success cannot qualify the GMDC submission route; replay is unchanged."""

    def test_group_check(self):
        out = run_g2()
        self.assertEqual(out["gmdc_route"], F.GMDC_HOST)
        self.assertEqual(out["surat_trace"], "bound")
        self.assertEqual(out["surat"], {"host": F.SMC_HOST, "qualified": True, "reasons": []})
        self.assertEqual(out["gmdc"], {"host": F.GMDC_HOST, "qualified": False,
                                       "reasons": ["host-access-gap", "no-bound-trace"]})
        self.assertEqual(out["physical_rows"], ["technical"])
        healthy = run_g2(down=None)
        self.assertTrue(healthy["gmdc"]["qualified"])
        self.assertEqual(digest(out), DG2)
        ledger = Ledger(self.tmpdir() / "g2.jsonl")
        self.assertEqual(ledger.put("b17-g2", out), "written")
        before = ledger.bytes()
        self.assertEqual(ledger.put("b17-g2", run_g2()), "duplicate")
        self.assertEqual(ledger.bytes(), before)
