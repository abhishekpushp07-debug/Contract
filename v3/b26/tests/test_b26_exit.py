"""B26 exit (offline): state and UT issuers, island supply, separated UT districts and a language cross-check."""
from v3.b26 import exit_check as X
from v3.b26 import fixtures as F
from v3.b26.common import digest
from v3.b26.tests.base import B26Case

DX = "1d9daf08bc9d9e82f02c7b0952c6cef73469fede41c4dd4d6c97c84cd077a9d4"


def run_exit(**changes):
    return X.run(F.exit_fixture(**changes))


class TestExitB26(B26Case):
    """B26-exit Verify state and UT issuers with island supply, separated UT districts and a regional-language check."""

    def test_a_original(self):
        out = run_exit()
        self.assertEqual((out["status"], out["gaps"], out["problems"]), ("offline-verified", [], []))
        self.assertEqual({a: (v["issuer"], v["status"]) for a, v in out["issuers"].items()},
                         {"KL": ("SYN-KL-GP-0712", "verified"), "LD": ("SYN-LD-DPSA", "verified"),
                          "PY": ("SYN Public Works Department", "verified"), "TN": ("SYN-TN-WATER-BOARD", "verified")})
        self.assertEqual(out["island_supply"], {"destination": "Kavaratti", "legs": 2,
                                                "origin": "SYN Mainland Transit Depot, Kozhikode",
                                                "roles": {"buyer": "KL", "consignee": "LD", "dispatch": "KL"}})
        self.assertEqual(out["separated_districts"], {"Karaikal": "PY", "Mahe": "PY", "Yanam": "PY"})
        self.assertEqual(out["mahe_site"]["jurisdiction"], "PY")
        self.assertEqual((out["language"]["malayalam"], out["language"]["english"], out["language"]["status"]),
                         ("2026-12-14T15:00", "2026-12-14T15:00", "consistent"))
        self.assertEqual(out["rollback"], [])
        self.assertEqual(digest(out), DX)

    def test_b_changed(self):
        original = run_exit()
        out = run_exit(withdraw=(("LD", "link"),))
        self.assertEqual((out["status"], out["gaps"]), ("incomplete", ["LD"]))
        self.assertEqual(out["issuers"]["LD"]["rights"], {"link": "deny", "metadata": "allow"})
        for area in ("KL", "PY", "TN"):
            self.assertEqual(out["issuers"][area], original["issuers"][area])
        self.assertEqual(out["island_supply"], original["island_supply"])
        stale = run_exit(en_closing="12/12/2026 15:00")
        self.assertEqual((stale["language"]["status"], stale["problems"]), ("mismatch-review", ["language-cross-check"]))
        rollback = run_exit(drop_mahe_district=True)
        self.assertEqual(rollback["rollback"], [{"label": "SYN Government Hospital, Mahe", "jurisdiction": None,
                                                 "inference": "suppressed"}])
        self.assertEqual(rollback["problems"], ["mahe-site-unmapped"])
        self.assertEqual(rollback["separated_districts"], original["separated_districts"])

    def test_a_replay(self):
        again = self.assert_replay("b26-exit", run_exit, DX, between=lambda: run_exit(withdraw=(("LD", "link"),)))
        self.assertEqual(again["status"], "offline-verified")
