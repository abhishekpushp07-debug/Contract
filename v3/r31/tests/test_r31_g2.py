"""R31 group 2 (file classification): A, B and A-prime runs on synthetic PDF and XLSX files."""
import unittest

from v3.r31 import classify as C
from v3.r31 import fixtures as F
from v3.r31.core import digest


class TestR31_06(unittest.TestCase):
    """R31.06 An instructions booklet stays distinct from the invitation whatever its filename."""

    def run_original(self):
        return [C.identify("NIT.pdf", F.nit_combined()), C.identify("ITB-booklet.pdf", F.itb_booklet())]

    def test_a_original(self):
        nit, booklet = self.run_original()
        self.assertEqual(nit["cover_role"], "invitation")
        self.assertEqual(nit["sections"], [{"role": "bidder_instructions", "start": [2, 1]}])
        self.assertEqual((booklet["cover_role"], booklet["label_conflict"]), ("bidder_instructions", False))
        self.assertEqual(C.invitations([nit, booklet]), ["NIT.pdf"])

    def test_b_changed(self):
        nit, _ = self.run_original()
        renamed = C.identify("Invitation.pdf", F.itb_booklet())
        self.assertEqual(renamed["cover_role"], "bidder_instructions")
        self.assertEqual((renamed["filename_hint"], renamed["label_conflict"]), ("invitation", True))
        self.assertEqual(C.invitations([nit, renamed]), ["NIT.pdf"])
        self.assertEqual(digest(C.identify("NIT.pdf", F.nit_combined())), digest(nit))

    def test_a_replay(self):
        first = self.run_original()
        C.identify("Invitation.pdf", F.itb_booklet())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR31_07(unittest.TestCase):
    """R31.07 SBD and special conditions keep separate labels even inside one file."""

    def run_original(self):
        return C.document_labels({"sbd.pdf": F.sbd(), "scc.pdf": F.scc()})

    def test_a_original(self):
        got = self.run_original()
        self.assertEqual(got["sbd.pdf"]["labels"], ["sbd", "general_conditions"])
        self.assertIsNone(got["sbd.pdf"]["special_conditions_start"])
        self.assertEqual(got["scc.pdf"]["labels"], ["special_conditions"])

    def test_b_changed(self):
        base = self.run_original()
        got = C.document_labels({"sbd.pdf": F.sbd(with_scc=True)})["sbd.pdf"]
        self.assertEqual(got["labels"], ["sbd", "general_conditions", "special_conditions"])
        self.assertEqual(got["special_conditions_start"], [2, 4])
        self.assertEqual([(s["label"], s["start"], s["end"]) for s in got["spans"][1:]],
                         [("general_conditions", [2, 1], [2, 3]), ("special_conditions", [2, 4], [2, 5])])
        self.assertEqual(got["spans"][0], base["sbd.pdf"]["spans"][0])

    def test_a_replay(self):
        first = self.run_original()
        C.document_labels({"sbd.pdf": F.sbd(with_scc=True)})
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR31_08(unittest.TestCase):
    """R31.08 An itemised rate table listed as a notice goes to classification review."""

    def run_case(self, boq_label="BOQ"):
        return [C.classify_file(boq_label, "boq.xlsx", F.rate_schedule()),
                C.classify_file("NIT", "nit.pdf", F.nit_combined()),
                C.classify_file("BOQ", "materials.xlsx", F.materials_list())]

    def test_a_original(self):
        results = self.run_case()
        self.assertEqual(C.accepted(results, "boq"), ["boq.xlsx"])
        self.assertEqual(results[0]["evidence"], {"sheets": ["Price Schedule"]})
        self.assertEqual(C.accepted(results, "invitation"), ["nit.pdf"])
        self.assertEqual((results[2]["status"], results[2]["reason"]), ("review", "unrecognised_content"))
        self.assertEqual(C.review_queue(results), ["materials.xlsx"])

    def test_b_changed(self):
        base = self.run_case()
        results = self.run_case(boq_label="Tender Notice")
        held = results[0]
        self.assertEqual((held["listed_role"], held["content_role"], held["status"], held["reason"]),
                         ("invitation", "boq", "review", "label_conflict"))
        self.assertEqual(C.review_queue(results), ["boq.xlsx", "materials.xlsx"])
        self.assertEqual(C.accepted(results, "invitation"), ["nit.pdf"])
        self.assertEqual(C.accepted(results, "boq"), [])
        self.assertEqual(digest(results[1:]), digest(base[1:]))

    def test_a_replay(self):
        first = self.run_case()
        self.run_case(boq_label="Tender Notice")
        again = self.run_case()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(C.review_queue(again), ["materials.xlsx"])


