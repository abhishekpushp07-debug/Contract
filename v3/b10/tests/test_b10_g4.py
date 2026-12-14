"""B10 group 4 (independent authorities): A, B and A-prime runs on synthetic court, regulator and society inputs."""
from v3.b10 import authorities as A
from v3.b10 import fixtures as F
from v3.b10.common import digest, review_record
from v3.b10.tests.base import B10Case

D16 = "36012466fd7998e99ec7a3d38b4ef5df3ef1f3bbfffc2c64ab4ab1c2d88231dd"
D17 = "8acf05961f09a5b92f5eedc00a1a7c5d3ed77017924b19aa8ce828d8013961a1"
D18 = "c4109125c0dd6e3da646f90987345049deb39e42ec53c1b0432458f45f063443"
D19 = "49c1cb5947555faa9b4b6a5eda4bcb5164f9b33c48d821fb746e11059b1d27aa"
D20 = "a9035e45b27ab8cc4dd97f1fefc0a3c3abd78b7cbe17b7a77396c56080adea6b"
DG4 = "906b7aa929b5530dc62d0e8025c1df86a09efbebd2f76a0c90c8c50e0dc619ab"
ZETA = "Funding Agency (Synthetic) Zeta"


def run_16(both=False, invitations=None):
    return A.court_invitations(invitations or F.court_invitations(both), F.AUTHORITY_REGISTRY, F.CHANNELS)


def run_17(closing=False):
    return A.classify_call(F.regulator_docs(closing))


def run_18(sponsor_logo=False, tender=F.SOCIETY_TENDER):
    return A.society_tender(tender, F.society_reposts(sponsor_logo), F.SOCIETIES)


def run_19(funder=ZETA, invitations=None):
    return [A.grant_tender(g, F.GRANT_INSTITUTIONS, F.FUNDERS) for g in invitations or F.grant_invitations(funder)]


def run_20(unit="Administration Wing", terms=F.CG_TERMS):
    return [A.compare_board(n, F.cg_board(unit), terms, F.AT) for n in F.CG_NOTICES]


def run_g4(where="own"):
    return A.own_identity(F.court_invitations(True, where), F.AUTHORITY_REGISTRY, F.CHANNELS, F.regulator_docs(True),
                          (F.SOCIETY_TENDER, F.society_reposts(True), F.SOCIETIES),
                          (F.grant_invitations()[0], F.GRANT_INSTITUTIONS, F.FUNDERS),
                          (F.CG_NOTICES[0], F.cg_board(), F.CG_TERMS, F.AT))


class TestB10_16(B10Case):
    """B10.16 A court registry inviting bids through CPPP stays the issuing authority; CPPP is only the channel."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual({k: (v["issuer"], v["channel"]) for k, v in out.items()},
                         {"CI-1": ("COURT-HC-ALPHA", "CPPP"), "CI-2": ("COURT-DC-BETA", "own-site")})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16(both=True)
        self.assertEqual(out["CI-2"], {"issuer": "COURT-DC-BETA", "issuer_status": "header", "channel": "CPPP",
                                       "publisher_host": "cppp.invalid"})
        self.assertEqual(out["CI-1"], original["CI-1"])
        self.assertNotEqual(out["CI-1"]["issuer"], out["CI-2"]["issuer"])
        headless = [dict(F.court_invitations(True)[1], text="Work: hiring of housekeeping services\n")]
        self.assertEqual(run_16(invitations=headless)["CI-2"], {"issuer": None, "issuer_status": "unknown",
                                                               "channel": "CPPP", "publisher_host": "cppp.invalid"})

    def test_a_replay(self):
        self.assert_replay("b10-16", run_16, D16, changed=lambda: run_16(both=True))


class TestB10_17(B10Case):
    """B10.17 A regulatory consultation with a response deadline never becomes an invitation to supply."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual({k: (v["kind"], v["closing"], v["tender"]) for k, v in out.items()},
                         {"REG-01": ("consultation", None, False), "REG-02": ("invitation", "2026-12-29 15:00", True)})
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17(closing=True)
        self.assertEqual(out["REG-01"], {"issuer": "REG-DELTA", "kind": "consultation", "response": "comments",
                                         "award_terms": False, "closing": "2027-01-15 17:00", "tender": False})
        self.assertEqual(out["REG-02"], original["REG-02"])

    def test_a_replay(self):
        self.assert_replay("b10-17", run_17, D17, changed=lambda: run_17(closing=True))


