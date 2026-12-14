"""B22 group 5 (regional): A, B and A-prime runs on synthetic directories, postings, dated authorities and channels."""
from v3.b22 import fixtures as F
from v3.b22 import regional as X
from v3.b22.tests.base import B22Case
from v3.b22.common import digest

R = F.registry()
D21 = "be9cbdae9c734673aa98abbd95248290ab813ed0bf046b6a2bfa830b687bccab"
D22 = "2b0abf349e0b178902f053cdc83fc55788fe67af0e168b0ec891bb7e4f986d20"
D23 = "ea8dd2211dff315ca273b9a3e8f54fec1628aace443e479349384fe6736e0ec4"
D24 = "1e77f1949542593592aad2af048a64ad344b36f49d37d497aa15c977e17381d7"
D25 = "ce89caa1b743ffe4a2439bb7b386e75f9604d9905095b0ce5dc2eb068587f92d"
DG5 = "cb92258b0f46f63d97a0ad846fafd69caaa69513a0f2f33de4607949747a8f75"


def run_21(same_name=False):
    directory, entries = F.office_directory(same_name)
    return X.resolve_offices(entries, directory)


def run_22(repost=False):
    return X.buyer_subtotals(F.board_postings(repost), F.registry())


def run_23(after=False):
    return X.authority_on(F.dated_notices(after), F.ASSIGNMENTS)


def run_24(campus_moved=False):
    return X.institution_roles(F.institution_invitations(campus_moved), F.registry())


def run_25(drop_url=False):
    return X.correction_channel_status(F.correction_channels(drop_url), F.WINDOW)


def run_g5():
    return X.group_check(F.group5_parts(), F.registry())


class TestB22_21(B22Case):
    """B22.21 Identical office names in one city stay distinct under different parent governments."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual({k: (v["office"], v["government"], v["city"]) for k, v in out["resolved"].items()},
                         {"E1": ("CH-OFF-7", "gov:CH", "Chandigarh"), "E2": ("IN-OFF-3", "gov:IN", "Chandigarh"),
                          "E3": ("PB-OFF-4", "gov:PB", "Chandigarh")})
        self.assertEqual(out["distinct_offices"], 3)
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(same_name=True)
        self.assertEqual(out["resolved"]["E1"]["name"], out["resolved"]["E2"]["name"])
        self.assertEqual((out["resolved"]["E1"]["office"], out["resolved"]["E2"]["office"]), ("CH-OFF-7", "IN-OFF-3"))
        self.assertEqual(out["distinct_offices"], 3)
        self.assertEqual(out["resolved"]["E1"], original["resolved"]["E1"])
        self.assertEqual(out["resolved"]["E3"], original["resolved"]["E3"])
        directory, entries = F.office_directory(same_name=True)
        self.assertEqual(self.rejected(X.resolve_offices, [dict(entries[0], parent=None)], directory).reason,
                         "parent-required")
        twin = directory + [dict(directory[0], id="CH-OFF-8")]
        self.assertEqual(self.rejected(X.resolve_offices, entries, twin).reason, "duplicate-name-in-parent")

    def test_a_replay(self):
        again = self.assert_replay("b22-21", run_21, D21, between=lambda: run_21(same_name=True))
        self.assertEqual(again["distinct_offices"], 3)


class TestB22_22(B22Case):
    """B22.22 A national invitation reposted on a second UT board counts only in the national subtotal."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["subtotals"], {"national": {"buyers": ["in:mohua"], "buyer_count": 1, "invitations": 1},
                                            "ut": {"buyers": ["ch:eng", "dl:djb", "la:pwd"], "buyer_count": 3,
                                                   "invitations": 3}})
        self.assertEqual(out["routes"], {"ch-board": 2, "dl-board": 1, "jk-board": 1, "la-board": 1})
        self.assertEqual(out["unverified"], ["P5"])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(repost=True)
        self.assertEqual(out["subtotals"], original["subtotals"])
        self.assertEqual(out["routes"]["dl-board"], 2)
        self.assertEqual({k: v for k, v in out["routes"].items() if k != "dl-board"},
                         {k: v for k, v in original["routes"].items() if k != "dl-board"})
        self.assertEqual(out["unverified"], original["unverified"])

    def test_a_replay(self):
        again = self.assert_replay("b22-22", run_22, D22, between=lambda: run_22(repost=True))
        self.assertEqual(again["routes"]["dl-board"], 1)


