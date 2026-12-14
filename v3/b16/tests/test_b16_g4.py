"""B16 group 4 (revisions and office IDs): A, B and A-prime runs on synthetic scans, corrigenda, extensions and RFx."""
from v3.b16 import fixtures as F
from v3.b16 import revisions as R
from v3.b16.common import digest
from v3.b16.tests.base import B16Case

D16 = "562d1c6a6b999086b6af868cd7f979c7ff215ac79c73231b48335b51dc490a99"
D17 = "e3f3c7b856d2f64531e689755f0c7bb4f846cac8e6e7da680a6e2fff843bab13"
D18 = "f27b88eff38282c004e6963cdd69e74f27cdfeb4f217fcb38541fdc0c7d9bc6c"
D19 = "a0b57e2c5232670e1d9b6f831f01932538cc7d6b353dec674c36e576cd7448a4"
D20 = "af5cff1540c890b65c313691a5ff3577b94094ceb77027688d057198c2966668"
DG4 = "fc7fc04ada8df9fa7da1bc5334509fd908377dff655231103be0776effb80149"
ICT_DOWNLOAD = "2026-12-11T15:00"
T26 = "MSEDCL Corporate Office|2026-27|T-26"
T27 = "MSEDCL Corporate Office|2026-27|T-27"
BMC_TITLE = "Supply of BMC panel boards for 220 kV substations"


def run_16(emd="₹98,176"):
    return R.review_fields(F.ict_ocr(emd), F.ICT_REVIEW)


def run_17(opening="14/12/2026 15:00"):
    return R.apply_corrigendum(F.ICT_TENDER_FIELDS, F.corrigendum_1(opening))


def run_18(numbers=("T-26",)):
    return R.link_extension({"documents": {}, "links": {}}, F.msedcl_extension(numbers), F.MSEDCL_TENDERS)


def run_19(mirror=False):
    return R.index_calls(F.mh10_calls(mirror))


def run_20(title="Supply of 220 kV isolators"):
    return {"nagpur": R.assign_buyer(F.nagpur_notice(title), F.UTILITY_OFFICES, F.ACRONYMS),
            "karad": R.assign_buyer(F.karad_notice(), F.UTILITY_OFFICES, F.ACRONYMS)}


def run_g4():
    reviewed = R.review_fields(F.ict_ocr(), F.ICT_REVIEW)
    base = {"reference": F.ICT_REF, "fields": dict(F.ICT_TENDER_FIELDS["fields"],
                                                   download_close=reviewed["download_close"]["value"])}
    first = R.apply_corrigendum(base, F.corrigendum_1())
    second_notice = {"reference": F.ICT_REF, "no": 2, "dated": "2026-12-10", "sha": "6d" * 32,
                     "rows": [{"field": "opening", "new": "15/12/2026 15:00"}]}
    second = R.apply_corrigendum(dict(first, reference=F.ICT_REF), second_notice)
    probes = {at: R.window(first, at) for at in ("2026-12-10T10:00", "2026-12-12T10:00", "2026-12-14T15:30")}
    return {"first": first, "second": second, "probes": probes}


class TestB16_16(B16Case):
    """B16.16 The reviewed scan gives EMD 98176 and a 4 December 2026 15:00 download close; a misread EMD is held."""

    def test_a_original(self):
        out = run_16()
        self.assertEqual(out["emd"], {"state": "accepted", "value": "98176", "page": 2, "reviewed_at": "2026-12-14"})
        self.assertEqual(out["download_close"], {"state": "accepted", "value": "2026-12-04T15:00", "page": 1,
                                                 "reviewed_at": "2026-12-14"})
        self.assertEqual(digest(out), D16)

    def test_b_changed(self):
        original = run_16()
        out = run_16("₹98,716")
        self.assertEqual(out["emd"], {"state": "held", "reason": "ocr-differs-from-review", "ocr": "98716",
                                      "reviewed": "98176", "page": 2, "review_page": 2})
        self.assertEqual(out["download_close"], original["download_close"])
        self.assertEqual(R.review_fields(F.ict_ocr(), F.ICT_REVIEW[1:])["emd"]["reason"], "not-reviewed")
        moved = [dict(F.ICT_REVIEW[0], page=3), F.ICT_REVIEW[1]]
        self.assertEqual(R.review_fields(F.ict_ocr(), moved)["emd"]["state"], "held")

    def test_a_replay(self):
        again = self.assert_replay("b16-16", run_16, D16)
        self.assertEqual(again["emd"]["value"], "98176")


