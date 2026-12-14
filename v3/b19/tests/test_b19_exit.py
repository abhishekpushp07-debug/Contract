"""B19 exit (offline): direct chain, both training IDs, separate department, district and utility checks, transition."""
from v3.b19 import exit_check as X
from v3.b19 import fixtures as F
from v3.b19.tests.base import B19Case

DX = "413d36049517e734448702711645bf30b578249e885c08bd3a33f0d2b9ec23e8"


class TestExitB19(B19Case):
    """B19-exit The offline chain holds on synthetic inputs and every department, delegated unit and route is listed."""

    def run_exit(self, **kwargs):
        return X.run(self.tmpdir(), **kwargs)

    def test_a_original(self):
        out = self.run_exit()
        self.assertEqual((out["verdict"], out["failed"]), ("offline-complete", []))
        self.assertEqual(out["chain"]["trace"]["tender_id"], F.KAKDWIP_ID)
        self.assertEqual((out["chain"]["trace"]["memo"], out["chain"]["trace"]["nit"]), (F.KAKDWIP_MEMO, F.KAKDWIP_NIT))
        self.assertEqual(out["chain"]["tender"]["original"], {"submission": "2026-12-16T14:00",
                                                              "technical_opening": "2026-12-18T11:00"})
        self.assertEqual(out["chain"]["tender"]["current"], {"submission": "2026-12-23T14:00",
                                                             "technical_opening": "2026-12-26T11:00"})
        self.assertEqual(sorted(out["training"]), [F.NSTIAM_ID, F.TRAINING_B_ID])
        self.assertEqual(out["checks"]["departmental"]["departments"], 54)
        self.assertEqual(out["checks"]["district"], {"districts": 23, "other_authority": []})
        self.assertEqual(out["checks"]["utility"], {"WBSEDCL/KKD/643": ["cancellation", "extension", "nit"],
                                                    "WBSEDCL/KKD/644": ["cancellation", "extension", "nit"]})
        self.assertEqual(out["transition"], {"named": ["AUTH-WBSEDCL"], "moved": ["AUTH-WBSEDCL"], "unverified": []})
        self.assertEqual(len(out["departments"]), 54)
        self.assertEqual(out["delegated"]["units"]["AUTH-WBSEDCL"], ["Kakdwip Division", "Rampurhat Division"])
        self.assertEqual(out["delegated"]["offices"], {"WBSEDCL": 27, "IRRIGATION": 12})
        for item, why in (("RT-WBSEDCL-FILES", "exception:next-verification 2026-12-15"),
                          ("wbsdc-eproc.invalid", "host:unverified"), ("DIST-RPHD-38", "reference:tie"),
                          (F.NSTIAM_CHAIN, "buyer-chain:no-cited-office-record"),
                          ("dept:" + F.ID["Judicial"], "coverage:untested"), ("district:Jhargram/en", "missing-tender-route"),
                          ("AUTH-SYN-DPL", "affiliation:unsupported-evidence:website-footer")):
            self.assertIn(why, out["unresolved"][item])
        self.assertEqual(len(out["unresolved"]), 15)
        self.assertEqual(out["digest"], DX)

    def test_b_changed(self):
        original = self.run_exit()
        kolkata = self.run_exit(kolkata_redirect=True)
        self.assertEqual((kolkata["verdict"], kolkata["failed"]), ("limited", ["district_check"]))
        self.assertEqual(kolkata["checks"]["district"]["other_authority"], [("Kolkata", "en"), ("Kolkata", "bn")])
        self.assertEqual((kolkata["checks"]["departmental"], kolkata["checks"]["utility"]),
                         (original["checks"]["departmental"], original["checks"]["utility"]))
        self.assertEqual(kolkata["chain"], original["chain"])
        mover = self.run_exit(extra_mover=True)
        self.assertEqual((mover["verdict"], mover["failed"]), ("limited", ["transition_scope"]))
        self.assertEqual(mover["transition"]["moved"], ["AUTH-WBSEDCL"])
        self.assertIn("transition:co-listed-without-dated-notice", mover["unresolved"][F.IRRIGATION])
        self.assertEqual(mover["training"], original["training"])

    def test_a_replay(self):
        first = self.run_exit()
        ledger = self.ledger()
        self.assertEqual(ledger.put("b19-exit", first), "written")
        before = ledger.bytes()
        again = self.run_exit()
        self.assertEqual(again["digest"], first["digest"])
        self.assertEqual(ledger.put("b19-exit", again), "duplicate")
        self.assertEqual(ledger.bytes(), before)
