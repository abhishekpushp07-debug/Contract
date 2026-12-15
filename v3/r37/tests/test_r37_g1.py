"""R37 group 1 (calendar changes): A, B and A-prime runs on synthetic NIT schedules and a BSPTCL replica order."""
import tempfile
import unittest

from v3.r37 import fixtures as F
from v3.r37 import schedule as S
from v3.r37.core import PrivateRecord, Rejected, digest
from v3.r37.reuse import milestone_lots


def calendar():
    cal = S.Calendar()
    F.founded_calendar(cal, "TND-1", "P1")
    F.founded_calendar(cal, "TND-1", "P2")
    return cal


class TestR37_01(unittest.TestCase):
    """R37.01 A technical-opening patch leaves submission and pre-bid dates of the lot unchanged."""

    def test_a_original(self):
        view = calendar().view()
        self.assertEqual({k: v["value"]["utc"] for k, v in view.items() if k.startswith("TND-1/P1/")},
                         {"TND-1/P1/submission": "2026-12-21T09:30:00Z", "TND-1/P1/pre_bid": "2026-12-10T05:30:00Z",
                          "TND-1/P1/technical_opening": "2026-12-21T10:30:00Z",
                          "TND-1/P1/emd_intimation": "2026-12-19T11:30:00Z"})
        with self.assertRaises(Rejected) as ambiguous:
            S.classify_label("Last date of submission and technical opening")
        self.assertEqual(ambiguous.exception.reason, "ambiguous_label")
        with self.assertRaises(Rejected) as listing:
            calendar().patch("TND-1", "P1", "Listed on", "12 December 2026 12:00", "COR-1", F.cite("COR-1", "p1"))
        self.assertEqual(listing.exception.reason, "not_a_calendar_event")

    def test_b_changed(self):
        cal = calendar()
        before = cal.view()
        rev = cal.patch("TND-1", "P1", "Technical bid opening", "22 December 2026 11:00", "COR-1",
                        F.cite("COR-1", "Corrigendum p1 item 2"))
        after = cal.view()
        self.assertEqual(after["TND-1/P1/technical_opening"]["value"]["utc"], "2026-12-22T05:30:00Z")
        self.assertEqual(after["TND-1/P1/technical_opening"]["versions"], 2)
        self.assertEqual(rev["predecessor"], cal.entries[("TND-1", "P1", "technical_opening")]["history"][0]["id"])
        for name in ("TND-1/P1/submission", "TND-1/P1/pre_bid", "TND-1/P1/emd_intimation"):
            self.assertEqual(after[name], before[name])
        self.assertEqual({k: v for k, v in after.items() if "/P2/" in k}, {k: v for k, v in before.items() if "/P2/" in k})
        self.assertIsNone(cal.patch("TND-1", "P1", "Technical bid opening", "22 December 2026 11:00", "COR-1",
                                    F.cite("COR-1", "Corrigendum p1 item 2")))
        self.assertEqual(cal.view()["TND-1/P1/technical_opening"]["versions"], 2)

    def test_a_replay(self):
        first = digest(calendar().view())
        cal = calendar()
        cal.patch("TND-1", "P1", "Technical bid opening", "22 December 2026 11:00", "COR-1", F.cite("COR-1", "p1"))
        again = calendar().view()
        self.assertEqual(digest(again), first)
        self.assertTrue(all(v["versions"] == 1 for v in again.values()))


def extension(**change):
    cal = calendar()
    ext = {"id": "EXT-1", "tender": "TND-1", "lot": "P1", "value": "28 December 2026 15:00", "verified": True,
           "predecessor": cal.current("TND-1", "P1", "submission")["id"],
           "citation": F.cite("EXT-1", "Extension order p1 para 2")}
    ext.update(change)
    return cal, ext


