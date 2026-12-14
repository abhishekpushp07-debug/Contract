"""B09 group 5 (sector audit): A, B and A-prime runs on synthetic samples, mirrors, site rosters and correction checks."""
from v3.b09 import audit as A
from v3.b09 import fixtures as F
from v3.b09.common import digest
from v3.b09.tests.base import B09Case

D21 = "40fccc0f554ca81d2fa234a3118f1c926b4a3342956e5f9947788f87915aa34d"
D22 = "5bd7e81f89ae08eafa6137da5484e28c8ee264b936e8e56d21f7c4ab79cf77b6"
D23 = "78af1c99955788bdc278c7e22469f2022fb3d8b127cd1ab425aa213ec26c4e5c"
D24 = "5850cc10f36d16097e30909b051fd575673c395d2da6cdbb084cf2f5d5e8397c"
D25 = "ddc23cf06c263cdaff2da8c08973a63192d13cfbdee9cec6e362cd322fc5b2d3"
DG5 = "4eaa6157504567526277151e1bd8c72bb7e792848f72054e8baa9088af3ca516"


def run_21(drop=False, registers=None):
    return A.sector_samples(registers or F.sample_registers(), F.local_sample(drop))


def run_22(republish=False, rows=None):
    return A.department_mirror(F.ORIGINALS, rows or F.mirrors(republish))


def run_23(drop=False, matches=None):
    return A.site_coverage(F.ROSTER, F.official_ids(), matches or F.site_matches(drop))


def run_24(equipment_page=False, notices=None):
    return A.service_class(notices or F.service_notices(equipment_page))


def run_25(supplied=False, checks=None):
    rows, amendments = F.parent_correction(supplied)
    return A.correction_channels(F.CORRECTION_UNITS, checks or rows, amendments, F.AS_OF, 7)


def run_g5(drop_gamma=False):
    checks, amendments = F.parent_correction(True)
    return A.audit_view(F.group5_registers(), F.group5_local(drop_gamma), F.ROSTER, F.official_ids(),
                        F.group5_matches(drop_gamma), F.ORIGINALS, F.mirrors(), F.CORRECTION_UNITS, checks, amendments,
                        F.AS_OF)


class TestB09_21(B09Case):
    """B09.21 Each sector sample is frozen by date and filters and matched only against its own register."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual({k: (v["matched"], v["reconciled"]) for k, v in out.items()},
                         {"mining": (3, True), "utility": (2, True)})
        self.assertEqual((out["mining"]["date"], out["utility"]["date"]), ("2026-12-01", "2026-12-02"))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(drop=True)
        mining = out["mining"]
        self.assertEqual((mining["matched"], mining["official_only"], mining["reconciled"]),
                         (2, ["NCL|NCL/SYN/2026/0301"], False))
        self.assertEqual(mining["frozen"], original["mining"]["frozen"])
        self.assertEqual(out["utility"], original["utility"])
        unfrozen = F.sample_registers()
        del unfrozen[1]["filters"]
        err = self.rejected(run_21, True, unfrozen)
        self.assertEqual((err.reason, err.detail["register"]), ("register-not-frozen", "REG-UTL"))

    def test_a_replay(self):
        self.assert_replay("b09-21", run_21, D21, changed=lambda: run_21(drop=True))


class TestB09_22(B09Case):
    """B09.22 Reposts attach as extra sources on the original; the invitation tally does not move."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual((out["invitation_count"], out["evidence_count"]), (2, 3))
        self.assertEqual(out["invitations"]["MCL|MCL/SYN/2026/0012|lot 1"]["mirrors"],
                         ["https://dept-coal.invalid/notices/77"])
        self.assertEqual(out["review"], [{"url": "https://dept-coal.invalid/notices/78",
                                          "reason": "no-enterprise-original"}])
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(republish=True)
        self.assertEqual((out["invitation_count"], out["evidence_count"]), (2, 4))
        self.assertEqual(out["invitations"]["MCL|MCL/SYN/2026/0019|lot 1"]["mirrors"],
                         ["https://dept-mines.invalid/repost/19"])
        self.assertEqual(out["invitations"]["MCL|MCL/SYN/2026/0012|lot 1"],
                         original["invitations"]["MCL|MCL/SYN/2026/0012|lot 1"])
        self.assertEqual(out["review"], original["review"])
        twice = F.mirrors(True) + [F.mirrors(True)[2]]
        self.assertEqual(run_22(rows=twice)["evidence_count"], 4)
        anonymous = F.mirrors(True) + [dict(F.mirrors(True)[2], buyer=None, url="https://dept-x.invalid/r/1")]
        self.assertEqual(self.rejected(run_22, rows=anonymous).reason, "mirror-without-buyer")

    def test_a_replay(self):
        self.assert_replay("b09-22", run_22, D22, changed=lambda: run_22(republish=True))


