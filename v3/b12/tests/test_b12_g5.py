"""B12 group 5 (AP holdout): A, B and A-prime runs on synthetic registers, cross-lists, results, replays and a matrix."""
from v3.b12 import fixtures as F
from v3.b12 import holdout as H
from v3.b12.common import digest
from v3.b12.tests.base import B12Case

D21 = "655deb6bf71dbc1ce4428ba5e4953c44eb4948032d0962a1b15d38a4644bd529"
D22 = "daba03cb643260504071a2adc34a44bf66a1e6aded825165f98eed0b929b0f9e"
D23 = "f85e8a092ae770dce2c7278d3c205c7d75cc25033e5ae684eaacc6eedab32d7b"
D24 = "a4c87bbbe6e7ad1d6f6bc79b6dc2e7a13e80d54fe30b5513b0ddf6f196ae197e"
D25 = "21ec4a0a7a7b78e094ef03be9cef6ddef906b799aef9b22c88fcb62a003434c1"
DG5 = "304e62d392c4dd6bf1ff62dc849ceb8cba7e312ab63ca44c33165a5d29f042f7"


def run_21(insert_training=False):
    plan = H.draw_holdout(F.REGISTERS, F.DEVELOPMENT, F.SEED)
    if insert_training:
        plan["slots"]["general"] = plan["slots"]["general"] + [F.T1]
    return {"plan": plan, "check": H.accept_draw(plan, F.REGISTERS, F.DEVELOPMENT)}


def run_22(unrelated=False, confirmations=None):
    return H.cross_list(F.state_entries(unrelated), F.PROJECT_ENTRIES,
                        F.CONFIRMATIONS if confirmations is None else confirmations)


def run_23(award_date=False):
    return H.trace_results(F.RESULTS, F.INVITATIONS, F.discoveries(award_date))


def run_24(original_last=False):
    return H.replay_window(F.RESTART_STORE, F.window(original_last))


def run_25(drop_apgenco=False):
    return H.evidence_matrix(F.MATRIX_BUYERS, F.portal_evidence(drop_apgenco), F.PORTAL_EVENTS, F.LOCAL_CHECKS,
                             F.MANIFESTS)


def run_g5(confirmations=None):
    accepted = run_21()["check"]["accepted"]
    return H.recheck(accepted, F.REGISTERS, F.state_entries(), F.PROJECT_ENTRIES,
                     F.CONFIRMATIONS if confirmations is None else confirmations)


class TestB12_21(B12Case):
    """B12.21 The blind draw excludes development IDs, keeps a non-energy and a local slot and quarantines reuse."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["plan"]["excluded"], [F.T2, F.T1])
        self.assertEqual(out["plan"]["slots"], {"non-energy": "SYN-HM-2026-03", "local": "SYN-ULB-GNT-2026-21",
                                                "general": ["SYN-WR-2026-11", "SYN-ZP-GNT-2026-04"]})
        self.assertEqual((out["check"]["quarantined"], out["check"]["missing"]), ([], []))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(insert_training=True)
        self.assertEqual(out["check"]["quarantined"], [F.T1])
        self.assertEqual(out["check"]["accepted"], original["check"]["accepted"])
        self.assertEqual(out["check"]["requirements"], {"non-energy": True, "local": True})
        self.assertEqual(out["plan"]["slots"]["non-energy"], original["plan"]["slots"]["non-energy"])
        energy_only = [r for r in F.REGISTERS if r["sector"] == "energy"]
        bare = H.accept_draw(H.draw_holdout(energy_only, F.DEVELOPMENT, F.SEED), energy_only, F.DEVELOPMENT)
        self.assertEqual(bare["missing"], ["local", "non-energy"])

    def test_a_replay(self):
        again = self.assert_replay("b12-21", run_21, D21)
        self.assertEqual(again["check"]["quarantined"], [])


class TestB12_22(B12Case):
    """B12.22 Differing references merge only with a positive package confirmation; an unrelated package never merges."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual(out["pairs"], [{"state": "ST-1", "project": "PO-1", "decision": "merged",
                                         "basis": "confirmed:XREF-SYN-1"},
                                        {"state": "ST-2", "project": "PO-2", "decision": "merged",
                                         "basis": "same-reference"}])
        held = run_22(confirmations=[])
        self.assertEqual((held["pairs"][0]["reason"], held["merged"], held["separate"]),
                         ("needs-confirmation", 1, ["PO-1", "ST-1"]))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(unrelated=True)
        self.assertEqual(out["pairs"][0], {"state": "ST-1", "project": "PO-1", "decision": "kept-separate",
                                           "reason": "package-differs"})
        self.assertEqual((out["merged"], out["separate"]), (1, ["PO-1", "ST-1"]))
        self.assertEqual(out["pairs"][1], original["pairs"][1])

    def test_a_replay(self):
        again = self.assert_replay("b12-22", run_22, D22)
        self.assertEqual(again["merged"], 2)


