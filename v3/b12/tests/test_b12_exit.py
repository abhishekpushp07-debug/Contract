"""B12 exit (offline): direct AP invitation and event, a non-energy second route, a local comparison and accounting."""
from v3.b12 import exit_check as X
from v3.b12 import fixtures as F
from v3.b12.common import digest
from v3.b12.tests.base import B12Case

DX = "bce10cf757f8713ebf605e8b8d4f00e2364a9a7c23cc0194a70085ab56898940"


class TestExitB12(B12Case):
    """B12-exit The register covers all units and routes; losing any of the three legs downgrades to limited."""

    def test_exit(self):
        out = X.run()
        self.assertEqual(out["verdict"], "direct-chain-and-cross-checks")
        self.assertEqual(out["direct"], {"buyers": ["APGENCO"], "events": ["REV-993206-1"], "route": "verified-listing",
                                         "ok": True})
        self.assertEqual(out["non_energy"], ["SYN-WR-2026-11"])
        self.assertEqual(out["local"], {"archive_matches": ["KRI-SYN-2026-012", "KRI-SYN-2026-031"], "offices": 4,
                                        "ok": True})
        self.assertEqual(out["accounted"], {"departments": 17, "budget_rows": 2, "delegated_units": 4,
                                            "local_offices": 4})
        self.assertEqual(len(out["register"]), 27)
        listed = [(e["kind"], e["id"]) for e in out["exceptions"]]
        self.assertEqual((len(listed), len(set(listed))), (9, 9))
        self.assertIn({"kind": "route", "id": F.EPROC + "/export/daily", "reason": "usage-no_grant"}, out["exceptions"])
        self.assertIn({"kind": "listing-row", "id": "SYN-1007475", "reason": "station-unresolved"}, out["exceptions"])
        self.assertEqual(digest(out), DX)

        login = X.run(login=True)
        self.assertEqual((login["verdict"], login["direct"]["ok"]), ("limited", False))
        self.assertIn({"kind": "route", "id": F.EPROC + "/public/tenders", "reason": "login-handoff"},
                      login["exceptions"])
        self.assertEqual(login["accounted"], out["accounted"])
        issuer_only = X.run(drop_direct=True)
        self.assertEqual((issuer_only["verdict"], issuer_only["direct"]["buyers"]), ("limited", []))
        self.assertIn({"kind": "buyer", "id": "APGENCO", "reason": "credit-issuer-only"}, issuer_only["exceptions"])
        self.assertEqual(issuer_only["local"], out["local"])

        no_second = X.run(confirmations=[])
        self.assertEqual((no_second["verdict"], no_second["non_energy"], no_second["direct"]["ok"],
                          no_second["local"]["ok"]), ("limited", [], True, True))
        self.assertIn({"kind": "non-energy", "id": "SYN-WR-2026-11", "reason": "no-second-route"},
                      no_second["exceptions"])
        self.assertEqual(no_second["accounted"], out["accounted"])
        no_local = X.run(copies={})
        self.assertEqual((no_local["verdict"], no_local["direct"]["ok"], no_local["non_energy"]),
                         ("limited", True, ["SYN-WR-2026-11"]))
        self.assertEqual(no_local["local"], {"archive_matches": [], "offices": 4, "ok": False})
        self.assertEqual(no_local["register"], out["register"])

        self.assert_replay("b12-exit", X.run, DX)
