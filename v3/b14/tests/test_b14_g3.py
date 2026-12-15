"""B14 group 3 (health, power and districts): A, B and A-prime runs on synthetic MP05, MP06, MP08 and MP10/11 shapes."""
from v3.b14 import fixtures as F
from v3.b14 import health as H
from v3.b14.common import digest
from v3.b14.tests.base import B14Case

D11 = "f366ed85424c06a6c14be1087eebd609a26f215b16c3d00bc7dfb01a79700c20"
D12 = "2ea163f838eb4b63c21d352cf9c736e5af581f663fda19b27d498234b1754b3b"
D13 = "a2c16e526bbd4b3741b057adafabaa1d5a05daebeed86bd7bf80f367e66794c2"
D14 = "69742e88fb0f294fccaefc145a730e2806bf8c23f989598e62f433113646e77f"
D15 = "a9606fbc54282eaca6c5c9cbe30545722bc653055e6b74ef7543f54b3b904222"
DG3 = "0915f2d8bc883af4503ae9e4596f6852f4628541220f61c7c7dc266adeefee68"
CAL = "SYN-MPPGCL-calendar-2027.pdf"
DIARY = "SYN-MPPGCL-diary-2027.pdf"


def run_11(repeat_958=False):
    return H.catalogue(F.mp05_sections(repeat_958))


def run_12(quantity="5,000"):
    return H.read_attachments(F.mppgcl_files(quantity), F.ATTACHMENT_ROUTES)


def run_13(ash_between=False):
    return H.classify_utility(F.utility_notices(ash_between))


def run_14(hindi_job=False):
    return H.tourism_feed(F.tourism_items(hindi_job), F.TOURISM_TENDERS)


def run_15(committee=False):
    return H.pair_archive(F.BHOPAL_ACTIVE, F.bhopal_archive(committee))


def run_g3(repeat=False):
    return H.group_counts(F.mp05_captures(repeat), F.utility_notices(), F.tourism_items(), F.TOURISM_TENDERS,
                          F.BHOPAL_ACTIVE, F.bhopal_archive())


class TestB14_11(B14Case):
    """B14.11 T-957, T-958 and T-959 are recovered once each with the union of their files and sections."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out["count"], out["rows_seen"]), (3, 5))
        self.assertEqual(list(out["tenders"]), ["T-957", "T-958", "T-959"])
        self.assertEqual(out["tenders"]["T-957"]["sections"], ["Active Tenders", "Latest Updates"])
        self.assertEqual(len(out["tenders"]["T-957"]["files"]), 3)
        self.assertEqual(out["tenders"]["T-959"]["sections"], ["Active Tenders", "Latest Corrigendum"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(repeat_958=True)
        self.assertEqual((out["count"], out["rows_seen"]), (3, 6))
        self.assertEqual(out["tenders"]["T-958"], {"sections": ["Active Tenders", "Latest Updates"],
                                                   "files": [F.PHSCL + "T958-addendum1.pdf", F.PHSCL + "T958-nit.pdf"]})
        self.assertEqual(out["tenders"]["T-957"], original["tenders"]["T-957"])
        self.assertEqual(out["tenders"]["T-959"], original["tenders"]["T-959"])
        bad = F.mp05_sections() + [{"heading": "Latest Updates", "rows": [{"ref": "Tender notice", "files": []}]}]
        self.assertEqual(self.rejected(H.catalogue, bad).reason, "no-t-number")

    def test_a_replay(self):
        again = self.assert_replay("b14-11", run_11, D11)
        self.assertEqual(again["count"], 3)


class TestB14_12(B14Case):
    """B14.12 The calendar quantity and the 7 Dec 2026 receipt time are read with page citations."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out[CAL]["quantity"], {"value": 5000, "unit": "Nos", "page": 1})
        self.assertEqual(out[CAL]["cutoff"], {"local": "2026-12-07T15:00:00+05:30", "page": 2, "zone_printed": True})
        self.assertEqual(out[DIARY]["cutoff"]["page"], 3)
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(quantity="6,500")
        self.assertEqual(out[CAL]["quantity"], {"value": 6500, "unit": "Nos", "page": 1})
        self.assertEqual(out[CAL]["cutoff"], original[CAL]["cutoff"])
        self.assertNotEqual(out[CAL]["sha"], original[CAL]["sha"])
        self.assertEqual(out[DIARY], original[DIARY])
        no_time = F.mppgcl_files()[0]
        no_time["pages"][1] = "Last date of receipt of offers: 07.12.2026"
        self.assertEqual(self.rejected(H.read_attachment, no_time, F.ATTACHMENT_ROUTES).reason, "cutoff-time-missing")
        no_unit = F.mppgcl_files()[0]
        no_unit["pages"][0] = "Wall calendars 2027. Quantity: 5,000"
        self.assertEqual(self.rejected(H.read_attachment, no_unit, F.ATTACHMENT_ROUTES).reason, "unit-missing")
        mirror = dict(F.mppgcl_files()[0], route="third-party-mirror")
        self.assertEqual(self.rejected(H.read_attachment, mirror, F.ATTACHMENT_ROUTES).reason, "file-not-permitted")

    def test_a_replay(self):
        again = self.assert_replay("b14-12", run_12, D12)
        self.assertEqual(again[CAL]["quantity"]["value"], 5000)


