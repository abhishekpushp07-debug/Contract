"""B26 group 3 (Puducherry): A, B and A-prime runs on UT samples, headers, separated districts, boards and divisions."""
from v3.b26 import fixtures as F
from v3.b26 import puducherry as P
from v3.b26.common import diff, digest
from v3.b26.tests.base import B26Case

D11 = "e19703011d4b3e605336e8fb7b64da78eb188f2a13d1821f9a73ac3561872f6e"
D12 = "ee320323a48925cd7d6647a8ce8e71b39858c2f5519a1e37411c12bdef6dfdff"
D13 = "ff1dd794445684a51bdfab439ff93e1b861054c724caa51386202272cb13f84e"
D14 = "254f6d4c7eae20bafecd91d2df3b2a832e2fa2f4b8084dd0e25c15a40be1f0b7"
D15 = "ddf5d3fcf4ec11aba61bb7b429f541fcbeeb9d5996dce15cc15627e20af0b0b9"
DG3 = "fd975bcf28646d6fb8fdc93e77c27738f02bbf1f083694f685d6680e48e7a112"


def run_11(tn_buyer=False):
    return P.classify_sample(F.py_sample(tn_buyer), F.PY_DIRECTORY, F.TN_DIRECTORY)


def run_12(city="Puducherry"):
    return P.read_invitation(F.py_invitation(city), F.PY_DIRECTORY)


def run_13(yanam_state=False):
    return P.affiliate_offices(F.py_offices(yanam_state), F.PY_DIRECTORY)


def run_14(delay=0):
    return P.publication_logs(F.py_publications(delay))


def run_15(duplicate=None, amendment=None):
    return P.apply_division_amendment(F.py_procurements(duplicate), amendment or F.PY_AMENDMENT)


def run_g3(extra="", code="PY-PWD-MAH-01"):
    fx = F.py_group_inputs(extra, code)
    return P.group_check(fx["offices"], fx["purchases"], fx["invitation"], F.PY_DIRECTORY, F.TN_DIRECTORY)


