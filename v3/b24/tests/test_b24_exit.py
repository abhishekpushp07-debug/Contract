"""B24 exit (offline): government and local routes per jurisdiction, an island delivery, authorities and scripts."""
from v3.b24 import exit_check as X
from v3.b24 import fixtures as F
from v3.b24.common import digest
from v3.b24.tests.base import B24Case

DX = "bad5880ef77658881bd566b2ba9697600fa391a22741c882324502449aad82d0"


def run_exit(**changes):
    return X.run(F.exit_fixture(**changes))


class TestExitB24(B24Case):
    """B24-exit Verify a local and a government route per jurisdiction and keep authorities and scripts distinct."""

    def test_a_original(self):
        out = run_exit()
        self.assertEqual(out["status"], "offline-verified")
        self.assertEqual(out["gaps"], [])
        self.assertEqual({(j, k): v["status"] for j, kinds in out["routes"].items() for k, v in kinds.items()},
                         {(j, k): "verified" for j in X.JURISDICTIONS for k in X.KINDS})
        self.assertEqual(out["routes"]["AN"]["local"]["evidence"],
                         {"ref": "SYN-SVPMC/ENGG/17/2026-27", "published_on": "2026-11-09"})
        self.assertEqual(out["island_delivery"]["assigned"], [("SYN-AN-HS/SUP/09/2026-27", "Little Andaman"),
                                                              ("SYN-AN-HS/SUP/10/2026-27", "Car Nicobar")])
        self.assertEqual(out["island_delivery"]["schedule"][0],
                         ("CN-1", "SYN Medical Store, Sri Vijaya Puram", "South Andaman", "SYN Depot, Chennai"))
        self.assertEqual(out["authorities"]["wb_buyers"], ["SYN-WB-CITYCORP", "SYN-WB-DEVAUTH"])
        self.assertEqual(out["authorities"]["jh_outside"], ["SYN-COALSUB-RANCHI-AREA"])
        self.assertEqual(out["scripts"], {"bn": ["১৮/১১/২০২৬", "২৬/১১/২০২৬"], "or": "୧୫.୧୨.୨୦୨୬"})
        self.assertEqual(digest(out), DX)

    def test_b_changed(self):
        original = run_exit()
        out = run_exit(an_login=True)
        self.assertEqual((out["status"], out["gaps"]), ("incomplete", ["AN/government"]))
        self.assertEqual((out["routes"]["AN"]["government"]["access"], out["routes"]["AN"]["government"]["reason"]),
                         ("unverified", "login-screen"))
        self.assertEqual(out["routes"]["AN"]["local"], original["routes"]["AN"]["local"])
        for area in ("JH", "OD", "WB"):
            self.assertEqual(out["routes"][area], original["routes"][area])
        withdrawn = run_exit(withdraw=("OD-local",))
        self.assertEqual(withdrawn["gaps"], ["OD/local"])
        self.assertEqual(withdrawn["routes"]["OD"]["local"]["rights"], {"link": "pending", "metadata": "pending"})
        rollback = run_exit(drop_destination=True)
        self.assertEqual(rollback["island_delivery"]["unresolved"], ["SYN-AN-HS/SUP/09/2026-27"])
        self.assertEqual(rollback["island_delivery"]["assigned"], [("SYN-AN-HS/SUP/10/2026-27", "Car Nicobar")])

    def test_a_replay(self):
        again = self.assert_replay("b24-exit", run_exit, DX, between=lambda: run_exit(an_login=True))
        self.assertEqual(again["status"], "offline-verified")
