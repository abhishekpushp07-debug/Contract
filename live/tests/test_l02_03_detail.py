"""L02.03 Read one tender detail."""
from hashlib import sha256

import _l02_support as s
from live import gepnic as g

SERVICE = g.Service(s.ORIGIN, s.SERVICE)
ROUTE = "https://etenders.demo.example/nggepnic_home_service/home/tender-details"
FIXED = s.detail(1, {"orgChain": " Demo Water Board ||North Circle||  Works Division "},
                 {"bidOpeningDate": "NA"})


def read(body, status=200, wanted=s.work_id(1)):
    request = g.plan(g.Pace(), SERVICE, "detail", now=0.0, workItemId=wanted)
    return g.read_detail(request, status, body, source_key=s.SOURCE_KEY, tenant=s.TENANT)


class Detail(s.Offline):
    def test_fixed_detail_gives_an_exact_row(self):
        digest = sha256(FIXED).hexdigest()
        self.assertEqual(read(FIXED).to_dict(), {
            "coverage": "rows", "scope": "detail", "reasons": [], "count": None,
            "params": [["workItemId", "DemoWorkItem0000000001"]], "source_key": "gepnic:demo",
            "tenant": "demo", "route": ROUTE, "body_sha256": digest,
            "rows": [{"work_item_id": "DemoWorkItem0000000001", "tender_id": "2026_DEMO_100001_1",
                      "reference": "DEMO/RD/001/2026-27",
                      "title": "Resurfacing of Lakeview Link Road Section 1",
                      "org_chain": ["Demo Water Board", "North Circle", "Works Division"],
                      "status": "Published", "stage": "To_be_Opened",
                      "published": "2026-12-14T13:25:00Z", "closing": "2026-12-22T03:30:00Z",
                      "opening": None, "estimate": None, "emd": None, "emd_exempt": None, "fee": None,
                      "processing": None, "pincode": "400001", "location": None, "worksite_read": True,  # L10.12
                      "documents": None, "documents_blocked": None, "detail_version": 4,  # L10.23, 3 since L10.31, 4 since L10.35
                      "tender_category": "Works", "product_category": None, "contract_form": None,  # L10.31
                      "tender_type": "Open Tender", "covers": 2, "payment_mode": None, "work_days": None,  # L10.35: the fixture prints these two
                      "bid_validity_days": None, "contractor_class": None, "prebid_meeting": None, "corrigenda": 0,
                      "unknown": {}, "source_key": "gepnic:demo", "tenant": "demo",
                      "route": ROUTE, "body_sha256": digest}]})

    def test_a_detail_for_another_work_item_is_refused_and_writes_nothing(self):
        state = g.commit(g.EMPTY, read(FIXED))
        mutated = read(s.detail(2))
        self.assertEqual((mutated.coverage, mutated.rows, mutated.reasons), ("unknown", (), ("id-mismatch",)))
        self.assertEqual(g.commit(state, mutated), state)

    def test_replay_of_the_same_detail_writes_nothing_new(self):
        first = g.commit(g.EMPTY, read(FIXED))
        self.assertEqual(g.commit(first, read(FIXED)), first)
        self.assertEqual(len(g.json.loads(first)), 1)

    def test_id_must_match_exactly(self):
        for value in (s.work_id(1).lower(), s.work_id(1) + " ", None, 1, s.DROP, [s.work_id(1)]):
            with self.subTest(value=value):
                outcome = read(s.detail(1, {"id": value}))
                self.assertEqual((outcome.coverage, outcome.reasons), ("unknown", ("id-mismatch",)))

    def test_org_chain_splits_on_double_pipe_into_a_trimmed_chain(self):
        for raw, chain, reason in (("Demo Water Board", ("Demo Water Board",), None),
                                   ("A || B||C", ("A", "B", "C"), None),
                                   ("A  x||B", ("A  x", "B"), None),
                                   ("A||||B", None, "org-chain-malformed"),
                                   ("A|||B", None, "org-chain-malformed"),
                                   ("A|B", None, "org-chain-malformed"),
                                   ("A|| ", None, "org-chain-malformed"),
                                   ("  ", None, "empty"), (None, None, "null"), (3, None, "not-text")):
            with self.subTest(raw=raw):
                row = read(s.detail(1, {"orgChain": raw})).rows[0]
                self.assertEqual((row.org_chain, dict(row.unknown).get("org_chain")), (chain, reason))

    def test_tender_id_is_kept_verbatim_or_marked_unknown(self):
        for raw, kept in (("2026_DEMO_100001_1", "2026_DEMO_100001_1"),
                          ("2026_ZP_NORTH_77_12", "2026_ZP_NORTH_77_12"),
                          (" 2026_DEMO_100001_1", None), ("2026_DEMO_100001_1\n", None),
                          ("2026-DEMO-100001-1", None), ("", None), (None, None), (s.DROP, None)):
            with self.subTest(raw=raw):
                outcome = read(s.detail(1, {"tenderId": raw}))
                self.assertEqual((outcome.coverage, outcome.rows[0].tender_id), ("rows", kept))
                self.assertEqual("tender_id" in dict(outcome.rows[0].unknown), kept is None)

    def test_malformed_details_are_unknown(self):
        for status, body, reason in (
                (200, b'{"tenderDetails":{}}', "detail-shape"),
                (200, b'{"tenderOtherInfo":{"tenderCriticalDates":{}}}', "detail-shape"),
                (500, s.detail(1), "http-status-500"), (200, b"", "empty-body"),
                (200, s.detail(1)[:-1], "json-invalid")):
            with self.subTest(reason=reason):
                outcome = read(body, status)
                self.assertEqual((outcome.coverage, outcome.rows, outcome.reasons), ("unknown", (), (reason,)))
        row = read(s.detail(1, None, {"bidSubEndDate": "22-12-2026 09:00", "publishDate": s.DROP})).rows[0]
        self.assertEqual(dict(row.unknown), {"closing": "date-format", "published": "missing"})
