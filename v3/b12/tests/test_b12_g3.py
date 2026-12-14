"""B12 group 3 (station and district files): A, B and A-prime runs on synthetic link, table, archive and sealed files."""
from v3.b12 import files as Fi
from v3.b12 import fixtures as F
from v3.b12.common import digest, sha
from v3.b12.tests.base import B12Case

D11 = "73671f02361f523a3df919a681564efb9c4e46e4e8fc3c8fc7dabfde5eee422a"
D12 = "18e0a1eb652078582368e5f30ed37c31b0c4563318259ef3cbfe64f834b7ed3a"
D13 = "a45cf59ee0b7903712f6eb6cc42b90b65c66f59c0de8128966219a2094487158"
D14 = "e5af18cb07e40f2750bcf537ce8f24516607245176f299b6ab822412d32c4f92"
D15 = "85bec284021b455b889471f33c3064c3e34432a354e2eb1739297faf82756fd9"
DG3 = "65aee5d991b4e6bdfb404ab7243802f335f91b9eb35ee586b1fdbe87dc6fa6d6"


def run_11(same_pdf=False):
    return Fi.fingerprint(F.link_observations(same_pdf))


def run_12(metadata_changed=False, sheet=None):
    return Fi.classify_second_file(sheet or F.DETAILS_SHEET, F.CONTROL_COVER, F.INVITE_1006192,
                                   F.second_file(metadata_changed))


def run_13(bidder_column=False, page=None):
    return Fi.classify_tables(page or F.crda_page(bidder_column), F.AS_OF)


def run_14(empty=False):
    return Fi.reconcile_archive(F.KNOWN_KRISHNA, F.krishna_current(empty), F.krishna_pages(), F.KRISHNA_COPIES)


def run_15(sand_listed="archive", requests=None):
    return Fi.sealed_requests(requests or F.sealed(sand_listed), F.AS_OF)


def run_g3():
    return Fi.second_links(F.group3_observations(), F.DETAILS_SHEET, F.CONTROL_COVER, F.INVITE_1006192,
                           F.second_file(metadata_changed=True))


class TestB12_11(B12Case):
    """B12.11 Each link is hashed on its own; identical 1007468 bytes give two observations and no change."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(len(out["observations"]), 3)
        self.assertEqual(out["tenders"][F.T1]["seconds"], [{"url": F.EPROC + "/public/amendment/" + F.T1,
                                                            "relation": "operative-revision", "changed": ["4"]}])
        self.assertEqual([(e["clause"], e["to"]) for e in out["events"]],
                         [("4", "Bid submission closing: 22/12/2025 06:00 PM")])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(same_pdf=True)
        mine = [o for o in out["observations"] if o["portal_id"] == F.T1]
        self.assertEqual(len(mine), 2)
        self.assertEqual(len({o["url"] for o in mine}), 2)
        self.assertEqual({o["sha256"] for o in mine}, {sha(F.INVITE_1007468)})
        self.assertEqual(out["tenders"][F.T1]["seconds"][0]["relation"], "identical-content")
        self.assertEqual(out["events"], [])
        self.assertEqual(out["tenders"][F.T2], original["tenders"][F.T2])
        self.assertEqual(out["observations"][2], original["observations"][2])

    def test_a_replay(self):
        again = self.assert_replay("b12-11", run_11, D11)
        self.assertEqual(len(again["events"]), 1)


class TestB12_12(B12Case):
    """B12.12 1006192 is recovered from the details sheet; different bytes alone are no amendment and ₹0 stays unknown."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual((out["portal_id"], out["checked_against"], out["relation"], out["amendment"]),
                         (F.T2, "AP09-SYN", "identical-content", False))
        self.assertEqual(out["estimate"], {"raw": "₹0", "value": None, "state": "not-disclosed"})
        revised = Fi.classify_second_file(F.DETAILS_SHEET, F.CONTROL_COVER, F.INVITE_1006192,
                                          F.pdf([("1", "Annual maintenance of coal handling plant, SYN-TPS-B"),
                                                 ("4", "Bid submission closing: 17/11/2025 05:00 PM")]))
        self.assertEqual((revised["relation"], revised["changed"], revised["amendment"]),
                         ("operative-revision", ["4"], True))
        self.assertEqual(Fi.estimate("₹ 12,40,000")["value"], 1240000)
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(metadata_changed=True)
        self.assertNotEqual(out["second"], out["first"])
        self.assertEqual((out["relation"], out["changed"], out["amendment"]), ("same-clauses", [], False))
        self.assertEqual(out["estimate"], original["estimate"])
        self.assertEqual((out["first"], out["work_ref"]), (original["first"], original["work_ref"]))
        wrong = dict(F.DETAILS_SHEET, work_ref="SYN/TPS-A/CHP/2025-26/14")
        self.assertEqual(self.rejected(run_12, sheet=wrong).reason, "work-reference-mismatch")

    def test_a_replay(self):
        again = self.assert_replay("b12-12", run_12, D12)
        self.assertFalse(again["amendment"])


