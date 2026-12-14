"""B10 group 1 (defence public procurement): A, B and A-prime runs on synthetic MES and cantonment inputs."""
from v3.b10 import defence as D
from v3.b10 import fixtures as F
from v3.b10.common import digest, review_record
from v3.b10.tests.base import B10Case

D01 = "b4df73fa7bb33ad11683222bb641d09bb1ac04b4cb7eef552464048a4dc442e3"
D02 = "ef521244eebc6de9a90782f2f3e47f790e6455e4b18f66f273d68976c9a3b933"
D03 = "58219b9ad1bc600fc02cbfae1e14f535e9cb0c1ac59611a0849160b395ccb5fc"
D04 = "d6a64bf37f64e8cc38fe33d529df54a1f94fef018a7ef58f8c593defce3fa784"
D05 = "dcc7b995e30d238aa35e770178b4d919f260c66f8d3e8b9d20899e4e313879d0"
DG1 = "f642f5171cfa91529910caff072564508da936d0bd32e1e3407f252770bebc3a"
ALPHA = "Garrison Engineer (Synthetic) Alpha"


def run_01(drop=None):
    return D.sample_permitted(F.DEFENCE_PAGES, F.defence_terms(drop), F.AT)


def run_02(office=ALPHA):
    return [D.read_mes_invitation(i, F.MES_OFFICES) for i in F.mes_invitations(office)]


def run_03(extra=None):
    return [D.cantonment_service(t, F.CB_BOARDS) for t in F.cantonment_tenders(extra)]


def run_04(mixed=False, register=None):
    return D.filter_register(register or F.defence_register(mixed), run_01())


def run_05(also=None, log=None):
    fetch, extract = F.FakeFetch(), F.FakeExtract()
    out = D.collect_routes(F.DEFENCE_ROUTES, log or F.access_log(also), fetch, extract)
    return {"run": out, "fetch_calls": [list(c) for c in fetch.calls], "extract_calls": extract.calls}


def run_g1(also=None):
    fetch, extract = F.FakeFetch(), F.FakeExtract()
    out = D.restricted_excluded(F.DEFENCE_PAGES, F.defence_terms(), F.AT, F.defence_register(True),
                                F.mes_invitations(), F.MES_OFFICES, F.cantonment_tenders(), F.CB_BOARDS,
                                F.GROUP1_ROUTES, F.access_log(also), fetch, extract)
    return dict(out, fetch_calls=[list(c) for c in fetch.calls], extract_calls=extract.calls)


class TestB10_01(B10Case):
    """B10.01 Only pages with an explicit permission record enter the defence civil sample, citing it."""

    def test_a_original(self):
        out = run_01()
        self.assertEqual([s["page"] for s in out["sample"]], ["P-CB-01", "P-MES-01", "P-MES-02"])
        self.assertEqual(out["excluded"], {"P-MES-03": "no_grant", "P-MES-04": "prohibited"})
        cite = {s["page"]: s["permission"] for s in out["sample"]}
        self.assertEqual(cite["P-MES-01"], {"snapshot": "mes-terms-2026-11", "rules": ["r-mes-works"],
                                            "evidence": "synthetic MES public terms page, para 3", "at": F.AT})
        self.assertEqual(cite["P-MES-02"]["rules"], ["r-mes-services"])
        self.assertTrue(F.DEFENCE_PAGES[2]["public"])  # public visibility alone never qualified P-MES-03
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        original = run_01()
        out = run_01(drop="r-mes-services")
        self.assertEqual([s["page"] for s in out["sample"]], ["P-CB-01", "P-MES-01"])
        self.assertEqual(out["excluded"], {"P-MES-02": "no_grant", "P-MES-03": "no_grant", "P-MES-04": "prohibited"})
        self.assertEqual(out["sample"], [s for s in original["sample"] if s["page"] != "P-MES-02"])

    def test_a_replay(self):
        self.assert_replay("b10-01", run_01, D01, changed=lambda: run_01(drop="r-mes-services"))


