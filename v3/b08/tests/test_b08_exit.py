"""B08 exit (offline): direct NHAI chain, separate IHMCL case, issuer-only change, post-close annulment, other authority."""
from v3.b08 import exit_check as X
from v3.b08 import fixtures as F
from v3.b08.tests.base import B08Case

DEXIT = "9134f5b1035f080dc4a3950363749ead04230a2c37e544ce0e5c46fdc4081b68"


def run_exit(nits=None, window="2025-09-12", district=True, copies=None):
    return X.exit_check((nits or F.issuer_nits(), F.EDITION, F.SIGNATURES),
                        (F.NHAI_OFFICES, F.corridor_links(), F.CORRIDOR), (F.BID_NOTICES[0], F.bid_target()),
                        (F.DL05_RFP, F.CLAUSE, F.CHANNELS, F.dl05_postings(True)),
                        (F.PORTAL_RECORD, F.CORRIGENDUM_1, copies or F.portal_copies(True)),
                        (F.ARCHIVE, F.ANNULLED, window),
                        ("Darbhanga", F.airport_notices(district), F.AIR_TERMS, F.AT, F.FIRST_EXAMPLE,
                         F.second_example(), F.ISSUER_HOSTS))


class TestExitB08(B08Case):
    """B08-exit Direct NHAI chain, separate IHMCL case, issuer-only change, post-close annulment and AAI verify offline."""

    def test_exit_offline(self):
        out = run_exit()
        self.assertEqual(out["checks"], {"direct_nhai_chain": True, "separate_ihmcl": True, "issuer_only_change": True,
                                         "post_close_annulment": True, "other_transport_authority": True,
                                         "no_substitution": True})
        self.assertEqual(out["direct"]["chain"], ["NHAI-PIU-AGR", "NHAI-RO-LKO", "NHAI-HQ"])
        self.assertEqual((out["ihmcl"]["amendment_host"], out["ihmcl"]["submission_host"]),
                         ("ihmcl.invalid", "etenders.invalid"))
        self.assertEqual((out["change"]["tender_id"], out["change"]["from"], out["change"]["to"]),
                         ("2026_NHAI_295749_1", "2026-12-10T17:00+05:30", "2026-12-17T17:00+05:30"))
        self.assertEqual(out["annulment"]["outcome"], {"kind": "annulment", "date": "2025-08-20",
                                                       "days_after_close": 7})
        self.assertEqual((out["other"]["issuer"], out["other"]["tender_id"]), ("LEGAL-AAI", "2026_AAI_270815_1"))
        self.assertTrue(out["offline_pass"])
        self.assertEqual(out["rollback"], {"withheld": []})
        self.assert_replay("b08-exit", run_exit, DEXIT, changed=lambda: run_exit(nits=F.issuer_nits(None, False)))

    def test_exit_withholds_unreconciled_claims(self):
        out = run_exit(nits=F.issuer_nits("2026_NHAI_295749_1", False))
        self.assertEqual((out["checks"]["separate_ihmcl"], out["checks"]["issuer_only_change"]), (False, False))
        self.assertTrue(out["checks"]["direct_nhai_chain"])
        self.assertFalse(out["offline_pass"])
        self.assertEqual(out["rollback"], {"withheld": ["channel:2026_NHAI_295749_1", "channel:IHMCL"]})
        geo = run_exit(district=False)
        self.assertTrue(geo["checks"]["other_transport_authority"])
        self.assertEqual(geo["rollback"], {"withheld": ["geography:2026_AAI_270815_1:district"]})
        short = run_exit(window="2025-08-19")
        self.assertFalse(short["checks"]["post_close_annulment"])
        self.assertEqual(short["rollback"], {"withheld": ["channel:2025_NHAI_244273_1:outcome"]})