class TestB12_13(B12Case):
    """B12.13 Tables are typed by nearest heading and columns; the 32-row awards table adds no open tender."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["tables"]["TBL-AWD"]["kind"], out["tables"]["TBL-AWD"]["rows"]), ("results", 32))
        self.assertEqual(out["open"], ["SYN-CRDA-T3", "SYN-CRDA-T4", "SYN-CRDA-T5"])
        self.assertEqual(out["result_rows"], 32)
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(bidder_column=True)
        awards = out["tables"]["TBL-AWD"]
        self.assertEqual((awards["kind"], awards["rows"]), ("results", 32))
        self.assertIn("column:successful bidder", awards["signals"])
        self.assertEqual(out["open"], original["open"])
        self.assertEqual(out["tables"]["TBL-INV"], original["tables"]["TBL-INV"])
        neutral = [{"kind": "heading", "text": "Notifications"},
                   {"kind": "table", "id": "TBL-X", "columns": ["Tender ID", "Bid Submission End", "Successful Bidder"],
                    "rows": [["SYN-CRDA-X%d" % i, "2026-12-20T15:00", "SYN Contractor"] for i in range(32)]}]
        mixed = run_13(page=neutral)
        self.assertEqual((mixed["tables"]["TBL-X"]["kind"], mixed["open"]), ("results", []))

    def test_a_replay(self):
        again = self.assert_replay("b12-13", run_13, D13)
        self.assertEqual(len(again["open"]), 3)


class TestB12_14(B12Case):
    """B12.14 An empty current Krishna view and ten archive pages coexist; no earlier notice is cancelled."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out["current_view"], out["page_count"], out["uncopied"]), ("listed", 10, 27))
        self.assertEqual(out["pages"][0], {"page": 1, "from": "2026-11-01", "to": "2026-11-30",
                                           "first": "KRI-SYN-2026-100", "last": "KRI-SYN-2026-098", "count": 3})
        self.assertEqual({k: v["state"] for k, v in out["matches"].items()},
                         {"KRI-SYN-2026-012": "matched", "KRI-SYN-2026-031": "matched",
                          "KRI-SYN-2026-100": "outside-window"})
        self.assertEqual(out["new_current"], ["KRI-SYN-2026-050"])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(empty=True)
        self.assertEqual((out["current_view"], out["page_count"], out["cancelled"]), ("empty", 10, []))
        self.assertEqual({k: v["state"] for k, v in out["notices"].items()},
                         {k: v["state"] for k, v in original["notices"].items()})
        self.assertEqual(out["notices"]["KRI-SYN-2026-041"]["current"], "absent-from-current")
        self.assertEqual((out["pages"], out["matches"]), (original["pages"], original["matches"]))
        self.assertEqual(out["notices"]["KRI-SYN-2026-012"], original["notices"]["KRI-SYN-2026-012"])

    def test_a_replay(self):
        again = self.assert_replay("b12-14", run_14, D14)
        self.assertEqual(again["current_view"], "listed")


class TestB12_15(B12Case):
    """B12.15 A sealed request gives recipient, delivery rule and cutoff; the October 2024 sand request stays archive."""

    def test_a_original(self):
        out = run_15()
        sand = out["requests"]["SYN-SAND-2024-10"]
        self.assertEqual((sand["issued"], sand["cutoff"], sand["class"], sand["flags"]),
                         ("2024-10-15", "2024-10-25T15:00", "archive-control", []))
        self.assertEqual(sand["recipient"], "Executive Engineer (synthetic), Krishna district")
        self.assertEqual((out["current"], out["archive"]), (["SYN-SEALED-2026-11"], ["SYN-SAND-2024-10"]))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(sand_listed="current")
        sand = out["requests"]["SYN-SAND-2024-10"]
        self.assertEqual((sand["class"], sand["flags"]), ("archive-control", ["listed-current-but-archive"]))
        self.assertEqual((out["current"], out["archive"]), (["SYN-SEALED-2026-11"], ["SYN-SAND-2024-10"]))
        self.assertEqual(out["requests"]["SYN-SEALED-2026-11"], original["requests"]["SYN-SEALED-2026-11"])
        unsealed = [{"id": "SYN-X", "text": F.CURRENT_SEALED.replace("Sealed quotations", "Quotations"),
                     "listed_in": "current"}]
        err = self.rejected(run_15, requests=unsealed)
        self.assertEqual((err.reason, err.detail["fields"]), ("sealed-field-missing", ["delivery"]))

    def test_a_replay(self):
        again = self.assert_replay("b12-15", run_15, D15)
        self.assertEqual(again["archive"], ["SYN-SAND-2024-10"])


class TestGroupB12_3(B12Case):
    """B12-3 Identical and metadata-only second links invent no change; only a clause change becomes an event."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["observations"], 6)
        self.assertEqual(out["relations"], {F.T1 + "|" + F.EPROC + "/public/amendment/" + F.T1: "identical-content",
                                            F.T3 + "|" + F.EPROC + "/public/amendment/" + F.T3: "operative-revision",
                                            F.T2 + "|second-file": "same-clauses"})
        self.assertEqual(out["events"], [{"portal_id": F.T3, "url": F.EPROC + "/public/amendment/" + F.T3,
                                          "clause": "4", "from": "Bid submission closing: 05/09/2025 03:00 PM",
                                          "to": "Bid submission closing: 19/09/2025 03:00 PM"}])
        self.assert_replay("b12-g3", run_g3, DG3)