class TestR31_09(unittest.TestCase):
    """R31.09 A drawing inside an annexure stays addressable next to its forms."""

    def test_a_original(self):
        parts = C.annexure_parts("ANX-3", F.annexure_pages())
        self.assertEqual([(p["part_id"], p["role"], p["pages"]) for p in parts],
                         [("ANX-3/form-1", "form", [1]), ("ANX-3/form-2", "form", [2])])

    def test_b_changed(self):
        base = C.annexure_parts("ANX-3", F.annexure_pages())
        parts = C.annexure_parts("ANX-3", F.annexure_pages(with_drawing=True))
        self.assertEqual([(p["part_id"], p["role"], p["parent"], p["pages"]) for p in parts],
                         [("ANX-3/form-1", "form", "ANX-3", [1]),
                          ("ANX-3/drawing-site-plan", "drawing", "ANX-3", [2]),
                          ("ANX-3/form-2", "form", "ANX-3", [3])])
        forms = [p["part_id"] for p in parts if p["role"] == "form"]
        self.assertEqual(forms, [p["part_id"] for p in base])
        self.assertEqual(parts[0], base[0])

    def test_a_replay(self):
        first = C.annexure_parts("ANX-3", F.annexure_pages())
        C.annexure_parts("ANX-3", F.annexure_pages(with_drawing=True))
        self.assertEqual(digest(C.annexure_parts("ANX-3", F.annexure_pages())), digest(first))


class TestR31_10(unittest.TestCase):
    """R31.10 A pre-bid answer keeps its issuer label even when it changes eligibility."""

    ANSWER = dict(F.BEFORE, site_visit="2026-12-11")

    def run_case(self, answer=None):
        return [C.record_event("E1", "Pre-bid clarification No. 1", F.BEFORE, answer or self.ANSWER),
                C.record_event("E2", "Corrigendum No. 1", F.BEFORE, dict(F.BEFORE, bid_due="2026-12-27T15:00:00+05:30"))]

    def test_a_original(self):
        e1, e2 = self.run_case()
        self.assertEqual((e1["kind"], e1["flags"], e1["needs_review"]),
                         ("clarification", {"eligibility": False, "dates": False}, False))
        self.assertEqual((e2["kind"], e2["flags"]["dates"]), ("corrigendum", True))

    def test_b_changed(self):
        _, base_e2 = self.run_case()
        e1, e2 = self.run_case(dict(self.ANSWER, turnover_min_inr=7500000))
        self.assertEqual((e1["issuer_label"], e1["kind"]), ("Pre-bid clarification No. 1", "clarification"))
        self.assertEqual((e1["flags"]["eligibility"], e1["needs_review"]), (True, True))
        self.assertIn({"field": "turnover_min_inr", "before": 5000000, "after": 7500000, "class": "eligibility"},
                      e1["diff"])
        self.assertEqual(digest(e2), digest(base_e2))

    def test_a_replay(self):
        first = self.run_case()
        self.run_case(dict(self.ANSWER, turnover_min_inr=7500000))
        self.assertEqual(digest(self.run_case()), digest(first))


class TestGroupR31_2(unittest.TestCase):
    """R31-2 A price schedule labelled as an NIT is held for inspection, not filed as a notice."""

    def scenario(self):
        return [C.classify_file("NIT", "nit.pdf", F.nit_combined()),
                C.classify_file("NIT", "nit-annex.xlsx", F.rate_schedule())]

    def test_group(self):
        results = self.scenario()
        held = results[1]
        self.assertEqual((held["status"], held["reason"], held["content_role"]), ("review", "label_conflict", "boq"))
        self.assertEqual(C.review_queue(results), ["nit-annex.xlsx"])
        self.assertEqual(C.accepted(results, "invitation"), ["nit.pdf"])
        self.assertEqual(C.accepted(results, "boq"), [])
        again = self.scenario()
        self.assertEqual(digest(again), digest(results))
        self.assertEqual(C.review_queue(again), ["nit-annex.xlsx"])


if __name__ == "__main__":
    unittest.main()