class TestB26_11(B26Case):
    """B26.11 The Puducherry sample separates UT purchases from a neighbouring state office using the same depot."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual([(r["id"], r["jurisdiction"]) for r in out["groups"]["ut"]],
                         [("S-1", "PY/Puducherry"), ("S-2", "PY/Puducherry"), ("S-3", "PY/Karaikal")])
        self.assertEqual((out["ut_count"], out["groups"]["neighbouring-state"], out["groups"]["unverified"]), (3, [], []))
        self.assertEqual(out["shared_delivery_sites"], {F.PY_DEPOT: ["S-1", "S-2"]})
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(tn_buyer=True)
        self.assertEqual(out["groups"]["neighbouring-state"],
                         [{"id": "S-4", "office_code": "TN-HLT-VPM-07", "jurisdiction": "TN",
                           "ref": "SYN-TNMSC/VPM/88/2026-27"}])
        self.assertEqual(out["groups"]["ut"], original["groups"]["ut"])
        self.assertEqual(out["ut_count"], 3)
        self.assertEqual(out["shared_delivery_sites"], {F.PY_DEPOT: ["S-1", "S-2", "S-4"]})
        rows = F.py_sample(True)
        rows[3]["office_code"] = "XX-UNKNOWN"
        unknown = P.classify_sample(rows, F.PY_DIRECTORY, F.TN_DIRECTORY)
        self.assertEqual([(r["id"], r["jurisdiction"]) for r in unknown["groups"]["unverified"]], [("S-4", None)])
        self.assertEqual(unknown["ut_count"], 3)

    def test_a_replay(self):
        again = self.assert_replay("b26-11", run_11, D11, between=lambda: run_11(tn_buyer=True))
        self.assertEqual(again["ut_count"], 3)


class TestB26_12(B26Case):
    """B26.12 A UT invitation keeps its issuing department when documents are filed outside the territory."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["issuer"], {"department": "SYN Public Works Department",
                                         "office": "SYN PWD Buildings Division, Puducherry", "ut": "PY",
                                         "district": "Puducherry"})
        self.assertEqual(out["instructions"]["filing_outside_ut"], False)
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12("Chennai")
        self.assertEqual(out["issuer"], original["issuer"])
        self.assertEqual(out["instructions"], {"filing_address": "SYN Liaison Office, Egmore, Chennai 600008",
                                               "filing_region": "TN", "filing_outside_ut": True})
        self.assertEqual((out["ref"], out["worksite"]), (original["ref"], original["worksite"]))
        doc = F.py_invitation("Chennai")
        doc["header_code"] = "PY-HLT-PDY-02"
        err = self.rejected(P.read_invitation, doc, F.PY_DIRECTORY)
        self.assertEqual((err.reason, err.detail), ("header-department-unconfirmed",
                                                    {"ref": "SYN-PWD/BD/EE/27/2026-27", "code": "PY-HLT-PDY-02"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-12", run_12, D12, between=lambda: run_12("Chennai"))
        self.assertEqual(again["issuer"]["ut"], "PY")


class TestB26_13(B26Case):
    """B26.13 Karaikal, Mahe and Yanam keep their UT affiliation whatever state names appear in their addresses."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual([(o["code"], o["ut"], o["district"]) for o in out["offices"]],
                         [("PY-PWD-KKL-01", "PY", "Karaikal"), ("PY-PWD-MAH-01", "PY", "Mahe"),
                          ("PY-PWD-YNM-01", "PY", "Yanam")])
        self.assertEqual(out["offices"][1]["postal"], "SYN PWD Sub Division, Mahe 673310, via Thalassery, Kerala")
        self.assertEqual(out["unresolved"], [])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(yanam_state=True)
        yanam = out["offices"][2]
        self.assertEqual((yanam["ut"], yanam["district"]), ("PY", "Yanam"))
        self.assertEqual(yanam["postal"], "SYN PWD Sub Division, Yanam 533464, near Kakinada, Andhra Pradesh")
        self.assertEqual(out["offices"][:2], original["offices"][:2])
        rows = F.py_offices(True)
        rows[2]["code"] = None
        dropped = P.affiliate_offices(rows, F.PY_DIRECTORY)
        self.assertEqual(dropped["unresolved"], [{"code": None, "postal": rows[2]["postal"], "affiliation": None,
                                                  "reason": "directory-code-unknown"}])
        self.assertEqual(dropped["offices"], original["offices"][:2])

    def test_a_replay(self):
        again = self.assert_replay("b26-13", run_13, D13, between=lambda: run_13(yanam_state=True))
        self.assertEqual(len(again["offices"]), 3)


class TestB26_14(B26Case):
    """B26.14 A municipal posting and its district copy are one invitation with separate publication logs."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["invitation_count"], 1)
        boards = out["invitations"][0]["boards"]
        self.assertEqual([(e["kind"], e["at"]) for e in boards["municipal"]],
                         [("issue", "2026-11-02T10:00"), ("repost", "2026-11-09T10:00")])
        self.assertEqual([(e["kind"], e["at"]) for e in boards["district"]],
                         [("issue", "2026-11-03T16:30"), ("withdrawal", "2026-11-20T11:00")])
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(delay=1)
        self.assertEqual(out["invitation_count"], 1)
        inv, before = out["invitations"][0], original["invitations"][0]
        self.assertEqual(inv["key"], before["key"])
        self.assertEqual([(e["kind"], e["at"]) for e in inv["boards"]["district"]],
                         [("issue", "2026-11-04T16:30"), ("withdrawal", "2026-11-21T11:00")])
        self.assertEqual(inv["boards"]["municipal"], before["boards"]["municipal"])
        events = F.py_publications() + [dict(F.py_publications()[0], at="2026-11-05T10:00")]
        err = self.rejected(P.publication_logs, events)
        self.assertEqual((err.reason, err.detail), ("second-issue-on-board",
                                                    {"board": "municipal", "ref": "SYN-OMC/ENG/T-14/2026-27"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-14", run_14, D14, between=lambda: run_14(delay=1))
        self.assertEqual(again["invitation_count"], 1)


class TestB26_15(B26Case):
    """B26.15 A division-specific amendment leaves the same number in another division untouched."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual([(r["division"], r["terms"]["closing"], r["amendments"]) for r in out],
                         [("PWD-B1", "2026-12-12", ["SYN-AMD-B1-12-1"]), ("PWD-B2", "2026-12-08", [])])
        self.assertEqual(out[0]["previous_terms"], {"closing": "2026-12-05", "emd": "50000"})
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(duplicate="PWD-B3")
        self.assertEqual(out[:2], original)
        self.assertEqual(out[2], {"division": "PWD-B3", "number": "12/2026-27/EE",
                                  "terms": {"closing": "2026-12-10", "emd": "40000"}, "amendments": []})
        err = self.rejected(run_15, "PWD-B1")
        self.assertEqual((err.reason, err.detail), ("ambiguous-reference",
                                                    {"amendment": "SYN-AMD-B1-12-1", "division": "PWD-B1",
                                                     "matches": 2}))
        err = self.rejected(run_15, "PWD-B3", dict(F.PY_AMENDMENT, division=""))
        self.assertEqual((err.reason, err.detail), ("division-code-missing", {"amendment": "SYN-AMD-B1-12-1"}))

    def test_a_replay(self):
        again = self.assert_replay("b26-15", run_15, D15, between=lambda: run_15(duplicate="PWD-B3"))
        self.assertEqual(again[1]["amendments"], [])


class TestGroupB26_3(B26Case):
    """B26-3 Work in Mahe is not reassigned because of nearby state names."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual(out["mahe_offices"], [("PY-PWD-MAH-01", "PY",
                                                "SYN PWD Sub Division, Mahe 673310, via Thalassery, Kerala")])
        self.assertEqual(out["sample_ut"], ["S-1", "S-2", "S-3", "S-5"])
        self.assertEqual(out["invitation"], {"ut": "PY", "district": "Mahe", "filing_outside_ut": True})
        named = run_g3(extra=", Kannur district, Kerala")
        self.assertEqual([m[:2] for m in named["mahe_offices"]], [("PY-PWD-MAH-01", "PY")])
        self.assertEqual(named["sample_ut"], out["sample_ut"])
        self.assertEqual(named["invitation"], out["invitation"])
        self.assertEqual(sorted(diff(out, named)), ["mahe_offices"])
        fx = F.py_group_inputs(mahe_code="")
        uncoded = P.group_check(fx["offices"], fx["purchases"], F.py_group_inputs()["invitation"], F.PY_DIRECTORY,
                                F.TN_DIRECTORY)
        self.assertEqual(uncoded["mahe_offices"], [])
        self.assertEqual(uncoded["unresolved"], ["SYN PWD Sub Division, Mahe 673310, via Thalassery, Kerala"])
        self.assertEqual((uncoded["sample_other"], uncoded["sample_unverified"]), ([], ["S-5"]))
        self.assertEqual(uncoded["sample_ut"], ["S-1", "S-2", "S-3"])
        again = self.assert_replay("b26-g3", run_g3, DG3, between=lambda: run_g3(extra=", Kannur district, Kerala"))
        self.assertEqual(again["invitation"]["ut"], "PY")