class TestR37_02(unittest.TestCase):
    """R37.02 A verified extension replaces the submission cutoff and keeps the earlier one as history."""

    def test_a_original(self):
        cal, ext = extension()
        rev = S.apply_extension(cal, ext)
        sub = cal.entries[("TND-1", "P1", "submission")]
        self.assertEqual(cal.current("TND-1", "P1", "submission")["value"]["utc"], "2026-12-28T09:30:00Z")
        self.assertEqual([r["value"]["utc"] for r in sub["history"]], ["2026-12-21T09:30:00Z", "2026-12-28T09:30:00Z"])
        self.assertEqual(rev["predecessor"], sub["history"][0]["id"])
        self.assertEqual(rev["citation"]["order"], "EXT-1")

    def test_b_changed(self):
        cal, ext = extension(citation={"issuer": "AUTH-PW", "order": "EXT-1", "locator": ""})
        before = cal.view()
        with self.assertRaises(Rejected) as refused:
            S.apply_extension(cal, ext)
        self.assertEqual(refused.exception.reason, "extension_unverified")
        self.assertEqual(cal.view(), before)
        self.assertEqual(cal.view()["TND-1/P1/submission"]["value"]["utc"], "2026-12-21T09:30:00Z")
        self.assertEqual(cal.view()["TND-1/P2/submission"], before["TND-1/P2/submission"])
        _, no_cite = extension(citation=None)
        with self.assertRaises(Rejected):
            S.apply_extension(cal, no_cite)

    def test_a_replay(self):
        cal, ext = extension()
        S.apply_extension(cal, ext)
        first = digest(cal.view())
        with self.assertRaises(Rejected) as twice:
            S.apply_extension(cal, ext)
        self.assertEqual(twice.exception.reason, "predecessor_mismatch")
        self.assertEqual(cal.view()["TND-1/P1/submission"]["versions"], 2)
        fresh, ext2 = extension()
        S.apply_extension(fresh, ext2)
        self.assertEqual(digest(fresh.view()), first)


ORIGINAL = [F.signed(1, "21 December 2026 15:00", "NIT")]
LISTING = [{"value": "21 December 2026 15:00", "observed_at": "2026-12-13T08:00:00Z"}]
SIBLING = [F.signed(1, "18 December 2026 17:00", "NIT-2")]


def results(revisions):
    rows = S.DerivedResults()
    outcome = [rows.refresh("TND-2", S.governing_cutoff(SIBLING)),
               rows.refresh("TND-1", S.governing_cutoff(ORIGINAL, LISTING))]
    decision = S.governing_cutoff(revisions, LISTING)
    outcome.append(rows.refresh("TND-1", decision))
    return decision, rows, outcome


class TestR37_03(unittest.TestCase):
    """R37.03 A shortened signed cutoff replaces the later date in current results despite the old listing."""

    def test_a_original(self):
        decision, rows, outcome = results(ORIGINAL)
        self.assertEqual(decision, {"cutoff": "2026-12-21T09:30:00Z", "revision": "NIT", "superseded": [],
                                    "listing_disagrees": []})
        self.assertEqual(outcome, ["added", "added", "kept"])
        self.assertEqual(rows.cutoffs(), {"TND-1": "2026-12-21T09:30:00Z", "TND-2": "2026-12-18T11:30:00Z"})

    def test_b_changed(self):
        shortened = [F.signed(2, "20 December 2026 15:00", "COR-2"), *ORIGINAL,
                     F.signed(3, "22 December 2026 15:00", "DRAFT-3", source="portal_listing")]
        decision, rows, outcome = results(shortened)
        self.assertEqual(decision, {"cutoff": "2026-12-20T09:30:00Z", "revision": "COR-2",
                                    "superseded": ["2026-12-21T09:30:00Z"],
                                    "listing_disagrees": ["2026-12-21T09:30:00Z"]})
        self.assertEqual(outcome[-1], "replaced")
        self.assertEqual(rows.cutoffs()["TND-1"], "2026-12-20T09:30:00Z")
        self.assertNotIn("2026-12-21T09:30:00Z", rows.cutoffs().values())
        self.assertEqual(rows.rows["TND-1"]["warnings"], ["listing_disagrees"])
        self.assertEqual(rows.cutoffs()["TND-2"], "2026-12-18T11:30:00Z")
        with self.assertRaises(Rejected) as dup:
            S.governing_cutoff([*ORIGINAL, F.signed(1, "20 December 2026 15:00", "COR-X")])
        self.assertEqual(dup.exception.reason, "duplicate_governing_order")

    def test_a_replay(self):
        first = results(ORIGINAL)
        results([F.signed(2, "20 December 2026 15:00", "COR-2"), *ORIGINAL])
        again = results(ORIGINAL)
        self.assertEqual(digest([again[0], again[1].rows]), digest([first[0], first[1].rows]))
        self.assertEqual(len(again[1].rows), 2)