class TestB16_17(B16Case):
    """B16.17 Corrigendum 1 moves download and submission to 11 December 15:00 and opening to 14 December 15:00."""

    def test_a_original(self):
        out = run_17()
        self.assertEqual(out["fields"], {"download_close": ICT_DOWNLOAD, "submission_close": ICT_DOWNLOAD,
                                         "opening": "2026-12-14T15:00"})
        self.assertEqual([(h["field"], h["old"], h["new"]) for h in out["history"]], [
            ("download_close", "2026-12-04T15:00", ICT_DOWNLOAD),
            ("submission_close", "2026-12-04T15:00", ICT_DOWNLOAD),
            ("opening", "2026-12-07T15:00", "2026-12-14T15:00")])
        self.assertEqual(out["changed"], ["download_close", "submission_close", "opening"])
        self.assertEqual(digest(out), D17)

    def test_b_changed(self):
        original = run_17()
        out = run_17("14/12/2026 16:00")
        self.assertEqual(out["fields"]["opening"], "2026-12-14T16:00")
        self.assertEqual(out["history"][2]["old"], "2026-12-07T15:00")
        self.assertEqual(out["history"][:2], original["history"][:2])
        self.assertEqual((out["fields"]["download_close"], out["fields"]["submission_close"]),
                         (ICT_DOWNLOAD, ICT_DOWNLOAD))
        self.assertEqual(F.ICT_TENDER_FIELDS["fields"]["opening"], "2026-12-07T15:00")
        wrong = dict(F.corrigendum_1(), reference="ICT Cell/A/E-Tender/09/2026")
        self.assertEqual(self.rejected(R.apply_corrigendum, F.ICT_TENDER_FIELDS, wrong).reason, "reference-mismatch")
        early = F.corrigendum_1("10/12/2026 15:00")
        self.assertEqual(self.rejected(R.apply_corrigendum, F.ICT_TENDER_FIELDS, early).reason,
                         "opening-before-close")

    def test_a_replay(self):
        again = self.assert_replay("b16-17", run_17, D17)
        self.assertEqual(again["fields"]["opening"], "2026-12-14T15:00")


class TestB16_18(B16Case):
    """B16.18 One MSEDCL extension document links to T-26 and T-27 for 2026-27 and is stored once."""

    def test_a_original(self):
        out = run_18()
        self.assertEqual(out["links"], {T26: ["5b" * 32]})
        self.assertEqual(list(out["documents"]), ["5b" * 32])
        self.assertEqual(out["unresolved"], [])
        self.assertEqual(digest(out), D18)

    def test_b_changed(self):
        original = run_18()
        out = run_18(("T-26", "T-27"))
        self.assertEqual(out["links"], {T26: ["5b" * 32], T27: ["5b" * 32]})
        self.assertEqual(out["documents"], original["documents"])
        self.assertNotIn("MSEDCL Corporate Office|2025-26|T-27", out["links"])
        self.assertNotIn("MSEDCL Corporate Office|2026-27|T-28", out["links"])
        self.assertEqual(out["links"][T26], original["links"][T26])
        self.assertEqual(R.link_extension(out, F.msedcl_extension(("T-26", "T-27")), F.MSEDCL_TENDERS), out)
        self.assertEqual(run_18(("T-26", "T-99"))["unresolved"], ["MSEDCL Corporate Office|2026-27|T-99"])

    def test_a_replay(self):
        again = self.assert_replay("b16-18", run_18, D18)
        self.assertEqual(len(again["documents"]), 1)


