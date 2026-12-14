"""B13 group 3 (publicity and local offices): A, B and A-prime runs on synthetic ads, sites, listings and notices."""
from v3.b13 import allocations as A
from v3.b13 import fixtures as F
from v3.b13 import publicity as P
from v3.b13.common import digest
from v3.b13.tests.base import B13Case

D11 = "f88a399c0c0b576c6ef99b6c9f595c7798fe557a11e3208de4444c69cb30f592"
D12 = "04bf009f62e33b8657a9a12d39f19c65eba34c2945f84485d608d7d24821b1d3"
D13 = "74b85e755b43323b426d3b2e2bdb101ec88fcb374f3b242bc00334268f170aa1"
D14 = "dc52cc451662852153c8092d690728636c5ef2627466a50b3b00a598f6605c60"
D15 = "2de17156be7bd5653570bc83631c8272159d99d9602d56aae9d97abe8ef6ead7"
DG3 = "d7db39e19efd3ac54ed2d5c5c986aafd8f5d8835a202853931b7fc65433f1ce5"


def run_11(drop_deadline=False):
    return [P.ad_metadata(ad) for ad in F.ads(drop_deadline)]


def run_12(broken_archive=None):
    return P.authority_channels(F.authority_sites(broken_archive))


def run_13(extra_prebid=False):
    return P.solicitation_records(F.up07_listings(extra_prebid))


def run_14(block_under_district_banner=False):
    return P.assign_tiers(F.lucknow_attachments(block_under_district_banner), F.LUCKNOW_REGISTER)


def run_15(drop_district_panchayat=False):
    return P.sample_local_bodies(F.LOCAL_REGISTER, F.local_notices(drop_district_panchayat), F.LOCAL_TIERS)


def run_g3(grant="071", ad=0, copy_094=False):
    crosswalk = A.grant_crosswalk(F.grants(copy_094), F.grant_mappings(), F.ORDERS, F.AS_OF)
    logos = A.trace_logos(F.logos(), F.MASTHEADS, F.AUTHORITY_DIRECTORY)
    return P.compare_sources(crosswalk, grant, logos, "NOIDA", P.ad_metadata(F.ads()[ad]))


class TestB13_11(B13Case):
    """B13.11 Release order and reference dates stay named fields; bid close comes only from a submission clause."""

    def test_a_original(self):
        first, second = run_11()
        self.assertEqual((first["release_order"], first["publication_date"], first["reference_date"]),
                         ("RO/SYN/2026/1452", "2026-11-20", "2026-11-18"))
        self.assertEqual((first["bid_close"], first["bid_close_basis"], first["submission_mode"]),
                         ("2026-12-05T15:00", "submission-clause", "electronic"))
        self.assertEqual((second["bid_close"], second["queue"]), ("2026-12-08T15:00", "sealed"))
        self.assertEqual(digest(run_11()), D11)

    def test_b_changed(self):
        original = run_11()
        first, second = run_11(drop_deadline=True)
        self.assertEqual((first["bid_close"], first["bid_close_basis"]), (None, "missing-submission-clause"))
        keep = ("release_order", "publication_date", "reference_date", "reference")
        self.assertEqual({k: first[k] for k in keep}, {k: original[0][k] for k in keep})
        self.assertNotIn(first["bid_close"], (first["reference_date"], first["publication_date"]))
        self.assertEqual(second, original[1])

    def test_a_replay(self):
        again = self.assert_replay("b13-11", run_11, D11)
        self.assertEqual(again[0]["bid_close"], "2026-12-05T15:00")


class TestB13_12(B13Case):
    """B13.12 Each authority records homepage, archive and submission destinations or an explicit gap for each channel."""

    def assert_complete(self, out):
        for code, row in out["authorities"].items():
            gapped = {g["channel"] for g in row["gaps"]}
            for channel in ("homepage", "archive", "submission"):
                self.assertTrue((row[channel] is None) == (channel in gapped), (code, channel))

    def test_a_original(self):
        out = run_12()
        self.assertEqual(len(out["authorities"]), 6)
        self.assertEqual(out["gaps"], [{"channel": "archive", "reason": "no-link", "authority": "GIDA"},
                                       {"channel": "submission", "reason": "notice-not-permitted",
                                        "authority": "YEIDA"}])
        self.assertEqual(out["authorities"]["NOIDA"]["submission"]["host"], "etender.up.invalid")
        self.assert_complete(out)
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(broken_archive="UPSIDA")
        row = out["authorities"]["UPSIDA"]
        self.assertEqual((row["homepage"], row["archive"], row["gaps"]),
                         ("https://upsida.invalid/", None, [{"channel": "archive", "reason": "http-404"}]))
        self.assertEqual(row["submission"], original["authorities"]["UPSIDA"]["submission"])
        self.assert_complete(out)
        for code in ("GIDA", "GNIDA", "NOIDA", "UPEIDA", "YEIDA"):
            self.assertEqual(out["authorities"][code], original["authorities"][code])

    def test_a_replay(self):
        again = self.assert_replay("b13-12", run_12, D12)
        self.assertEqual(len(again["gaps"]), 2)


