"""B02 exit (offline version): trace a central and a state case and open 13 separate target files."""
import tempfile

from v3.b02 import fixtures as F
from v3.b02 import verify as V
from v3.b02.common import digest
from v3.b02.tests.base import B02Case

DX = "1a591c1cd1d242120dcff3495d8f4b98e2c6860daf918cc1b83db83a527a2595"


def run_exit(drop_unit=False):
    with tempfile.TemporaryDirectory() as out:
        files = V.write_reports(F.TARGETS, F.route_evidence(drop_unit), out)
        reports = V.read_reports(out)
    return {"traces": [V.trace_case(c) for c in F.trace_cases()],
            "references": {k: V.match_reference(*p) for k, p in F.reference_pairs().items()},
            "deadline": V.bind_display(*F.display_pairs(extend=True)["D-045"]),
            "files": files, "b03": V.b03_readiness(reports)}


class TestExitB02(B02Case):
    """B02-exit A central and a state case trace end to end; each of 13 targets proceeds on its own evidence."""

    def test_exit(self):
        out = run_exit()
        self.assertEqual([t["status"] for t in out["traces"]], ["linked", "linked"])
        self.assertTrue(out["references"]["P1"]["match"])
        self.assertEqual(out["deadline"]["deadline"], "2026-12-18T15:00+05:30")
        self.assertEqual(sorted(out["files"]), [t["slug"] for t in F.TARGETS])
        self.assertEqual(sorted(k for k, v in out["b03"].items() if v == "proceed"),
                         ["01-cpwd", "02-nhai", "07-up", "12-karnataka"])
        self.assertEqual(out["b03"]["03-railways"], "hold:change")
        self.assertEqual(digest(out), DX)
        dropped = run_exit(drop_unit=True)
        self.assertEqual(dropped["b03"]["03-railways"], "hold:ireps-unit,change")
        self.assertEqual({k: v for k, v in dropped["b03"].items() if k != "03-railways"},
                         {k: v for k, v in out["b03"].items() if k != "03-railways"})
        self.assert_replay("exit-b02", run_exit, DX)