class TestB10_02(B10Case):
    """B10.02 A building maintenance invitation keeps the works office named in its header and its scope clause."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual([(r["invitation"], r["office_id"], r["parent"], r["scope_class"]) for r in out],
                         [("INV-14", "MES-GE-ALPHA", "MES-CWE-NORTH", "building-maintenance"),
                          ("INV-15", "MES-GE-ALPHA", "MES-CWE-NORTH", "civil-works")])
        self.assertEqual((out[0]["tender_no"], out[0]["scope_clause"], out[0]["civil"]),
                         ("GE-ALPHA/2026-27/14", "Clause 2", True))
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        original = run_02()
        out = run_02("Garrison Engineer (Synthetic) Beta")
        self.assertEqual((out[0]["office_printed"], out[0]["office_id"], out[0]["parent"]),
                         ("Garrison Engineer (Synthetic) Beta", "MES-GE-BETA", "MES-CWE-SOUTH"))
        for f in ("tender_no", "scope_clause", "scope_text", "scope_class", "civil"):
            self.assertEqual(out[0][f], original[0][f])
        self.assertEqual(out[1], original[1])
        err = self.rejected(run_02, "Garrison Engineer (Synthetic) Omega")
        self.assertEqual((err.reason, err.detail["printed"]), ("unregistered-works-office",
                                                               "Garrison Engineer (Synthetic) Omega"))
        bare = dict(F.mes_invitations()[0], text=F.mes_invitations()[0]["text"].replace("Issuing office: %s\n" % ALPHA, ""))
        self.assertEqual(self.rejected(D.read_mes_invitation, bare, F.MES_OFFICES).reason, "issuing-office-missing")

    def test_a_replay(self):
        self.assert_replay("b10-02", run_02, D02, changed=lambda: run_02("Garrison Engineer (Synthetic) Beta"))


class TestB10_03(B10Case):
    """B10.03 A cantonment sanitation tender names the purchasing civic authority, its local area and wards."""

    def test_a_original(self):
        out = run_03()
        self.assertEqual([(r["buyer"], r["buyer_kind"], r["local_area"], r["boundary"]) for r in out],
                         [("CB-ALPHA", "civic-authority", "Alpha Cantonment (synthetic)", ["Ward 1"]),
                          ("CB-BETA", "civic-authority", "Beta Cantonment (synthetic)", ["Ward 2"])])
        self.assertEqual(out[0]["boundary_source"], "Schedule A")
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        out = run_03("Ward 2")
        self.assertEqual(out[0]["boundary"], ["Ward 1", "Ward 2"])
        self.assertEqual((out[0]["buyer"], out[0]["local_area"], out[0]["service"]),
                         (original[0]["buyer"], original[0]["local_area"], "sanitation"))
        self.assertEqual(out[1], original[1])
        err = self.rejected(run_03, "Ward 7")
        self.assertEqual((err.reason, err.detail["wards"], err.detail["board"]),
                         ("ward-outside-local-area", ["Ward 7"], "CB-ALPHA"))

    def test_a_replay(self):
        self.assert_replay("b10-03", run_03, D03, changed=lambda: run_03("Ward 2"))


class TestB10_04(B10Case):
    """B10.04 A mixed register contributes only permitted entries with an explicit ordinary civil category."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["included"], ["R-01", "R-02", "R-03", "R-06"])
        self.assertEqual(out["excluded"], {"R-04": "not-permitted"})
        self.assertEqual(out["counts"], {"works": 1, "service": 3})
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        out = run_04(mixed=True)
        self.assertEqual(out["excluded"], {"R-04": "not-permitted", "R-05": "uncategorised"})
        self.assertEqual((out["included"], out["counts"]), (original["included"], original["counts"]))
        odd = F.defence_register() + [{"id": "R-07", "page": "P-MES-02", "category": "misc", "title": "Misc"}]
        self.assertEqual(run_04(register=odd)["excluded"]["R-07"], "ambiguous-category")

    def test_a_replay(self):
        self.assert_replay("b10-04", run_04, D04, changed=lambda: run_04(mixed=True))


