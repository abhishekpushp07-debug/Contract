"""B11 exit (offline): direct eProc2 chain, utility, district and municipal cross-checks and the exception register."""
from v3.b11 import exit_check as X
from v3.b11 import fixtures as F
from v3.b11.common import digest
from v3.b11.tests.base import B11Case

DX = "7c7d627043a25f44227b227dadef60620daa791b4a6941714ef8ce0e03fa318f"


class TestExitB11(B11Case):
    """B11-exit Every department, delegated unit and unresolved route is accounted for; a district-only chain is limited."""

    def test_exit(self):
        out = X.run()
        self.assertEqual((out["direct_chain"], out["chain_departments"], out["verdict"]),
                         (True, ["ENERGY"], "chain-and-cross-checks"))
        self.assertEqual(out["utility"], {"changed_lots": [F.NIT46 + "#01", F.NIT46 + "#02"], "late_alert": False,
                                          "lead_min": 75, "bids_changed": [F.GEM_ID]})
        self.assertEqual(out["district"], {"covered": 112, "held": 0, "missing": 2, "total": 114})
        self.assertEqual(out["municipal"], ["company:CO-SYN-U41000BR", "company:CO-SYN-U75100BR",
                                            "municipal:LB-SYN-0101"])
        self.assertEqual(out["accounted"], {"departments": 46, "units": 59, "routes": 115})
        self.assertEqual(len(out["register"]), 46 + 59)
        kinds = {}
        for item in out["exceptions"]:
            kinds.setdefault((item["kind"], item["reason"]), []).append(item["id"])
        self.assertEqual(kinds[("unit", "no-assigning-order")], ["ORG-59"])
        self.assertEqual(kinds[("district-route", "missing")], ["Arwal|archive", "Sheohar|archive"])
        self.assertEqual(kinds[("department", "limited:missing-eproc2-revision")], ["BCD"])
        self.assertEqual(kinds[("department", "limited:missing-eproc2-call,missing-eproc2-revision")], ["RWD"])
        self.assertEqual(len(kinds[("department", "no-evidence")]), 43)
        listed = [(item["kind"], item["id"]) for item in out["exceptions"]]
        self.assertEqual((len(listed), len(set(listed))), (48, 48))
        self.assertEqual(digest(out), DX)

        limited = X.run(drop_direct=True)
        self.assertEqual((limited["direct_chain"], limited["verdict"]), (False, "limited"))
        self.assertIn({"kind": "department", "id": "ENERGY", "reason": "limited:missing-eproc2-revision"},
                      limited["exceptions"])
        self.assertEqual(limited["utility"], out["utility"])
        gap = X.run(gap=True)
        self.assertEqual((gap["direct_chain"], gap["verdict"]), (False, "limited"))
        self.assertIn({"kind": "eproc2-route", "id": F.EPROC2, "reason": "http-503"}, gap["exceptions"])
        self.assertEqual(gap["district"], out["district"])

        self.assert_replay("b11-exit", X.run, DX)
