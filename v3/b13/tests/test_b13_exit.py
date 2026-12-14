"""B13 exit (offline): direct UP tender and change, ad-first audit, physical bid control and unresolved roster register."""
from v3.b13 import exit_check as X
from v3.b13 import fixtures as F
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

DX = "2459fb6785c5f20b1c5f611e02448505955317342f26c6a319142c2fcc722b11"


class TestExitB13(B13Case):
    """B13-exit Every department, delegated unit and unresolved route is accounted for; a missing leg makes it limited."""

    def test_exit(self):
        out = X.run()
        self.assertEqual(out["verdict"], "chain-audit-and-physical")
        self.assertEqual(out["direct"], {"tender": F.TENDER, "changed_lots": [F.TENDER + "#1", F.TENDER + "#2"],
                                         "alerts": [F.TENDER + "#1", F.TENDER + "#2"]})
        self.assertEqual(out["ad_first"], {"ad": "AD-SYN-0101", "authority": "NOIDA", "department": "IIDD",
                                           "etender": "2026_SYN_NOIDA_700077_1",
                                           "close": {"ad": "2026-12-05T15:00", "etender": "2026-12-05T15:00"},
                                           "close_state": "consistent", "state": "matched"})
        self.assertEqual(out["physical"], {"ad": "AD-SYN-0102", "mode": "physical", "queue": "sealed",
                                           "bid_close": "2026-12-08T15:00"})
        self.assertEqual(out["roster_differences"], {"UP01": 0, "UP02": 20, "UP03": 1, "portal": 1})
        self.assertEqual(out["department_count"], 12)
        self.assertEqual(out["accounted"], {"departments": 12, "authorities": 6, "local_bodies": 8, "routes": 27})
        self.assertEqual(len(out["register"]), 12 + 6 + 8)
        kinds = {}
        for item in out["exceptions"]:
            kinds.setdefault((item["kind"], item["reason"]), []).append(item["id"])
        self.assertEqual(kinds[("channel", "no-link")], ["GIDA:archive"])
        self.assertEqual(kinds[("channel", "notice-not-permitted")], ["YEIDA:submission"])
        self.assertEqual(kinds[("index", "homepage-eoi-not-indexed")], [F.VINDHYA])
        self.assertEqual(kinds[("sector-office", "dated-exception")], ["SYN-OFF-RD-DRDA-LKO"])
        self.assertEqual(kinds[("UP03", "pending-documentary")], ["096"])
        self.assertEqual(len(kinds[("UP02", "no-roster-match")]), 20)
        listed = [(item["kind"], item["id"]) for item in out["exceptions"]]
        self.assertEqual((len(listed), len(set(listed))), (26, 26))
        self.assertEqual(digest(out), DX)

        limited = X.run(drop_change=True)
        self.assertEqual((limited["verdict"], limited["direct"]["changed_lots"]), ("limited", []))
        self.assertEqual(limited["ad_first"], out["ad_first"])
        online = X.run(physical_online=True)
        self.assertEqual((online["verdict"], online["physical"]["queue"]), ("limited", "electronic"))
        self.assertEqual(online["exceptions"], out["exceptions"])

        self.assert_replay("b13-exit", X.run, DX)