class TestB13_13(B13Case):
    """B13.13 The 2026 trade show yields one record with three document roles; a further pre-bid file joins that record."""

    def test_a_original(self):
        out = run_13()
        record = out["records"]["SYN-IUP/TS/2026/01"]
        self.assertEqual((len(out["records"]), record["listings"], sorted(record["roles"])),
                         (2, ["IUP-L-07"], ["notice", "pre-bid-response", "rfp"]))
        self.assertEqual(out["orphans"], [{"file": "emp-ts-note.pdf", "listing": "IUP-L-03",
                                           "cites": "SYN-IUP/TS/2026/02"}])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(extra_prebid=True)
        record = out["records"]["SYN-IUP/TS/2026/01"]
        self.assertEqual((len(out["records"]), sorted(record["roles"])), (2, ["notice", "pre-bid-response", "rfp"]))
        self.assertEqual(record["roles"]["pre-bid-response"],
                         ["ts2026-prebid-response.pdf", "ts2026-prebid-response-2.pdf"])
        self.assertEqual(out["records"]["SYN-IUP/EMP/2026/03"], original["records"]["SYN-IUP/EMP/2026/03"])
        self.assertEqual(out["orphans"], original["orphans"])

    def test_a_replay(self):
        again = self.assert_replay("b13-13", run_13, D13)
        self.assertEqual(len(again["records"]), 2)


class TestB13_14(B13Case):
    """B13.14 Nagar Nigam, disaster management and Gosainganj block notices are told apart by signature, not banner."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual({f: (r["office"], r["tier"]) for f, r in out.items()},
                         {"nn-lko-road.pdf": ("SYN-LKO-NN", "municipal"),
                          "ddma-lko-shelter.pdf": ("SYN-LKO-DDMA", "district"),
                          "gosainganj-handpump.pdf": ("SYN-LKO-BLK-GSG", "block")})
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(block_under_district_banner=True)
        self.assertEqual(out["gosainganj-drain.pdf"], {"office": "SYN-LKO-BLK-GSG", "tier": "block",
                                                       "basis": "signature", "banner": F.DISTRICT_BANNER,
                                                       "register": "SYN-LKO-OFFICE-REGISTER"})
        self.assertEqual({k: v for k, v in out.items() if k != "gosainganj-drain.pdf"}, original)

    def test_a_replay(self):
        again = self.assert_replay("b13-14", run_14, D14)
        self.assertEqual(len(again), 3)


class TestB13_15(B13Case):
    """B13.15 One body per local tier is verified against its own signed notice; a missing notice is not borrowed."""

    def test_a_original(self):
        out = run_15()
        self.assertTrue(out["complete"])
        self.assertEqual({t: (s["body"], s["state"], s["notice"]) for t, s in out["sample"].items()},
                         {"municipal-corporation": ("SYN-LB-MC-01", "verified", "N-MC-01"),
                          "town-body": ("SYN-LB-NPP-01", "verified", "N-NPP-01b"),
                          "block": ("SYN-LB-KP-01", "verified", "N-KP-01"),
                          "district-panchayat": ("SYN-LB-ZP-01", "verified", "N-ZP-01")})
        self.assertEqual(out["sample"]["town-body"]["other_signers"], ["SYN-LKO-DM"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(drop_district_panchayat=True)
        self.assertFalse(out["complete"])
        self.assertEqual(out["sample"]["district-panchayat"], {"body": "SYN-LB-ZP-01", "state": "missing-notice",
                                                               "notice": None, "other_signers": []})
        for tier in ("municipal-corporation", "town-body", "block"):
            self.assertEqual(out["sample"][tier], original["sample"][tier])

    def test_a_replay(self):
        again = self.assert_replay("b13-15", run_15, D15)
        self.assertTrue(again["complete"])


class TestGroupB13_3(B13Case):
    """B13-3 A grant, an industrial authority and an ad meet at the department without a one-to-one link being invented."""

    def test_group(self):
        out = run_g3()
        self.assertEqual((out["shared_department"], out["relation"]), ("IIDD", "shared-department"))
        self.assertEqual({k: v["linked"] for k, v in out["pairs"].items()},
                         {"grant->department": True, "authority->department": True, "ad->authority": True,
                          "grant->authority": False, "grant->ad": False})
        self.assertEqual(out["pairs"]["grant->ad"]["basis"], "no-documentary-link")
        self.assertEqual(len(out["department_authorities"]), 6)
        self.assertEqual(out["department_grants"], ["071"])

        other_ad = run_g3(ad=1)
        self.assertFalse(other_ad["pairs"]["ad->authority"]["linked"])
        self.assertEqual(other_ad["pairs"]["grant->department"], out["pairs"]["grant->department"])
        irrigation = run_g3(grant="094", copy_094=True)
        self.assertEqual((irrigation["shared_department"], irrigation["relation"]), (None, "no-shared-department"))
        self.assertEqual((irrigation["pairs"]["grant->ad"]["linked"], irrigation["department_grants"]), (False, []))
        self.assertEqual(self.rejected(P.compare_sources, A.grant_crosswalk(F.grants(), F.grant_mappings(), F.ORDERS,
                                                                            F.AS_OF), "071",
                                       A.trace_logos(F.logos(), F.MASTHEADS, F.AUTHORITY_DIRECTORY), "SYN-NONE",
                                       P.ad_metadata(F.ads()[0])).reason, "unknown-authority")
        self.assert_replay("b13-g3", run_g3, DG3)