class TestB09_23(B09Case):
    """B09.23 Site rows come from the roster, so one empty site shows even when the company looks fine."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["companies"], {"MCL": {"official": 10, "matched": 10}, "NCL": {"official": 1, "matched": 1}})
        self.assertEqual(out["sites"]["MCL|Siding Beta"], {"official": 0, "matched": 0})
        self.assertEqual(out["zero_match_sites"], [])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(drop=True)
        self.assertEqual(out["companies"]["MCL"], {"official": 10, "matched": 8})
        self.assertEqual(out["sites"]["MCL|Mine Epsilon"], {"official": 2, "matched": 0})
        self.assertEqual(out["zero_match_sites"], ["MCL|Mine Epsilon"])
        for site in ("MCL|Mine Alpha", "MCL|Washery Delta", "MCL|Siding Beta", "NCL|Mine Gamma"):
            self.assertEqual(out["sites"][site], original["sites"][site])
        self.assertEqual(out["companies"]["NCL"], original["companies"]["NCL"])
        err = self.rejected(run_23, matches=F.site_matches(True) + ["OFF-11"])
        self.assertEqual((err.reason, err.detail["match"]), ("match-not-eligible", "OFF-11"))

    def test_a_replay(self):
        self.assert_replay("b09-23", run_23, D23, changed=lambda: run_23(drop=True))


class TestB09_24(B09Case):
    """B09.24 Labour-priced cleaning scope is services wherever the notice happens to be listed."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual({k: (v["class"], v["listed_on"]) for k, v in out.items()},
                         {"HK-2026-31": ("services", "services"), "EQ-2026-08": ("goods", "equipment-and-spares")})
        self.assertEqual(out["HK-2026-31"]["basis"]["units"], ["man-month"])
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(equipment_page=True)
        hk = out["HK-2026-31"]
        self.assertEqual((hk["class"], hk["category"], hk["listed_on"]),
                         ("services", ["services"], "equipment-and-spares"))
        self.assertEqual(hk["basis"], original["HK-2026-31"]["basis"])
        self.assertEqual(out["EQ-2026-08"], original["EQ-2026-08"])
        mixed = F.service_notices(True)
        mixed[0]["price_schedule"].append({"item": "Floor scrubber", "unit": "each", "qty": 2})
        err = self.rejected(run_24, notices=mixed)
        self.assertEqual((err.reason, err.detail["units"]), ("deliverable-conflict", ["each", "man-month"]))

    def test_a_replay(self):
        self.assert_replay("b09-24", run_24, D24, changed=lambda: run_24(equipment_page=True))


class TestB09_25(B09Case):
    """B09.25 Only the unit's own dated check verifies its correction page; parent notices do not."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual({k: v["status"] for k, v in out["units"].items()},
                         {"CIL": "verified", "MCL": "verified", "NCL": "unverified"})
        self.assertEqual((out["units"]["NCL"]["reason"], out["units"]["NCL"]["next_review"]),
                         ("no-dated-check", "2026-12-17"))
        self.assertEqual(out["log"], [{"unit": "NCL", "missing": "correction-check",
                                       "route": "https://ncl.invalid/corrigenda/", "next_review": "2026-12-17"}])
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(supplied=True)
        ncl = out["units"]["NCL"]
        self.assertEqual((ncl["status"], ncl["reason"], ncl["last_check"], ncl["parent_amendments"]),
                         ("unverified", "parent-correction-only", None, ["CIL-CORR-9 (synthetic)"]))
        self.assertEqual(out["log"], original["log"])
        self.assertEqual((out["units"]["CIL"], out["units"]["MCL"]), (original["units"]["CIL"], original["units"]["MCL"]))
        undated = F.parent_correction(True)[0]
        undated[2] = dict(undated[2], date=None)
        err = self.rejected(run_25, checks=undated)
        self.assertEqual((err.reason, err.detail["unit"]), ("undated-check", "NCL"))

    def test_a_replay(self):
        self.assert_replay("b09-25", run_25, D25, changed=lambda: run_25(supplied=True))


class TestGroupB09_5(B09Case):
    """B09-5 The parent register can reconcile while NCL's own gaps, sites and corrections stay listed."""

    def test_group_scenario(self):
        out = run_g5()
        self.assertTrue(out["parent_pass"])
        self.assertEqual(out["subsidiary_misses"], {"NCL": ["NCL|NCL/SYN/2026/0307"]})
        self.assertEqual(out["unverified_corrections"], ["NCL"])
        changed = run_g5(drop_gamma=True)
        self.assertTrue(changed["parent_pass"])
        self.assertEqual(changed["subsidiary_misses"], {"NCL": ["NCL|NCL/SYN/2026/0301", "NCL|NCL/SYN/2026/0307"]})
        self.assertEqual(changed["zero_match_sites"], ["NCL|Mine Gamma"])
        self.assertEqual(changed["company_matched"], {"MCL": "10/10", "NCL": "0/1"})
        self.assert_review("B09-5", run_g5, lambda: run_g5(True),
                           ["company_matched.NCL", "subsidiary_misses.NCL", "zero_match_sites"])
        self.assert_replay("b09-g5", run_g5, DG5, changed=lambda: run_g5(True))