class TestB16_19(B16Case):
    """B16.19 RFx 7000042399's eighth call is kept once with a mirror source; earlier calls link only when cited."""

    def test_a_original(self):
        out = run_19()
        self.assertEqual(out["count"], 5)
        eighth = out["calls"]["7000042399#8"]
        self.assertEqual((eighth["sources"], eighth["predecessor"], eighth["link_state"]),
                         (["mahatransco"], None, "no-cited-prior"))
        self.assertIn("7000042399#7", out["calls"])
        self.assertEqual((out["calls"]["7000042400#2"]["predecessor"], out["calls"]["7000042400#2"]["link_state"]),
                         ("7000042400#1", "linked"))
        self.assertEqual(digest(out), D19)

    def test_b_changed(self):
        original = run_19()
        out = run_19(mirror=True)
        self.assertEqual(out["count"], 5)
        self.assertEqual(out["calls"]["7000042399#8"]["sources"], ["mahatransco", "state-mirror"])
        self.assertIsNone(out["calls"]["7000042399#8"]["predecessor"])
        for key in ("7000042399#7", "7000042400#1", "7000042400#2", "7000042411#1"):
            self.assertEqual(out["calls"][key], original["calls"][key])

    def test_a_replay(self):
        again = self.assert_replay("b16-19", run_19, D19)
        self.assertEqual(again["count"], 5)


class TestB16_20(B16Case):
    """B16.20 Nagpur RFx 7000042403 stays with MAHATRANSCO even when its title contains BMC."""

    def test_a_original(self):
        out = run_20()
        self.assertEqual(out["nagpur"], {"rfx": "7000042403", "buyer": {"utility": "MAHATRANSCO", "zone": "Nagpur"},
                                         "state": "assigned", "hints": []})
        self.assertEqual(out["karad"]["buyer"], {"utility": "MAHATRANSCO", "zone": "Karad"})
        self.assertEqual(digest(out), D20)

    def test_b_changed(self):
        original = run_20()
        out = run_20(BMC_TITLE)
        self.assertEqual(out["nagpur"]["buyer"], {"utility": "MAHATRANSCO", "zone": "Nagpur"})
        self.assertEqual(out["nagpur"]["hints"], [{"acronym": "BMC", "candidate": "Brihanmumbai Municipal Corporation",
                                                   "use": "search-hint"}])
        self.assertEqual(out["karad"], original["karad"])
        stray = dict(F.nagpur_notice(BMC_TITLE), location="Mumbai")
        self.assertEqual(R.assign_buyer(stray, F.UTILITY_OFFICES, F.ACRONYMS)["state"], "unresolved")

    def test_a_replay(self):
        again = self.assert_replay("b16-20", run_20, D20)
        self.assertEqual(again["nagpur"]["state"], "assigned")


class TestGroupB16_4(B16Case):
    """B16-4 The housing extension moves submission and opening as separate fields with their own history."""

    def test_group_check(self):
        out = run_g4()
        first = out["first"]
        self.assertEqual(first["fields"], {"download_close": ICT_DOWNLOAD, "submission_close": ICT_DOWNLOAD,
                                           "opening": "2026-12-14T15:00"})
        self.assertEqual(out["probes"], {
            "2026-12-10T10:00": {"download": "open", "submission": "open", "opening": "pending"},
            "2026-12-12T10:00": {"download": "closed", "submission": "closed", "opening": "pending"},
            "2026-12-14T15:30": {"download": "closed", "submission": "closed", "opening": "due"}})
        second = out["second"]
        self.assertEqual(second["changed"], ["opening"])
        self.assertEqual(second["fields"]["submission_close"], ICT_DOWNLOAD)
        self.assertEqual(second["fields"]["opening"], "2026-12-15T15:00")
        self.assertEqual([h["field"] for h in second["history"]],
                         ["download_close", "submission_close", "opening", "opening"])
        self.assert_replay("b16-g4", run_g4, DG4)