class TestB10_05(B10Case):
    """B10.05 A restricted route records an access gap; its documents are never fetched or extracted."""

    def test_a_original(self):
        out = run_05()
        self.assertEqual(sorted(out["run"]["collected"]), ["RT-CB-SAN", "RT-MES-WORKS"])
        self.assertEqual(out["run"]["gaps"], [{"route": "RT-MES-STORES",
                                               "restriction": "withheld: access notice restricts specification files",
                                               "review_date": "2027-03-01", "notice": "synthetic access notice AN-2026-09",
                                               "documents_listed": 1, "documents_collected": 0,
                                               "status": "access-gap"}])
        self.assertNotIn(["RT-MES-STORES", "spec.pdf"], out["fetch_calls"])
        self.assertEqual((len(out["fetch_calls"]), out["extract_calls"]), (3, 3))
        self.assertEqual(digest(out), D05)

    def test_b_changed(self):
        original = run_05()
        out = run_05(also="RT-CB-SAN")
        self.assertEqual([g["route"] for g in out["run"]["gaps"]], ["RT-CB-SAN", "RT-MES-STORES"])
        self.assertEqual(out["run"]["gaps"][0]["review_date"], "2027-02-15")
        self.assertEqual(out["fetch_calls"], [["RT-MES-WORKS", "boq.pdf"], ["RT-MES-WORKS", "nit.pdf"]])
        self.assertEqual((sorted(out["run"]["collected"]), sorted(out["run"]["extracted"]), out["extract_calls"]),
                         (["RT-MES-WORKS"], ["RT-MES-WORKS"], 2))
        self.assertEqual(out["run"]["collected"]["RT-MES-WORKS"], original["run"]["collected"]["RT-MES-WORKS"])
        undated = [dict(F.access_log()[0], review_date=None)]
        err = self.rejected(run_05, log=undated)
        self.assertEqual((err.reason, err.detail["missing"]), ("access-entry-incomplete", ["review_date"]))

    def test_a_replay(self):
        self.assert_replay("b10-05", run_05, D05, changed=lambda: run_05(also="RT-CB-SAN"))


class TestGroupB10_1(B10Case):
    """B10-1 Restricted material is excluded from ingestion and extraction; the original replays unchanged."""

    def test_group_check(self):
        original = run_g1()
        self.assertEqual(original["sample"], ["P-CB-01", "P-MES-01", "P-MES-02"])
        self.assertEqual((original["ingested"], original["extracted"]), (["RT-CB-SAN", "RT-MES-WORKS"],) * 2)
        self.assertEqual(original["blocked_routes"], ["RT-MES-RESTR", "RT-MES-STORES"])
        self.assertEqual(original["leaked"], [])
        self.assertFalse({"RT-MES-RESTR", "RT-MES-STORES"} & {c[0] for c in original["fetch_calls"]})
        self.assertEqual(original["register"]["excluded"], {"R-04": "not-permitted", "R-05": "uncategorised"})
        self.assertEqual((original["works"], original["civic"]), (["MES-GE-ALPHA", "MES-GE-ALPHA"],
                                                                  ["CB-ALPHA", "CB-BETA"]))
        changed = run_g1(also="RT-MES-WORKS")
        self.assertEqual((changed["ingested"], changed["extracted"], changed["leaked"]), (["RT-CB-SAN"],) * 2 + ([],))
        self.assertEqual(changed["fetch_calls"], [["RT-CB-SAN", "schedule.pdf"]])
        self.assertEqual(changed["works"], original["works"])  # the public invitation text itself stays readable
        replay = run_g1()
        record = review_record("B10-1", original, changed, replay)
        self.assertTrue(record["replay_equal"])
        self.assertEqual(record["original"], DG1)
        self.assertEqual(record["diff"], ["/blocked_routes", "/extract_calls", "/extracted", "/fetch_calls", "/gaps",
                                          "/ingested"])
        self.assertEqual(changed["blocked_routes"], ["RT-MES-RESTR", "RT-MES-STORES", "RT-MES-WORKS"])
        ledger = self.ledger()
        self.assertEqual(ledger.put("b10-1-review", record), "written")
        self.assertEqual(ledger.put("b10-1-review", review_record("B10-1", original, changed, run_g1())), "duplicate")
        self.assertEqual(len(ledger.rows()), 1)
