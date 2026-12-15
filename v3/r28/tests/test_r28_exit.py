"""R28 exit (offline): a Bihar work by a national issuer, same-lot date/value/deposit ranges, reload kept."""
import json
import os
import unittest

from search import query as archive_query
from v3.r28 import archive as A
from v3.r28 import decision as X
from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28.core import digest
from v3.r28.decision import Filters

NOW = "2026-12-14T06:00:00Z"
STAND_IN = "synthetic-rly-bihar-1"


class TestExitR28(unittest.TestCase):
    """R28-exit Find, range-check on one lot, and reload the selection without loss."""

    def run_exit(self):
        sample, notices, registry = A.load()
        everything = notices + [A.railway_stand_in()]
        run = lambda rows, values: E.search(rows, Filters(values), registry, NOW)
        national_bihar = {"scope": "national", "state": "Bihar"}
        chosen = dict(national_bihar, closing_from="2027-01-12", closing_to="2027-01-12",
                      estimate_min="1,00,00,000", estimate_max="1,20,00,000", emd_min="2,00,000", emd_max="2,40,000",
                      sort="closing")
        shared = X.to_query(Filters(chosen))
        return {
            "sample_only": run(notices, national_bihar)["ids"],
            "national": run(notices, {"scope": "national"})["ids"],
            "found": run(everything, national_bihar)["lots"],
            "chosen": run(everything, chosen)["lots"],
            "next_day": run(everything, dict(chosen, closing_from="2027-01-13", closing_to="2027-01-13"))["ids"],
            "emd_from_other_lot": run(everything, dict(chosen, closing_to="2027-01-19", emd_min="6,00,000",
                                                       emd_max="6,00,000"))["ids"],
            "one_rupee_over": run(everything, dict(chosen, emd_max="2,39,999"))["ids"],
            "sample_day": run(notices, {"state": "Bihar", "closing_from": "2026-06-22",
                                        "closing_to": "2026-06-22"})["lots"],
            "sample_same_lot": run(notices, {"state": "Bihar", "estimate_min": "136162606",
                                             "estimate_max": "136162606", "emd_min": "2361700",
                                             "emd_max": "2361700"})["lots"],
            "sample_cross_lot": run(notices, {"state": "Bihar", "estimate_min": "23192994",
                                              "estimate_max": "23192994", "emd_min": "2361700",
                                              "emd_max": "2361700"})["ids"],
            "shared": shared,
            "reloaded": run(everything, X.parse_query(shared).as_dict())["lots"],
            "reloaded_filters": X.parse_query(shared).as_dict(),
            "archive_day": [(i["tender_id"], i["matching_lots"]) for i in archive_query(dict(
                archive=sample, state="BR", close_from="2026-06-22T00:00", close_before="2026-06-23T00:00"))["items"]],
            "archive_value": [(i["tender_id"], i["matching_lots"]) for i in archive_query(dict(
                archive=sample, state="BR", min_inr=136162606, max_inr=136162606))["items"]],
        }

    def test_exit(self):
        before = A.sample_sha256()
        first = self.run_exit()
        # The public sample holds no Bihar work by a reviewed national issuer; only the labelled stand-in is found.
        self.assertEqual(first["sample_only"], [])
        self.assertEqual(first["national"], ["iitk-boundary-38", "iitk-dec-47", "iitk-dec-48", "iitk-dec-49"])
        self.assertEqual(first["found"], {STAND_IN: ["01", "02"]})
        # Inclusive date, value and deposit limits all hold on lot 01 itself.
        self.assertEqual(first["chosen"], {STAND_IN: ["01"]})
        self.assertEqual(first["next_day"], [])
        self.assertEqual(first["emd_from_other_lot"], [])
        self.assertEqual(first["one_rupee_over"], [])
        # The real sample: effective (corrected) deadline and same-lot amounts, matching the archive search.
        self.assertEqual(first["sample_day"], {"bsbccl-nit04-2026": ["02"]})
        self.assertEqual(first["archive_day"], [("bsbccl-nit04-2026", ["02"])])
        self.assertEqual(first["sample_same_lot"], {"bsbccl-nit04-2026": ["02"]})
        self.assertEqual(first["archive_value"], [("bsbccl-nit04-2026", ["02"])])
        self.assertEqual(first["sample_cross_lot"], [])
        # Reload: the shared query restores every selection and the same result.
        self.assertEqual(first["reloaded"], first["chosen"])
        self.assertEqual(first["reloaded_filters"]["estimate_min"], "1,00,00,000")
        self.assertEqual(sorted(first["reloaded_filters"]),
                         ["closing_from", "closing_to", "emd_max", "emd_min", "estimate_max", "estimate_min",
                          "scope", "sort", "state"])
        # Replay unchanged: equal digest, sample bytes untouched, no duplicate result.
        again = self.run_exit()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(A.sample_sha256(), before)
        self.assertEqual(len(again["found"]), 1)
        self.assertTrue(A.railway_stand_in()["synthetic"])

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r28.site import observe
        seen = observe()
        api, page = seen["api"], seen["page"]
        self.assertEqual(api["national_bihar"]["ids"], [])
        self.assertEqual(api["national_up"]["ids"], ["iitk-boundary-38", "iitk-dec-47", "iitk-dec-48", "iitk-dec-49"])
        self.assertEqual((api["same_lot"]["ids"], api["same_lot"]["lots"]), (["bsbccl-nit04-2026"], ["02"]))
        self.assertEqual((api["cross_lot"]["ids"], api["emd_rupee_over"]["ids"]), ([], []))
        self.assertEqual(api["closing_day"]["lots"], ["02"])
        self.assertEqual((api["cpwd_portal"]["total"], api["cpwd_portal"]["portal"]), (0, True))
        self.assertEqual(page["reload"]["after"], page["reload"]["before"])
        self.assertEqual(page["reload"]["reloadIds"], page["reload"]["firstIds"])
        self.assertEqual((page["picker"]["name"], page["picker"]["value"]), (1, "Indian Railways"))
        self.assertIn("estimateMin=1000000", page["clearDistrict"])
        self.assertNotIn("district=", page["clearDistrict"])
        # Recorded shortfalls of the held website (observed, not fixed).
        self.assertEqual(page["reload"]["scopeLabels"], ["All", "National"])
        self.assertEqual(api["two_districts"]["status"], 400)
        self.assertEqual(page["sharedTwoDistricts"]["districtValue"], "Saharsa")
        self.assertEqual(api["amended_since"]["status"], 400)
        self.assertEqual(api["lot_status_active"]["status"], 400)
        self.assertEqual(page["closingSoonPreset"], 0)
        # R28.10: facets are plain name lists without counts, unchanged by the other facet's selection.
        categories, districts = api["facet_bihar"]["categories"], api["facet_bihar"]["districts"]
        self.assertTrue(categories and all(isinstance(c, str) for c in categories))
        self.assertEqual({k for d in districts for k in d}, {"state", "district"})
        self.assertEqual(api["facet_saharsa"]["ids"], ["bsbccl-nit04-2026"])
        self.assertEqual(api["facet_saharsa"]["categories"], categories)
        self.assertIn("Transport infrastructure", api["facet_saharsa"]["categories"])
        self.assertEqual(api["facet_transport"]["ids"], ["bsbccl-nit82-2025"])
        self.assertEqual(api["facet_transport"]["districts"], districts)
        print(json.dumps(seen["page"]))


if __name__ == "__main__":
    unittest.main()