def typed(submission_raw):
    events = {"submission": S.calendar_value(submission_raw),
              "technical_opening": S.calendar_value("23 December 2026 15:30")}
    rel = {"bid_validity": S.calendar_value(anchor="submission", offset_days=120, text="120 days from the bid due date"),
           "emd_proof": S.calendar_value(anchor="technical_opening", offset_days=-2,
                                         text="EMD proof two days before technical opening")}
    return events, {k: S.resolve(v, events) for k, v in rel.items()}


class TestR37_04(unittest.TestCase):
    """R37.04 A day-only deadline is never given a clock time, and an offset stays tied to its event."""

    def test_a_original(self):
        events, rel = typed("21 December 2026 15:00")
        self.assertEqual((events["submission"]["type"], events["submission"]["utc"]), ("instant", "2026-12-21T09:30:00Z"))
        self.assertEqual(rel["bid_validity"], {"type": "relative", "anchor": "submission", "offset_days": 120,
                                               "resolved": "2027-04-20T09:30:00Z", "precision": "instant"})
        self.assertEqual(rel["emd_proof"]["resolved"], "2026-12-21T10:00:00Z")

    def test_b_changed(self):
        _, base = typed("21 December 2026 15:00")
        events, rel = typed("21 December 2026")
        self.assertEqual(events["submission"], {"type": "local_date", "date": "2026-12-21", "utc": None,
                                                "precision": "day", "raw": "21 December 2026"})
        self.assertEqual(rel["bid_validity"], {"type": "relative", "anchor": "submission", "offset_days": 120,
                                               "resolved": "2027-04-20", "precision": "day"})
        self.assertEqual(rel["emd_proof"], base["emd_proof"])
        self.assertEqual(S.resolve(S.calendar_value(anchor="pre_bid", offset_days=1), events)["resolved"], None)

    def test_a_replay(self):
        first = typed("21 December 2026 15:00")
        typed("21 December 2026")
        self.assertEqual(digest(typed("21 December 2026 15:00")), digest(first))


def bsptcl(rows=None):
    return S.map_order(rows or F.bsptcl_rows(), F.bsptcl_listing())


class TestR37_05(unittest.TestCase):
    """R37.05 The BSPTCL replica order keeps submission, EMD intimation, opening and listing apart."""

    def test_a_original(self):
        got = bsptcl()
        self.assertEqual({k: v["utc"] for k, v in got["fields"].items()},
                         {"submission": "2026-12-21T09:30:00Z", "emd_intimation": "2026-12-22T09:30:00Z",
                          "technical_opening": "2026-12-23T10:00:00Z"})
        self.assertEqual(got["unresolved"], {})
        self.assertEqual(got["metadata"]["listed_at"], "2026-12-12T06:30:00Z")
        self.assertEqual(len({v["utc"] for v in got["fields"].values()} | {got["metadata"]["listed_at"]}), 4)

    def test_b_changed(self):
        base = bsptcl()
        for row in ({"label": "Last date of EMD intimation", "value": "12 December 2026 12:00",
                     "locator": F.BSPTCL + "tenders/list", "source": "listing"},
                    {"label": "Last date of EMD intimation", "value": "12 December 2026 12:00",
                     "locator": "Order p1 item 4", "source": "order"}):
            rows = F.bsptcl_rows()
            rows[1] = row
            got = bsptcl(rows)
            self.assertEqual(got["unresolved"], {"emd_intimation": "listing_time_not_event"})
            self.assertNotIn("emd_intimation", got["fields"])
            self.assertEqual(got["fields"], {k: v for k, v in base["fields"].items() if k != "emd_intimation"})
            self.assertEqual(got["metadata"], base["metadata"])

    def test_a_replay(self):
        first = bsptcl()
        rows = F.bsptcl_rows()
        rows[1] = dict(rows[1], value="12 December 2026 12:00")
        bsptcl(rows)
        self.assertEqual(digest(bsptcl()), digest(first))