class TestB12_23(B12Case):
    """B12.23 Results trace back to invitations; an award-only or after-close discovery is historical, never timely."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual((out["timely"], out["absent"]), (["INV-SYN-1", "INV-SYN-2"], ["INV-SYN-3"]))
        self.assertEqual((out["invitations"]["INV-SYN-2"]["delay_days"], out["invitations"]["INV-SYN-2"]["inventory"]),
                         (2, "open"))
        self.assertEqual(out["invitations"]["INV-SYN-3"]["reasons"], ["result-only", "after-close"])
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(award_date=True)
        late = out["invitations"]["INV-SYN-2"]
        self.assertEqual((late["inventory"], late["delay_days"], late["reasons"]),
                         ("historical", 35, ["result-only", "after-close"]))
        self.assertEqual(out["timely"], ["INV-SYN-1"])
        self.assertEqual(out["invitations"]["INV-SYN-1"], original["invitations"]["INV-SYN-1"])
        listed_late = H.trace_results(F.RESULTS, F.INVITATIONS,
                                      dict(F.discoveries(), **{"INV-SYN-2": {"first": "2026-10-20", "via": "listing"}}))
        self.assertEqual(listed_late["invitations"]["INV-SYN-2"]["reasons"], ["after-close"])

    def test_a_replay(self):
        again = self.assert_replay("b12-23", run_23, D23)
        self.assertEqual(len(again["timely"]), 2)


class TestB12_24(B12Case):
    """B12.24 A recovered overlapping window keeps the newer extension and emits exactly one change event."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual(out["events"], [{"tender": F.T1, "revision": 1, "from": "2025-12-14T18:00",
                                          "to": "2025-12-22T18:00"}])
        self.assertEqual(out["skipped"], [{"tender": F.T1, "revision": 0, "reason": "duplicate"}])
        self.assertEqual(out["store"][F.T1]["close"], "2025-12-22T18:00")
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(original_last=True)
        self.assertEqual(out["store"], original["store"])
        self.assertEqual(out["events"], original["events"])
        self.assertEqual(out["skipped"], [{"tender": F.T1, "revision": 0, "reason": "older-than-stored"}])
        self.assertEqual(out["store"][F.T2], F.RESTART_STORE[F.T2])
        again = H.replay_window(out["store"], F.window(True))
        self.assertEqual((again["events"], again["store"]), ([], out["store"]))
        clash = [dict(F.ORIGINAL_NOTICE, close="2025-12-15T18:00")]
        self.assertEqual(self.rejected(H.replay_window, F.RESTART_STORE, clash).reason, "revision-conflict")

    def test_a_replay(self):
        again = self.assert_replay("b12-24", run_24, D24)
        self.assertEqual(len(again["events"]), 1)


class TestB12_25(B12Case):
    """B12.25 Direct AP credit needs a portal invitation and a verified event; issuer PDFs alone qualify nothing."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual((out["direct"], out["issuer_only"], out["portal_qualified"]), (["APGENCO"], ["APCRDA"], True))
        self.assertEqual(out["rows"]["APGENCO"]["events"], ["REV-993206-1"])
        self.assertEqual(out["rows"]["Water Resources Circle Guntur"]["credit"], "none")
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(drop_apgenco=True)
        row = out["rows"]["APGENCO"]
        self.assertEqual((row["credit"], row["files"], row["files_complete"]), ("issuer-only", 2, True))
        self.assertEqual((out["direct"], out["portal_qualified"]), ([], False))
        self.assertEqual(out["rows"]["APCRDA"], original["rows"]["APCRDA"])

    def test_a_replay(self):
        again = self.assert_replay("b12-25", run_25, D25)
        self.assertTrue(again["portal_qualified"])


class TestGroupB12_5(B12Case):
    """B12-5 Each accepted non-energy notice is rechecked through a second route; only a confirmed match counts."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual(out["confirmed"], ["SYN-WR-2026-11"])
        self.assertEqual(out["rechecks"]["SYN-WR-2026-11"], {"sector": "water", "first_route": "portal",
                                                            "second_route": "PO-1", "basis": "confirmed:XREF-SYN-1",
                                                            "state": "confirmed-second-route"})
        self.assertEqual(out["rechecks"]["SYN-HM-2026-03"]["state"], "no-second-route")
        self.assertEqual(sorted(out["rechecks"]), ["SYN-HM-2026-03", "SYN-ULB-GNT-2026-21", "SYN-WR-2026-11",
                                                   "SYN-ZP-GNT-2026-04"])
        self.assertEqual(run_g5(confirmations=[])["confirmed"], [])
        self.assert_replay("b12-g5", run_g5, DG5)