class TestB22_23(B22Case):
    """B22.23 Moving a notice across the documented transfer sends it to review against the authority then in force."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["notices"]["J-1"], {"issued_on": "2022-05-21", "recorded": "gov:NDMC-N", "status": "accepted",
                                                 "reason": None, "effective": "gov:NDMC-N",
                                                 "evidence": "order-A (synthetic)"})
        self.assertEqual(out["notices"]["J-3"]["reason"], "uncovered-date")
        self.assertEqual(out["intervals"], {"gaps": [{"area": "C-05", "from": "2024-01-01", "to": "2024-01-31"}],
                                            "conflicts": [{"area": "C-09", "authorities": ["gov:MCD", "in:dda"],
                                                           "from": "2025-04-01"}]})
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(after=True)
        self.assertEqual(out["notices"]["J-1"], {"issued_on": "2022-05-23", "recorded": "gov:NDMC-N", "status": "review",
                                                 "reason": "authority-differs-on-issue-date", "effective": "gov:MCD",
                                                 "evidence": "order-B (synthetic)"})
        self.assertEqual(out["notices"]["J-2"], original["notices"]["J-2"])
        self.assertEqual(out["intervals"], original["intervals"])
        overlap = X.authority_on([{"id": "J-9", "area": "C-09", "issued_on": "2026-12-04", "recorded_authority": "in:dda"}],
                                 F.ASSIGNMENTS)
        self.assertEqual(overlap["notices"]["J-9"]["reason"], "conflicting-assignments")

    def test_a_replay(self):
        again = self.assert_replay("b22-23", run_23, D23, between=lambda: run_23(after=True))
        self.assertEqual(again["notices"]["J-1"]["status"], "accepted")


class TestB22_24(B22Case):
    """B22.24 The institution's signed invitation fixes its purchasing role wherever its campus address points."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual((out["INST-1"]["purchaser"], out["INST-1"]["recipient_differs"], len(out["INST-1"]["citations"])),
                         ("in:univ", False, 1))
        self.assertEqual((out["INST-2"]["recipient"], [c["clause"] for c in out["INST-2"]["citations"]]),
                         ("in:cpwd-nd3", ["signing", "recipient"]))
        self.assertEqual(out["INST-1"]["campus_mentions"], ["in:univ"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(campus_moved=True)
        self.assertEqual(out["INST-1"]["campus_mentions"], ["in:cpwd-nd3"])
        self.assertEqual({k: v for k, v in out["INST-1"].items() if not k.startswith("campus")},
                         {k: v for k, v in original["INST-1"].items() if not k.startswith("campus")})
        self.assertEqual(out["INST-2"], original["INST-2"])
        unsigned = dict(F.institution_invitations(campus_moved=True)[0], signing_clause="Registrar")
        self.assertEqual(self.rejected(X.institution_role, unsigned, R).reason, "no-institution-in-signing-clause")

    def test_a_replay(self):
        again = self.assert_replay("b22-24", run_24, D24, between=lambda: run_24(campus_moved=True))
        self.assertEqual(again["INST-1"]["campus_mentions"], ["in:univ"])


class TestB22_25(B22Case):
    """B22.25 Removing a local corrections URL flags the channel while the verified invitation stays eligible."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["offices"]["dl:doe"], {"invitation": "verified", "eligible_for_review": True,
                                                    "corrections": "verified", "reason": None})
        self.assertEqual(out["exception_queue"], [{"office": "ch:edu", "reason": "no-amendment-proof"}])
        self.assertEqual(out["eligible"], ["ch:edu", "dl:doe"])
        self.assertEqual(out["offices"]["jk:jsd"]["eligible_for_review"], False)
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_url=True)
        self.assertEqual(out["offices"]["dl:doe"], {"invitation": "verified", "eligible_for_review": True,
                                                    "corrections": "unverified", "reason": "no-corrections-url"})
        self.assertEqual(out["eligible"], original["eligible"])
        self.assertEqual(out["exception_queue"], [{"office": "ch:edu", "reason": "no-amendment-proof"},
                                                  {"office": "dl:doe", "reason": "no-corrections-url"}])
        for office in ("ch:edu", "jk:jsd"):
            self.assertEqual(out["offices"][office], original["offices"][office])

    def test_a_replay(self):
        again = self.assert_replay("b22-25", run_25, D25, between=lambda: run_25(drop_url=True))
        self.assertEqual(len(again["exception_queue"]), 1)


class TestGroupB22_5(B22Case):
    """B22-5 One shared office address and identical names never collapse two authorities."""

    def test_group_check(self):
        out = self.assert_group("B22-5", run_g5, DG5)
        self.assertTrue(out["authorities_distinct"])
        self.assertEqual({k: v["office"] for k, v in out["resolved"]["resolved"].items()},
                         {"E1": "CH-OFF-7", "E2": "IN-OFF-3", "E3": "PB-OFF-4", "E4": "PB-OFF-9"})
        self.assertEqual(out["subtotals"]["subtotals"], {"state": {"buyers": ["pb:pwd"], "buyer_count": 1, "invitations": 1},
                                                         "ut": {"buyers": ["ch:eng"], "buyer_count": 1, "invitations": 1}})
        self.assertEqual(out["roles"]["INST-1"]["purchaser"], "in:univ")
