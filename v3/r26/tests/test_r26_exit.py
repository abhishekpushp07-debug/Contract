"""R26 exit (offline): find national, Bihar and other-state records by reference, rebuild, roll back."""
import json
import os
import unittest

from search import query as archive_query
from v3.r26 import archive as A
from v3.r26 import fixtures as F
from v3.r26 import replacement as X
from v3.r26.textmatch import lookup_key



class TestExitR26(unittest.TestCase):
    """R26-exit Reference lookups for three scopes survive an identical rebuild with no contamination."""

    def build(self, catalog, name, extra=(), built_at="2026-12-14T01:00:00Z"):
        rows = A.load_rows(extra)
        manifest = X.build(catalog, name, rows, A.edition_observed(rows), built_at)
        return rows, manifest

    def lookups(self, catalog, alias="serving"):
        docs = list(catalog.versions[catalog.resolve(alias)]["docs"].values())
        return {p["reference"]: sorted({d["notice_id"] for d in X.find(docs, p["reference"])}) for p in A.PINNED}

    def test_exit(self):
        sample_before = A.sample_sha256()
        catalog = X.Catalog()
        rows, first = self.build(catalog, "e1")
        self.assertEqual(len(rows), 23)
        self.assertEqual(X.promote(catalog, "e1", rows, A.PINNED, "2026-12-14T01:05:00Z")["serving"], "e1")
        found = self.lookups(catalog)
        self.assertEqual(found, {"38/Civil/D3/2026-27": ["iitk-boundary-38"], "NIT-04/2026-27": ["bsbccl-nit04-2026"],
                                 "PW/CE/CRF/23/2026/9": ["meghalaya-crif-61"]})
        docs = list(catalog.versions["e1"]["docs"].values())
        self.assertEqual(X.find(docs, "NIT 04 / 2026 27"), X.find(docs, "NIT-04/2026-27"))
        self.assertEqual(X.find(docs, "NIT-04/2026-27/A"), [])
        # The existing archive search reaches the same invitations by reference.
        sample = json.loads(A.sample_bytes())
        for ref, ids in found.items():
            self.assertEqual([i["tender_id"] for i in archive_query(dict(archive=sample, q=ref))["items"]], ids)

        # Rebuild a day later with a synthetic unverified draft and a published-but-unverified record offered.
        draft = dict(F.revision("bsbccl-nit04-2026", 2, "Draft retitle", [("01", "Draft lot")],
                                verification="unverified", publication="draft"),
                     reference="NIT-04/2026-27", buyer="synthetic draft", lots=[{"id": "01", "title": "Draft lot"}])
        stray = dict(draft, notice_id="synthetic-stray", seq=1, verification="unverified", publication="published")
        rows2, second = self.build(catalog, "e2", extra=[draft, stray], built_at="2026-12-15T01:00:00Z")
        self.assertEqual(rows2, rows)
        self.assertEqual(second["digest"], first["digest"])
        self.assertEqual(second["observed_at"], first["observed_at"])
        self.assertNotEqual(second["built_at"], first["built_at"])
        self.assertEqual(X.promote(catalog, "e2", rows2, A.PINNED, "2026-12-15T01:05:00Z")["from"], "e1")
        self.assertEqual(self.lookups(catalog), found)
        self.assertNotIn("Draft", json.dumps(catalog.versions["e2"]["docs"]))
        self.assertEqual(A.sample_sha256(), sample_before)
        self.assertEqual(catalog.manifest("e1"), first)

        # Rollback: point reads back to the preceding index and disclose its timestamp.
        back = X.rollback(catalog, "2026-12-16T00:00:00Z")
        self.assertEqual((back["serving"], back["observed_at"]), ("e1", "2026-12-11T21:07:55.992549+00:00"))
        self.assertEqual(back["disclosure"], "Showing index e1 observed 2026-12-11T21:07:55.992549+00:00")
        self.assertEqual(self.lookups(catalog), found)
        self.assertEqual(lookup_key("PW/CE/CRF/23/2026/9"), "pw/ce/crf/23/2026/9")

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r26.site import observe
        seen = observe()
        self.assertEqual(seen["api"]["38/Civil/D3/2026-27"], ["iitk-boundary-38"])
        self.assertEqual(seen["api"]["NIT-04/2026-27"], ["bsbccl-nit04-2026"])
        self.assertEqual(seen["api"]["PW/CE/CRF/23/2026/9"], ["meghalaya-crif-61"])
        self.assertEqual(seen["district"]["Darbhanga"]["ids"], ["bsbccl-nit04-2026"])


if __name__ == "__main__":
    unittest.main()
