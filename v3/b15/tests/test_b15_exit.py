"""B15 exit (offline): direct DJB chain, DJB multi-reference join, municipal quotation, Union filter and full register."""
from v3.b15 import exit_check as X
from v3.b15 import fixtures as F
from v3.b15.common import digest
from v3.b15.tests.base import B15Case

DX = "9b527a018e7b87a65f0d2543e391db559fe060043fd959a0c54c6de74d8e187f"


class TestExitB15(B15Case):
    """B15-exit Every department, delegated unit and unresolved route is accounted for; a missing leg makes it limited."""

    def test_exit(self):
        out = X.run()
        self.assertEqual(out["verdict"], "chain-join-quotation")
        self.assertEqual(out["direct"], {"directory": "Delhi Jal Board", "type": "statutory-body",
                                         "basis": "NIT 05 (2026-27)", "group": "gnctd", "portal_id": F.DJB_ID,
                                         "issuer": "Delhi Jal Board", "submission": "2026-10-30T15:00:00+05:30",
                                         "technical_opening": "2026-10-30T15:30:00+05:30", "state": "proven"})
        self.assertEqual(out["join"], {"state": "proven", "listings": ["L-PORTAL", "L-BOARD", "L-RFP"], "error": None,
                                       "references": {"nit": "NIT 05 (2026-27)", "rfp": "DJB/IT-RFP/2026-27/03",
                                                      "portal_id": F.DJB_ID}})
        self.assertEqual((out["quotation"]["state"], out["quotation"]["council"]["mode"],
                          out["quotation"]["etender"]["mode"]), ("proven", "physical", "online"))
        self.assertEqual(out["union_filter"], {"independent": True, "gnctd_delhi": ["N-DJB"],
                                               "union": ["N-POL", "N-POL-2"],
                                               "delhi_worksite": ["N-DJB", "N-MCD", "N-POL"]})
        self.assertEqual(out["accounted"], {
            "directory_bodies": 182, "unclassified": 3,
            "by_type": {"department": 47, "directorate": 42, "statutory-body": 42, "hospital": 3,
                        "training-institute": 1, "other-office": 44},
            "delegated": {"health": 3, "education": 5, "districts": 3, "rfq_branches": 3},
            "buyer_groups": {"gnctd": 5, "municipal": 2, "union": 1, "unresolved": 1}})
        self.assertEqual(sum(out["accounted"]["by_type"].values()) + out["accounted"]["unclassified"], 182)
        kinds = {}
        for item in out["exceptions"]:
            kinds.setdefault((item["kind"], item["reason"]), []).append(item["id"])
        self.assertEqual(kinds[("unclassified-office", "no-charter-evidence")], ["ACAD-HI", "SYN-OFF-077", "SYN-OFF-151"])
        self.assertEqual(kinds[("alias-pair", "identity-unproven")], ["ACAD-EN+ACAD-HI"])
        self.assertEqual(kinds[("buyer", "jurisdiction-unresolved")], ["SYN-UNK"])
        self.assertEqual(kinds[("portal-list", "no-dated-list")], ["2026-12-07"])
        self.assertEqual(kinds[("directory-office", "not-on-portal")], ["GTBH", "TRANSPORT"])
        self.assertEqual(kinds[("low-value-service", "dormant")], ["lvt.syn-delhi.invalid"])
        self.assertEqual(kinds[("ndmc-notice", "acronym-only")], ["NN-3"])
        self.assertEqual(len(kinds[("district", "coverage-unresolved")]), 8)
        listed = [(item["kind"], item["id"]) for item in out["exceptions"]]
        self.assertEqual((len(listed), len(set(listed))), (23, 23))
        self.assertEqual(digest(out), DX)

        unsigned = X.run(unsigned=True)
        self.assertEqual((unsigned["verdict"], unsigned["join"]["state"], unsigned["join"]["error"]),
                         ("limited", "incomplete", "unsigned-source"))
        self.assertEqual((unsigned["direct"], unsigned["exceptions"]), (out["direct"], out["exceptions"]))
        online = X.run(quotation_online=True)
        self.assertEqual((online["verdict"], online["quotation"]["state"]), ("limited", "incomplete"))
        police = X.run(police_unlinked=True)
        self.assertEqual((police["verdict"], police["union_filter"]["independent"], police["union_filter"]["union"]),
                         ("limited", False, []))
        self.assertIn({"kind": "buyer", "id": "POLICE", "reason": "jurisdiction-unresolved"}, police["exceptions"])

        self.assert_replay("b15-exit", X.run, DX)
