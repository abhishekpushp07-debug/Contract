"""R35 group 4 (spend and privacy): A, B and A-prime runs on synthetic cost records and clause excerpts."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from v3.r35 import fixtures as F
from v3.r35 import spend as S
from v3.r35.core import Ledger, OfflineStub, Rejected, diff, digest
from v3.r35.limits import Allowances
from v3.r35.triage import route_pages

DAY = "2026-11-30"
AT = "2026-11-30T10:00:00Z"
REV = "N1@rev-1"
FUNDED = {"spend_ceiling_minor": 300}  # test counter only; the default ceiling is zero


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name):
        return str(Path(self.tmp.name) / name)


def text_pages(body=None):
    return {r["page"]: r["text"] for r in route_pages(body or F.notice_pdf())}


class TestR35_16(Case):
    """R35.16 A free revision allowance cannot override the default zero money ceiling."""

    def run_original(self, name, config):
        caps = Allowances(self.path(name + "-caps.db"))
        caps.load_day(dict(day=DAY, sources={"S1": 40}, service=40))
        allowance = caps.reserve(REV, "S1", DAY, AT)["reserved"]
        record = S.CostRecord(self.path(name + "-cost.db"))
        return record.hold("call-1", REV, 120, config, allowance=allowance), record.rows(), caps.usage(DAY)

    def test_a_original(self):
        got, rows, _ = self.run_original("a", {"spend_ceiling_minor": 500})
        self.assertEqual(got, dict(call="call-1", state="held", reason=None, new=True))
        self.assertEqual(rows, [("call-1", None, REV, 120, "held", None, None)])

    def test_b_changed(self):
        _, _, base_usage = self.run_original("base", {"spend_ceiling_minor": 500})
        got, rows, usage = self.run_original("b", {})
        self.assertEqual((got["state"], got["reason"]), ("denied", "spend_ceiling_zero"))
        self.assertEqual(rows, [("call-1", None, REV, 120, "denied", "spend_ceiling_zero", "not_dispatched")])
        self.assertEqual(usage, base_usage)  # revision capacity left exactly as before (1 of 6 reserved)
        self.assertEqual(usage["source:S1"], dict(eligible=40, reserved=1, cap=6))
        self.assertEqual(S.ceiling_minor({"spend_ceiling_minor": None}), 0)
        with self.assertRaises(Rejected) as bad:
            S.ceiling_minor({"spend_ceiling_minor": 1.5})
        self.assertEqual(bad.exception.reason, "ceiling_not_minor_units")

    def test_a_replay(self):
        first = self.run_original("one", {"spend_ceiling_minor": 500})
        self.run_original("two", {})
        self.assertEqual(digest(self.run_original("three", {"spend_ceiling_minor": 500})), digest(first))


class TestR35_17(Case):
    """R35.17 Every call and retry has its own cost hold; failed and rejected calls are recorded."""

    def run_original(self, name, retry_estimate=100):
        record = S.CostRecord(self.path(name + ".db"))
        stub = OfflineStub("timeout", "ok")
        record.hold("C1", REV, 100, FUNDED, allowance=True)
        first = record.dispatch("C1", stub, dict(call="C1"))
        retry = record.hold("C1-r1", REV, retry_estimate, FUNDED, allowance=True, parent="C1")
        second = record.dispatch("C1-r1", stub, dict(call="C1-r1")) if retry["state"] == "held" else None
        return dict(first=first, retry=retry, second=second, rows=record.rows(), totals=record.totals(),
                    calls=len(stub.calls)), record

    def test_a_original(self):
        got, _ = self.run_original("a")
        self.assertEqual((got["first"], got["second"]), ("timeout", "ok"))
        self.assertEqual(got["rows"], [("C1", None, REV, 100, "held", None, "timeout"),
                                       ("C1-r1", "C1", REV, 100, "held", None, "ok")])
        self.assertEqual(got["totals"], dict(calls=2, held_minor=200, denied=0, failed=1, succeeded=1))

    def test_b_changed(self):
        base, _ = self.run_original("base")
        got, record = self.run_original("b", retry_estimate=201)  # unreserved funds are 300 - 100 = 200
        self.assertEqual((got["retry"]["state"], got["retry"]["reason"]), ("denied", "insufficient_unreserved_funds"))
        self.assertEqual(got["rows"][1], ("C1-r1", "C1", REV, 201, "denied", "insufficient_unreserved_funds",
                                          "not_dispatched"))
        self.assertEqual(got["rows"][0], base["rows"][0])  # the parent call's record is unchanged
        self.assertEqual(got["calls"], 1)  # the rejected retry was never dispatched
        with self.assertRaises(Rejected) as refused:
            record.dispatch("C1-r1", OfflineStub(), {})
        self.assertEqual(refused.exception.reason, "no_cost_hold")
        self.assertEqual(got["totals"], dict(calls=2, held_minor=100, denied=1, failed=1, succeeded=0))

    def test_a_replay(self):
        first, _ = self.run_original("one")
        self.run_original("two", retry_estimate=201)
        again, record = self.run_original("three")
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(record.hold("C1", REV, 100, FUNDED, allowance=True)["new"], False)
        self.assertEqual(len(record.rows()), 2)


class TestR35_18(Case):
    """R35.18 A request carries only the approved clause span, never the following clause or other pages."""

    def run_original(self, extend=0):
        pages = text_pages()
        approved = [S.clause_span(pages, 4, F.CLAUSE_41)]
        requested = [dict(approved[0], end=approved[0]["end"] + extend)]
        return S.build_request(pages, approved, requested)

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual(got["text"], F.CLAUSE_41)
        self.assertEqual(got["spans"], [dict(page=4, start=0, end=len(F.CLAUSE_41))])
        self.assertNotIn("4.2", got["text"])

    def test_b_changed(self):
        with self.assertRaises(Rejected) as wider:
            self.run_original(extend=5)  # reaches into "4.2 Performance security"
        self.assertEqual(wider.exception.reason, "span_outside_approval")
        pages = text_pages()
        approved = [S.clause_span(pages, 4, F.CLAUSE_41)]
        with self.assertRaises(Rejected) as tampered:
            S.validate_request(dict(spans=approved, text=F.CLAUSE_41 + "\n" + pages[5]), pages, approved)
        self.assertEqual(tampered.exception.reason, "payload_text_mismatch")
        other = text_pages(F.notice_pdf(pages=[["7.1 Defect liability period is twelve months."]]))
        sibling = S.build_request(other, [S.clause_span(other, 1, other[1])], [S.clause_span(other, 1, other[1])])
        self.assertEqual(sibling["text"], "7.1 Defect liability period is twelve months.")  # other file unaffected

    def test_a_replay(self):
        first = self.run_original()
        with self.assertRaises(Rejected):
            self.run_original(extend=5)
        self.assertEqual(digest(self.run_original()), digest(first))


ACCOUNT = F.CLAUSE_41[:-1] + " to bidder account no. 000011112222."  # synthetic, not a real account


def private_pages():
    pages = [list(lines) for lines in F.NOTICE_PAGES]
    pages[3] = [ACCOUNT, F.CLAUSE_42]
    return text_pages(F.notice_pdf(pages=pages))


class TestR35_19(Case):
    """R35.19 A clause carrying private bidder details stays out of any request."""

    def run_original(self, pages=None, clause=F.CLAUSE_41, clause_id="4.1"):
        pages = pages or text_pages()
        span = S.clause_span(pages, 4, clause)
        return S.model_payload(pages, [span], [span], REV, clause_id)

    def test_a_original(self):
        self.assertEqual(self.run_original(), dict(revision=REV, clause_id="4.1", clause_text=F.CLAUSE_41))

    def test_b_changed(self):
        with self.assertRaises(Rejected) as blocked:
            self.run_original(private_pages(), ACCOUNT)
        self.assertEqual(blocked.exception.reason, "private_content_detected")
        self.assertEqual(blocked.exception.detail["kinds"], ["bank_account", "long_digits"])
        sibling = self.run_original(private_pages(), F.CLAUSE_42, "4.2")  # the next clause is still clean
        self.assertEqual(sibling["clause_text"], F.CLAUSE_42)
        with self.assertRaises(Rejected) as unreviewed:
            S.screen(dict(self.run_original(), bidder="synthetic bidder"))
        self.assertEqual(unreviewed.exception.reason, "field_not_reviewed")

    def test_a_replay(self):
        first = self.run_original()
        with self.assertRaises(Rejected):
            self.run_original(private_pages(), ACCOUNT)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR35_20(Case):
    """R35.20 A suggested date one day off stays withheld; only the official clause can confirm it."""

    def run_original(self, name, closing="30/11/2026 15:00"):
        pages = text_pages()
        staging = S.Staging(self.path(name + ".db"))
        staging.stage(REV, "closing_date", closing, "page-3")
        staging.stage(REV, "emd", "INR 1,25,000.50", "page-2")
        before = staging.public(REV)
        results = [staging.review(REV, "closing_date", dict(revision=REV, clause="page-3", text=pages[3])),
                   staging.review(REV, "emd", dict(revision=REV, clause="page-2", text=pages[2]))]
        return dict(before=before, results=results, public=staging.public(REV)), staging

    def test_a_original(self):
        got, _ = self.run_original("a")
        self.assertEqual(got["before"], {})  # nothing public while awaiting review
        self.assertEqual([r["state"] for r in got["results"]], ["confirmed", "confirmed"])
        self.assertEqual(got["public"], {"closing_date": "30/11/2026 15:00", "emd": "INR 1,25,000.50"})

    def test_b_changed(self):
        got, staging = self.run_original("b", closing="01/12/2026 15:00")
        self.assertEqual(got["results"][0], dict(field="closing_date", state="withheld",
                                                 reason="suggestion_not_in_source"))
        self.assertEqual(got["public"], {"emd": "INR 1,25,000.50"})  # sibling field confirmed as before
        opening = S.Staging(self.path("c.db"))
        opening.stage(REV, "closing_date", "01/12/2026 11:00", "page-3")  # the bid opening time, not closing
        pages = text_pages()
        self.assertEqual(opening.review(REV, "closing_date", dict(revision=REV, clause="page-3",
                                                                  text=pages[3]))["state"], "withheld")

    def test_a_replay(self):
        first, _ = self.run_original("one")
        self.run_original("two", closing="01/12/2026 15:00")
        again, staging = self.run_original("three")
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(staging.rows()), 2)


class TestGroupR35_4(Case):
    """R35-4 A rejected or failed call cannot be omitted from the cost record."""

    def run_case(self, name):
        record = S.CostRecord(self.path(name + ".db"))
        stub = OfflineStub("timeout", "ok")
        record.hold("C1", REV, 100, FUNDED, allowance=True)
        record.dispatch("C1", stub, dict(call="C1"))
        record.hold("C1-r1", REV, 100, FUNDED, allowance=True, parent="C1")
        record.dispatch("C1-r1", stub, dict(call="C1-r1"))
        record.hold("C1-r2", REV, 101, FUNDED, allowance=True, parent="C1")
        try:
            S.model_payload(private_pages(), [S.clause_span(private_pages(), 4, ACCOUNT)],
                            [S.clause_span(private_pages(), 4, ACCOUNT)], REV, "4.1")
        except Rejected as refused:
            record.deny("P1", REV, refused.reason)
        record.hold("Z1", REV, 50, {}, allowance=True)  # default configuration: zero ceiling
        record.hold("H1", REV, 50, FUNDED, allowance=True)
        record.dispatch("H1", self.paid_client, dict(call="H1"))  # not an offline stub: refused at dispatch
        return record, stub

    def paid_client(self, request):
        self.paid_calls.append(request)
        return "ok"

    def test_group(self):
        self.paid_calls = []
        ledger = Ledger(Path(self.tmp.name) / "review.jsonl")
        record, stub = self.run_case("original")
        rows = record.rows()
        self.assertEqual([(r[0], r[4], r[5], r[6]) for r in rows], [
            ("C1", "held", None, "timeout"), ("C1-r1", "held", None, "ok"),
            ("C1-r2", "denied", "insufficient_unreserved_funds", "not_dispatched"),
            ("P1", "denied", "private_content_detected", "not_dispatched"),
            ("Z1", "denied", "spend_ceiling_zero", "not_dispatched"),
            ("H1", "held", None, "refused:paid_ai_off")])
        self.assertEqual(rows[5], ("H1", None, REV, 50, "held", None, "refused:paid_ai_off"))
        self.assertEqual(record.totals(), dict(calls=6, held_minor=250, denied=3, failed=2, succeeded=1))
        self.assertEqual(len(stub.calls), 2)  # only the two offline-stub calls ever ran
        self.assertEqual(self.paid_calls, [])  # the refused call never reached the paid client
        con = sqlite3.connect(record.path)
        for statement in ("DELETE FROM calls WHERE call='C1'", "UPDATE calls SET state='held' WHERE call='P1'",
                          "UPDATE calls SET outcome='ok' WHERE call='C1'", "DELETE FROM calls WHERE call='H1'",
                          "UPDATE calls SET outcome='ok' WHERE call='H1'"):
            with self.assertRaises(sqlite3.DatabaseError):
                with con:
                    con.execute(statement)
        con.close()
        self.assertEqual(record.rows(), rows)  # nothing could be omitted or rewritten
        self.assertTrue(ledger.record("diff", "R35-4", diff({}, record.totals())))
        self.assertTrue(ledger.record("review", "R35-4", dict(original=digest(rows))))
        replay, _ = self.run_case("replay")
        self.assertEqual(digest(replay.rows()), digest(rows))
        self.assertEqual(record.hold("C1-r2", REV, 101, FUNDED, allowance=True, parent="C1")["new"], False)
        with self.assertRaises(Rejected) as again:
            record.dispatch("H1", self.paid_client, dict(call="H1"))
        self.assertEqual(again.exception.reason, "already_dispatched")
        self.assertEqual(len(record.rows()), 6)
        self.assertEqual(self.paid_calls, [])
        self.assertFalse(ledger.record("review", "R35-4", dict(original=digest(replay.rows()))))


if __name__ == "__main__":
    unittest.main()
