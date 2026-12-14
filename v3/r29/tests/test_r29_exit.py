"""R29 exit (offline): national, Bihar and another state's notice from one edition, lot scope and handoff."""
import json
import os
import unittest

from v3.r29 import archive as A
from v3.r29.core import digest

EXPECTED = {"national": ("iitk-boundary-38", "works", "Indian Institute of Technology Kanpur"),
            "bihar": ("bsbccl-nit04-2026", "02", "Bihar State Building Construction Corporation Ltd."),
            "other_state": ("karaikal-roads-26", "26-01", "Public Works Department, Buildings and Roads, Karaikal")}


class TestExitR29(unittest.TestCase):
    """R29-exit Find three notices in one edition and check lot scope and official handoffs on phone and desktop."""

    def test_exit(self):
        sample, edition = A.edition()
        first = A.exit_run()
        self.assertEqual(first["edition"], edition)
        self.assertTrue(first["national_issuer_reviewed"])
        self.assertFalse(first["bihar_issuer_national"])
        for name, (tender, lot, issuer) in EXPECTED.items():
            walk = first["walks"][name]
            with self.subTest(name):
                self.assertEqual((walk["tender"], walk["lot"], walk["issuer"]), (tender, lot, issuer))
                self.assertEqual(walk["edition"], edition)  # same edition for all three
                # Lot scope: search hit, card and detail all name the same lot.
                self.assertEqual((walk["card_scope_lot"], walk["detail_lots"]), (lot, [lot]))
                self.assertEqual(walk["card_lot"], "Lot " + lot)
                self.assertEqual(walk["permalink"], walk["canonical"])
                # Official handoff: file and notice page are separate; an expired file falls back to the page.
                self.assertTrue(walk["separate"])
                self.assertEqual(walk["expired_fallback"], walk["official_page"])
                self.assertEqual(walk["layouts"], {"phone": (False, True), "desktop": (False, True)})
                self.assertFalse(any(live for _, _, live in first["finds"][name]))
        self.assertEqual(first["finds"]["other_state"][1][:2], ("karaikal-schools-25", "25-01"))
        # Replay unchanged: equal digest, sample bytes untouched, no duplicate find.
        again = A.exit_run()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(A.edition()[1], edition)
        self.assertEqual(len({w["tender"] for w in again["walks"].values()}), 3)
        self.assertEqual(A.BASIS, "public-sample-stand-in-not-v3-verified")

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r29.site import observe
        seen = observe()
        # Exit walk on the archive build, phone (320 px) and desktop (1280 px), same edition date.
        for device, width in (("phone", 320), ("desktop", 1280)):
            rows = seen["exit"][device]
            self.assertEqual({r["asOf"] for r in rows.values()}, {"2026-12-11"})
            for tender, lot, _ in EXPECTED.values():
                row = rows[tender]
                self.assertIn("lot=" + lot, row["url"])
                self.assertTrue(row["officialInView"])
                self.assertEqual(row["scrollWidth"], width)
        self.assertEqual(seen["exit"]["phone"]["bsbccl-nit04-2026"]["pressed"], ["Lot 02 · Saharsa"])
        # Group observations recorded in pockets.json.
        self.assertEqual(seen["firstView"]["hero"], ["Archived sample · 11 Dec 2026 UTC · No live listings"])
        self.assertEqual(seen["firstView"]["coverageLinks"], ["/coverage"])
        self.assertEqual((seen["api"]["edition"], seen["api"]["missing"], seen["api"]["missingLot"]), (400, 404, 404))
        self.assertEqual(seen["cards"]["zeroRupee"], [])
        self.assertEqual(seen["cards"]["nlsiu"]["facts"][1], ["Estimated value", "Unconfirmed"])
        self.assertEqual((seen["back"]["state"], seen["back"]["district"]), ("Bihar", "Saharsa"))
        self.assertEqual(seen["back"]["department"], "Bihar State Building Construction Corporation Ltd.")
        self.assertEqual(seen["missing"]["dialog"], "Tender details This tender is unavailable Try again")
        self.assertTrue(seen["pageTwoBack"]["cardInView"])
        self.assertEqual(seen["narrow"]["detailScrollWidth"], 320)
        self.assertEqual(seen["picker"]["missingEntry"], 0)
        self.assertNotEqual(seen["recovery"]["zero"]["message"], seen["recovery"]["failed"]["message"])
        print(json.dumps(seen, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