class TestB10_18(B10Case):
    """B10.18 An autonomous society stays buyer of its tender even when its sponsor republishes it with its own logo."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual((out["tender_id"], out["buyer"], out["sponsor"]),
                         ("SRHA/2026/12", "SOC-RHA", "DEPT-HEALTH-SYN"))
        self.assertEqual([(r["repost"], r["logo"]) for r in out["reposts"]], [("RP-1", "SOC-RHA")])
        self.assertEqual([r["repost"] for r in out["separate_notices"]], ["RP-2"])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(sponsor_logo=True)
        self.assertEqual((out["buyer"], out["tender_id"]), ("SOC-RHA", "SRHA/2026/12"))
        self.assertEqual(out["reposts"], [{"repost": "RP-1", "host": "health-dept.invalid", "logo": "DEPT-HEALTH-SYN",
                                           "publisher": "DEPT-HEALTH-SYN"}])
        self.assertEqual(out["separate_notices"], original["separate_notices"])
        forged = dict(F.SOCIETY_TENDER, text=F.SOCIETY_TENDER["text"].replace(
            F.SOCIETY_NAME, "Department of Health (Synthetic)"))
        self.assertEqual(self.rejected(run_18, tender=forged).reason, "signature-does-not-match-legal-name")

    def test_a_replay(self):
        self.assert_replay("b10-18", run_18, D18, changed=lambda: run_18(sponsor_logo=True))


class TestB10_19(B10Case):
    """B10.19 A grant-funded purchase names the inviting institution separately from the grant provider."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual([(r["buyer"], r["funder"], r["funding_clause"], r["funding"]) for r in out],
                         [("INST-EPS", "FA-ZETA", "Clause 1.3", "cited"), ("INST-EPS", None, None, "not-stated")])
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19("Funding Agency (Synthetic) Eta")
        self.assertEqual((out[0]["buyer"], out[0]["funder"], out[0]["funding_clause"]),
                         ("INST-EPS", "FA-ETA", "Clause 1.3"))
        self.assertEqual(out[1], original[1])
        self.assertEqual(self.rejected(run_19, "Funding Agency (Synthetic) Omega").reason, "unregistered-funder")
        unsigned = [dict(F.grant_invitations()[0], text=F.grant_invitations()[0]["text"].split("Signed:")[0])]
        self.assertEqual(self.rejected(run_19, invitations=unsigned).reason, "unsigned-invitation")

    def test_a_replay(self):
        self.assert_replay("b10-19", run_19, D19, changed=lambda: run_19("Funding Agency (Synthetic) Eta"))


class TestB10_20(B10Case):
    """B10.20 An independent authority's notice resolves only to the same reference, date and unit on its own board."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual([(r["notice"], r["status"], r["unit"], r["board_entry"]) for r in out],
                         [("CG-N-7", "resolved", "Administration Wing", "BRD-1"),
                          ("CG-N-3", "resolved", "IT Wing", "BRD-2")])
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20("Estate Wing")
        self.assertEqual((out[0]["status"], out[0]["flags"], out[0]["unit"], out[0]["conflicting_units"]),
                         ("conflict", ["unit"], None, ["Administration Wing", "Estate Wing"]))
        self.assertEqual(out[1], original[1])
        closed = {"snapshots": [dict(F.CG_TERMS["snapshots"][0], rules=[])]}
        self.assertEqual(self.rejected(run_20, terms=closed).reason, "not-permitted")

    def test_a_replay(self):
        self.assert_replay("b10-20", run_20, D20, changed=lambda: run_20("Estate Wing"))


class TestGroupB10_4(B10Case):
    """B10-4 A constitutional body moved onto CPPP keeps its own identity; the original replays unchanged."""

    def test_group_check(self):
        original = run_g4()
        self.assertEqual(original["issuers"]["CI-3"], ["CONST-GAMMA", "own-site"])
        self.assertEqual((original["society_buyer"], original["grant_buyer"], original["grant_funder"]),
                         ("SOC-RHA", "INST-EPS", "FA-ZETA"))
        self.assertEqual((original["tenders"], original["consultations"]), (["REG-02"], ["REG-01"]))
        self.assertEqual(original["own_board"], ["resolved", "Administration Wing", []])
        changed = run_g4("cppp")
        self.assertEqual(changed["issuers"], {"CI-1": ["COURT-HC-ALPHA", "CPPP"], "CI-2": ["COURT-DC-BETA", "CPPP"],
                                              "CI-3": ["CONST-GAMMA", "CPPP"]})
        replay = run_g4()
        record = review_record("B10-4", original, changed, replay)
        self.assertEqual((record["replay_equal"], record["original"]), (True, DG4))
        self.assertEqual(record["diff"], ["/issuers/CI-3/1"])
        ledger = self.ledger()
        self.assertEqual(ledger.put("b10-4-review", record), "written")
        self.assertEqual(ledger.put("b10-4-review", review_record("B10-4", original, changed, run_g4())), "duplicate")