class TestGroupR37_1(unittest.TestCase):
    """R37-1 EMD intimation, submission and technical opening never overwrite each other; replay is unchanged."""

    def scenario(self, root):
        mapped = bsptcl()
        cal = S.Calendar()
        for kind in ("submission", "emd_intimation", "technical_opening"):
            f = mapped["fields"][kind]
            cal.found("BSPTCL-46", "P1", kind, f["raw"], "ORDER-46", F.cite("ORDER-46", f["locator"], "BSPTCL"))
        before = cal.view()
        cal.patch("BSPTCL-46", "P1", "Technical bid opening", "24 December 2026 11:00", "COR-2",
                  F.cite("COR-2", "Corrigendum p1 item 2", "BSPTCL"))
        S.apply_extension(cal, {"id": "EXT-3", "tender": "BSPTCL-46", "lot": "P1", "value": "23 December 2026 15:00",
                                "verified": True, "predecessor": cal.current("BSPTCL-46", "P1", "submission")["id"],
                                "citation": F.cite("EXT-3", "Extension p1 para 1", "BSPTCL")})
        gov = S.governing_cutoff([F.signed(1, "21 December 2026 15:00", "ORDER-46"),
                                  F.signed(3, "23 December 2026 15:00", "EXT-3")],
                                 [{"value": "21 December 2026 15:00"}])
        events = {k: cal.current("BSPTCL-46", "P1", k)["value"] for k in ("submission", "technical_opening")}
        proof = S.resolve(S.calendar_value(anchor="technical_opening", offset_days=-1), events)
        after = cal.view()
        diff = {k: [before[k]["value"]["utc"], after[k]["value"]["utc"]] for k in after if before[k] != after[k]}
        record = PrivateRecord(root)
        wrote = [record.write("r37-1-diff", diff),
                 record.write("r37-1-review", {"check": "R37-1", "reviewer": "builder-only", "diff": digest(diff),
                                               "verdict": "events_independent"})]
        return before, after, diff, gov, proof, wrote, record

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            before, after, diff, gov, proof, wrote, record = self.scenario(root)
            self.assertEqual(diff, {"BSPTCL-46/P1/submission": ["2026-12-21T09:30:00Z", "2026-12-23T09:30:00Z"],
                                    "BSPTCL-46/P1/technical_opening": ["2026-12-23T10:00:00Z", "2026-12-24T05:30:00Z"]})
            self.assertEqual(after["BSPTCL-46/P1/emd_intimation"], before["BSPTCL-46/P1/emd_intimation"])
            self.assertEqual(len({v["value"]["utc"] for v in after.values()}), 3)
            self.assertEqual((gov["cutoff"], gov["listing_disagrees"]), ("2026-12-23T09:30:00Z", ["2026-12-21T09:30:00Z"]))
            self.assertEqual((proof["anchor"], proof["resolved"]), ("technical_opening", "2026-12-23T05:30:00Z"))
            self.assertEqual(wrote, [True, True])
            lots = milestone_lots()  # existing milestones projector keeps the two event types apart
            self.assertEqual((lots["02"]["submission"][-1], lots["02"]["technical_opening"]),
                             ("2026-06-22T15:00", "2026-06-23T15:00"))
            self.assertEqual(lots["01"], {"submission": ["2026-06-10T15:00"], "technical_opening": None})
            # Replay the untouched original: same digest, no new record files.
            again = self.scenario(root)
            self.assertEqual(digest(again[:5]), digest((before, after, diff, gov, proof)))
            self.assertEqual(again[5], [False, False])
            self.assertEqual(record.names(), ["r37-1-diff", "r37-1-review"])


if __name__ == "__main__":
    unittest.main()