class TestB14_13(B14Case):
    """B14.13 Ash allocation and transporter enrolment sit outside the works and supplies counts."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual(out["counts"], {"goods": 2, "works": 1, "services": 0, "disposal": 1, "registration": 1})
        self.assertEqual(out["notices"]["SYN-MPPGCL-W-03"]["category"], ["works", "construction", "civil"])
        self.assertEqual(out["notices"]["SYN-MPPGCL-E-01"]["category"], ["goods", "equipment"])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(ash_between=True)
        self.assertEqual(out["counts"], {"goods": 2, "works": 1, "services": 0, "disposal": 2, "registration": 1})
        self.assertEqual(out["notices"]["SYN-MPPGCL-D-06"], {"class": "disposal", "category": None})
        for nid, row in original["notices"].items():
            self.assertEqual(out["notices"][nid], row)
        # Each half of the guard is needed: ash wording with no payment line, and payment-to-utility with no ash wording.
        for extra in ({"id": "SYN-MPPGCL-D-07", "title": "Allocation of dry fly ash for supply to cement units",
                       "text": "Rates as per board order."},
                      {"id": "SYN-MPPGCL-D-08", "title": "Fly ash from SGTPS silos for supply to cement units",
                       "text": "Price to be paid by the purchaser to MPPGCL."}):
            varied = H.classify_utility(F.utility_notices(ash_between=True) + [extra])
            self.assertEqual(varied["notices"][extra["id"]], {"class": "disposal", "category": None})
            self.assertEqual(varied["counts"], {"goods": 2, "works": 1, "services": 0, "disposal": 3, "registration": 1})

    def test_a_replay(self):
        again = self.assert_replay("b14-13", run_13, D13)
        self.assertEqual(again["counts"]["goods"], 2)


class TestB14_14(B14Case):
    """B14.14 The Hindi cancellation links to 02/MPTB/TRG/2020 and contractual job posts are excluded."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["cancellations"], {"02/MPTB/TRG/2020": [{"item": "MP08-01", "lang": "en"},
                                                                     {"item": "MP08-02", "lang": "hi"}]})
        self.assertEqual((out["tenders"], out["excluded_jobs"], out["other"]), (["MP08-04"], ["MP08-05"], []))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(hindi_job=True)
        self.assertEqual(out["excluded_jobs"], ["MP08-03", "MP08-05"])
        self.assertEqual(out["cancellations"], original["cancellations"])
        self.assertEqual(out["tenders"], original["tenders"])
        stray = F.tourism_items() + [{"id": "MP08-09", "lang": "hi", "heading": "निविदा 09/MPTB/XYZ/2020 निरस्त"}]
        self.assertEqual(self.rejected(H.tourism_feed, stray, F.TOURISM_TENDERS).reason, "cancellation-unlinked")

    def test_a_replay(self):
        again = self.assert_replay("b14-14", run_14, D14)
        self.assertEqual(len(again["cancellations"]["02/MPTB/TRG/2020"]), 2)


class TestB14_15(B14Case):
    """B14.15 The 2024 vehicle hire is recovered from the archive despite an empty active view; orders are excluded."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["active"], {"state": "verified-empty", "count": 0})
        self.assertEqual(out["historic"], {"MP11-SYN-2024-03-11": {
            "date": "2024-03-11", "year": "2024", "title": "Hiring of vehicles for general election 2024"}})
        self.assertEqual(out["internal"], ["MP11-SYN-2024-02-02"])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(committee=True)
        self.assertEqual(out["internal"], ["MP11-SYN-2024-02-02", "MP11-SYN-2024-03-20"])
        self.assertEqual(out["historic"], original["historic"])
        self.assertEqual(out["active"], original["active"])
        unlabelled = H.pair_archive({"status": 200, "rows": [], "message": ""}, F.bhopal_archive())
        self.assertEqual(unlabelled["active"]["state"], "unverified-empty")

    def test_a_replay(self):
        again = self.assert_replay("b14-15", run_15, D15)
        self.assertEqual(list(again["historic"]), ["MP11-SYN-2024-03-11"])


class TestGroupB14_3(B14Case):
    """B14-3 A repeated MPPHSCL capture adds provenance but never a second T-957, T-958 or T-959."""

    def test_group_scenario(self):
        once = run_g3()
        twice = run_g3(repeat=True)
        self.assertEqual(once["counts"], {"health": 3, "power_goods": 2, "power_works": 1, "tourism_tenders": 1,
                                          "district_historic": 1})
        self.assertEqual((once["total"], once["health_ids"]), (8, ["T-957", "T-958", "T-959"]))
        self.assertEqual((twice["counts"], twice["total"], twice["health_ids"]),
                         (once["counts"], 8, ["T-957", "T-958", "T-959"]))
        self.assertEqual((once["health_rows_seen"], twice["health_rows_seen"]), (5, 13))
        self.assertEqual(twice["provenance"]["T-957"], ["CAP-1#Active Tenders", "CAP-1#Latest Updates",
                                                        "CAP-2#Latest Updates", "CAP-2#Active Tenders"])
        self.assert_replay("b14-g3", run_g3, DG3)
