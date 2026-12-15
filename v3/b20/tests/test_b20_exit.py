"""B20 exit (offline): every Bihar district start, a direct eProc2 notice and change, BSPTCL and Muzaffarpur cases,
UP, MP and Chhattisgarh register audits, and the rollback that withholds only failed channels."""
from v3.b20 import exit_check as X
from v3.b20 import fixtures as F
from v3.b20.common import digest
from v3.b20.tests.base import B20Case

DEXIT = "71d525c2cbcf05297cc1ff6fec29b3dd03d8d1f6a62247bf7a744d34cce2715f"


class TestExitB20(B20Case):
    """B20-exit Offline exit on synthetic captures; real windows, notices and registers remain field evidence."""

    def run_exit(self, ledger=None, **kwargs):
        return X.exit_check(F.exit_parts(**kwargs), ledger or self.ledger())

    def test_exit_offline(self):
        out, receipt = self.run_exit()
        self.assertEqual(receipt, "written")
        self.assertEqual(out["checks"], {"bihar_38_districts": True, "direct_eproc2_chain": True,
                                         "buyer_site_not_eproc2_coverage": True, "bsptcl_case": True,
                                         "muzaffarpur_case": True, "up_registers_audited": True,
                                         "mp_registers_audited": True, "cg_registers_audited": True})
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["districts"], {"count": 38, "checks": 76, "available": 38, "counts": {
            "current": {"board": 38}, "archive": {"board": 37, "unavailable": 1}}})
        self.assertEqual(out["bsptcl"]["nit46_deadline"], "2026-12-21T15:00")
        self.assertEqual((out["up_outside_state"], out["mp_records"], out["cg_route_gaps"]),
                         (["LDA/EE-5/2026-27/121"], 2, []))
        self.assertEqual(out["cg_repost_buyers"], {"NPNB/PWD/2026/112": "Municipal Corporation Bilaspur"})
        self.assertEqual(out["withheld"], ["district:Sheohar:archive:unavailable"])
        self.assertEqual(digest(out), DEXIT)

    def test_exit_rollback(self):
        original, _ = self.run_exit()
        out, receipt = self.run_exit(deny_amendment="AMD-02", silent_archive="Muzaffarpur")
        self.assertEqual(receipt, "written")
        self.assertFalse(out["offline_pass"])
        self.assertEqual({k for k, v in out["checks"].items() if not v}, {"direct_eproc2_chain", "muzaffarpur_case"})
        self.assertEqual(out["withheld"], ["district:Muzaffarpur:archive:returns-current",
                                           "district:Sheohar:archive:unavailable", "eproc2:amendments:denied",
                                           "eproc2:direct-chain"])
        self.assertEqual(out["available_districts"], original["available_districts"])
        self.assertEqual(len(out["available_districts"]), 38)
        self.assertEqual(out["eproc2"]["change_coverage"], "unproven")
        for key in ("bsptcl", "up_outside_state", "mp_records", "cg_route_gaps", "cg_repost_buyers",
                    "local_omissions"):
            self.assertEqual(out[key], original[key])

    def failed(self, edit):
        """Run the exit on original parts after one edit; return the output and the set of checks that went False."""
        parts = F.exit_parts()
        edit(parts)
        out, _ = X.exit_check(parts, self.ledger())
        return out, {k for k, v in out["checks"].items() if not v}

    def test_exit_each_check_can_fail(self):
        original, _ = self.run_exit()
        madhubani = next(d["key"] for d in F.bihar_roster() if d["label"] == "Madhubani")
        chain = {"notice": F.EPROC2_CHAIN["notice"], "change": dict(F.EPROC2_CHAIN["change"], id="AMD-09")}
        district_copy = [n for n in F.cg_notices("2026-12-03") if n["host"] != "district-site"]
        cases = {
            "bihar_38_districts": lambda p: p["bihar"].update(observations=[
                o for o in p["bihar"]["observations"] if (o["district"], o["kind"]) != (madhubani, "archive")]),
            "direct_eproc2_chain": lambda p: p["bihar"].update(chain=chain),
            "bsptcl_case+buyer_site_not_eproc2_coverage": lambda p: p["bihar"].update(
                events=[e for e in F.bsptcl_events() if e["id"] != "EV-46-EXT"]),
            "up_registers_audited": lambda p: p["up"]["registers"].pop("state"),
            "mp_registers_audited": lambda p: p["mp"]["inventory"].update(queries=F.mp_queries("MP-WRD")),
            "cg_registers_audited": lambda p: p["cg"]["copies"].update(notices=district_copy),
            "cg_registers_audited+undated": lambda p: p["cg"]["route"].update(start="2026-12"),
        }
        outs = {}
        for name, edit in cases.items():
            with self.subTest(name):
                out, failed = self.failed(edit)
                self.assertEqual(failed, set(name.split("+")) - {"undated"})
                self.assertFalse(out["offline_pass"])
                self.assertEqual(out["available_districts"], original["available_districts"])
                outs[name] = out
        self.assertIn("district:Madhubani:archive:not-observed", outs["bihar_38_districts"]["withheld"])
        self.assertEqual(outs["direct_eproc2_chain"]["withheld"],
                         ["district:Sheohar:archive:unavailable", "eproc2:direct-chain"])
        self.assertEqual(outs["direct_eproc2_chain"]["eproc2"], original["eproc2"])
        self.assertEqual(outs["bsptcl_case+buyer_site_not_eproc2_coverage"]["bsptcl"]["nit46_deadline"],
                         "2026-12-10T15:00")
        self.assertEqual(outs["up_registers_audited"]["up_outside_state"], [])
        self.assertEqual(outs["mp_registers_audited"]["mp_records"], 2)
        self.assertEqual(outs["cg_registers_audited"]["cg_repost_buyers"], {})
        self.assertEqual(outs["cg_registers_audited"]["cg_route_gaps"], original["cg_route_gaps"])
        again, _ = self.run_exit()
        self.assertEqual(digest(again), DEXIT)

    def test_exit_replay(self):
        ledger = self.ledger()
        first, r1 = self.run_exit(ledger)
        before = ledger.bytes()
        again, r2 = self.run_exit(ledger)
        self.assertEqual((r1, r2), ("written", "duplicate"))
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(ledger.bytes(), before)
        self.assertEqual(len(ledger.rows()), 1)
