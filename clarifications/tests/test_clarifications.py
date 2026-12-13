from copy import deepcopy
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from clauses import extract_sections, open_section
from clauses.fixtures import sample
from linking.fixtures import invitation, request
from manifest.fixtures import invitation as harbour

from clarifications import parse_minutes, validate
from clarifications.cli import CASES, REPORT
from clarifications.fixtures import PHONE, fixture, packet, question


def one(entry, **options):
    return parse_minutes(packet([entry], **options))["revisions"][0]["questions"][0]


def minutes(rows, meeting="M21"):
    return dict(notice=dict(heading="Pre-bid meeting", meeting=meeting),
                minutes=dict(meeting=meeting, url="https://board.example/east/table.json", rows=rows))


class EvidenceTests(unittest.TestCase):
    def test_clause_reference_preserves_all_terms_and_subclauses(self):
        lines = ["8 Two prior contracts are required.", "8(a) Both shall be completed works.",
                 "8(b) Submit certificates, except for public works."]
        doc = sample(lines)
        source = extract_sections(doc)["sections"]
        payload = minutes([dict(id="Q14(b)", page=3, row=4, lot="1",
                                question="Please relax clause 8.", answer="Refer to clause 8")])
        payload["document_hash"] = doc["hash"]
        order = request(harbour(), ["1"], native="PB-21", payload=payload,
                        observed_at="2026-04-07T13:01:22Z")
        data = dict(orders=[order], document=doc)
        saved = deepcopy(data)
        report = parse_minutes(data)
        self.assertEqual(data, saved)
        self.assertEqual([section["raw"] for section in report["terms"]["passages"]], lines)
        row, = report["revisions"][0]["questions"]
        self.assertEqual(row["answer"], "Refer to clause 8")
        self.assertEqual(row["status"], "reference")
        self.assertIsNone(row["accepted_lot"])
        self.assertEqual(row["clause"]["context"], [s["id"] for s in source[1:]])
        self.assertEqual(open_section(doc, row["clause"]["section_id"]), source[0])
        self.assertFalse(report["alerts"] or report["applied_changes"])
        self.assertFalse(any(report[k] for k in ("publication_allowed", "download_allowed", "network_started",
                                                   "coverage_certified", "publisher_authenticated")))
        self.assertTrue(validate(saved, report))
        report["terms"]["passages"].pop()
        with self.assertRaisesRegex(ValueError, "terms.passages"):
            validate(saved, report)

    def test_document_hash_scope_and_grant(self):
        doc = sample(["6 Submit the local permit."])
        payload = minutes([question("Q1", "Permit?", "Refer to clause 6")])
        payload["document_hash"] = doc["hash"]

        def linked(parent, lot, clock="13:05:00"):
            panel = request(parent, [lot], payload=payload, observed_at=f"2026-04-07T{clock}Z")
            return dict(orders=[panel], document=doc)

        with self.assertRaises(ValueError):
            parse_minutes(linked(invitation("HAR-071", ["1"]), "1"))
        with self.assertRaises(ValueError):
            parse_minutes(linked(harbour(), "2"))
        with self.assertRaises(ValueError):
            parse_minutes(linked(harbour(), "1", "16:00:00"))
        data = linked(harbour(), "1")
        data["document"] = sample(["6 Unrelated terms."])
        with self.assertRaises(ValueError):
            parse_minutes(data)
        data = linked(harbour(), "1")
        data["document"]["source"]["manifest"]["grants"] = []
        with self.assertRaises(ValueError):
            parse_minutes(data)

    def test_unlinked_and_tampered_order(self):
        data = fixture(9)
        data["orders"][0]["candidates"] = [invitation("SEA-7", "AB", tenant="west")]
        with self.assertRaises(ValueError):
            parse_minutes(data)
        data = fixture(12)
        data["orders"][0]["amendment"]["body_sha256"] = "f"*64
        with self.assertRaises(ValueError):
            parse_minutes(data)

    def test_unproven_relaxations(self):
        row = question("Q7", "Relax clause 4?", "Clause 4 is relaxed for lot 1.")
        for doc in (None, sample(["4 General information."]), sample(["4 Proof required.", "4 Copy required."]),
                    sample(["4 Proof required.", "4(a) A certificate is mandatory."])):
            report = parse_minutes(packet([row], lots=["1"], document=doc))
            self.assertEqual(report["alerts"], [])
            self.assertEqual(report["revisions"][0]["questions"][0]["status"], "review")

    def test_identical_relaxation_reply_against_different_prior_terms(self):
        reply = "Clause 8 is relaxed for lot 1."
        row = question("Q5", "Could clause 8 be relaxed?", reply)
        examples = [
            ("8 A certificate is not required.", False),
            ("8 No minimum experience applies.", False),
            ("8 No prior experience is required.", False),
            ("8 The issuer will provide the minimum bid form.", False),
            ("8 Two completed contracts are required.", True),
        ]
        for clause, applicable in examples:
            with self.subTest(prior=clause):
                report = parse_minutes(packet([row], document=sample([clause])))
                revision, = report["revisions"]
                pair, = revision["questions"]
                self.assertEqual(pair["answer"], reply)
                self.assertEqual(pair["status"], "explicit_relaxation" if applicable else "review")
                self.assertEqual(pair["accepted_lot"], "1" if applicable else None)
                self.assertEqual(pair["material"], applicable)
                self.assertEqual(revision["audit"]["review"], [] if applicable else ["Q5"])
                self.assertEqual(len(report["alerts"]), int(applicable))
                self.assertEqual(report["applied_changes"], [])

    def test_material_requires_a_positive_applicable_bidder_obligation(self):
        cases = [
            ("A certificate is not required.", False),
            ("No minimum experience applies.", False),
            ("The issuer must submit a completion certificate.", False),
            ("Two completed works are required for lot 2.", False),
            ("Two completed works are required unless a waiver applies.", False),
            ("Two completed works are required or one similar project.", False),
            ("Two completed works are required. This rule has been withdrawn.", False),
            ("Bidders may submit a valid certificate.", False),
            ("Each bidder must have at least three years of experience.", True),
            ("Bidders shall submit a completion certificate for lot 1.", True),
            ("At least four completed similar contracts are required.", True),
        ]
        lines = [f"{n} {wording}" for n, (wording, _) in enumerate(cases, 8)]
        rows = [question(f"Q{n}", f"Relax clause {n}?", f"Clause {n} is relaxed for lot 1.", row=n)
                for n in range(8, 8+len(lines))]
        report = parse_minutes(packet(rows, document=sample(lines)))
        revision, = report["revisions"]
        for response, (wording, material) in zip(revision["questions"], cases, strict=True):
            with self.subTest(criterion=wording):
                self.assertEqual(response["material"], material)
                self.assertEqual(response["accepted_lot"], "1" if material else None)
                self.assertEqual(response["status"], "explicit_relaxation" if material else "review")
                self.assertEqual(response["id"] in revision["audit"]["review"], not material)
        self.assertEqual([a["question"] for a in report["alerts"]], ["Q16", "Q17", "Q18"])
        self.assertFalse(report["applied_changes"])

    def test_unrelated_or_negative_requests_cannot_support_concessions(self):
        queries = ["Please relax the certificate requirement under clause 7.",
                   "Do not relax clause 7.", "Does clause 7 mention the venue?",
                   "Please relax the experience requirement in clause 7."]
        rows = [question(f"Q{i}", query, "Clause 7 is relaxed for lot 1.", row=i)
                for i, query in enumerate(queries, 1)]
        data = packet(rows, document=sample(["7 Three completed works are required."]))
        report = parse_minutes(data)
        self.assertEqual(report["revisions"][0]["audit"]["review"], ["Q1", "Q2", "Q3"])
        self.assertEqual([a["question"] for a in report["alerts"]], ["Q4"])

    def test_unsupported_sources_and_dates(self):
        for lines in (["Meeting on 2026-02-30"], ["Bids close 2026-12-03", "Bids close 2026-12-08"],
                      ["Technical opening on 2026-07-03"]):
            with self.assertRaises(ValueError):
                parse_minutes(packet(lines=lines))
        for url in ("https://other.example/d.pdf", "https://board.example/d.pdf?token=private",
                    "https://board.example/../drawing.pdf"):
            with self.assertRaises(ValueError):
                parse_minutes(packet([], attachments=[dict(label="Drawing D1", url=url)]))
        payload = minutes([])
        payload["minutes"]["meeting"] = "M22"
        with self.assertRaises(ValueError):
            parse_minutes(dict(orders=[request(invitation(), payload=payload)]))


class QuestionTests(unittest.TestCase):
    def test_complete_response_and_lot_required(self):
        responses = ["yes", "accepted for lot B subject to inspection", "accepted for lot B\nnot agreed",
                     "accepted for lot b", "accepted for lot A", "accepted for lot C",
                     "Clause 8 is not relaxed for lot B.", "Refer to clause 8 or 9"]
        for answer in responses:
            result = one(question("Q02(a)(ii)", "Accept our proposal?", answer, lot="B"))
            self.assertEqual(result["answer"], answer)
            self.assertEqual(result["status"], "review")
            self.assertIsNone(result["accepted_lot"])
        good = one(question("Q01.2(iii)", "Alternate proof?", "  Accepted   for lot A.  "))
        self.assertEqual(good["accepted_lot"], "A")
        self.assertEqual(good["answer"], "  Accepted   for lot A.  ")
        with self.assertRaises(ValueError):
            one(question("Q02", "For lot A only?", "accepted for lot B", lot="B"))

    def test_never_interpret_the_question_as_the_answer(self):
        result = one(question("Q3", "Accepted for lot A?", lot="A"))
        self.assertEqual(result["status"], "unanswered")
        self.assertIsNone(result["accepted_lot"])
        result = one(question("Q3", "Approved for lot A?", "Refer to clause 10(b)", lot="A"))
        self.assertIsNone(result["clause"])
        self.assertEqual(result["warnings"], ["unresolved_clause"])
        self.assertEqual(result["clause_number"], "10(b)")

    def test_ambiguity_suppresses_prior_fragment(self):
        rows = [question("Q1", "Waive fee?", "accepted for lot A", lot="A"),
                question("Q2", "Waive guarantee?", lot="A", row=2),
                dict(page=1, row=3, candidates=["Q1", "Q2"], answer="not agreed")]
        revision, = parse_minutes(packet(rows))["revisions"]
        self.assertEqual(revision["audit"], dict(queries=2, replies=0, review=["Q1", "Q2"], unanswered=[]))
        self.assertEqual(revision["unpaired"][0]["answer"], "not agreed")
        self.assertTrue(all(q["accepted_lot"] is None for q in revision["questions"]))

    def test_row_integrity(self):
        lead = question("Q1", "Grant waiver?", "not", lot="A")
        for extra in (question("Q1", "Another question", row=2), question("Q2", "Reused location"),
                      question("Q2", "Invalid page", page=True, row=2),
                      dict(page=1, row=2, continuation="Q2", answer="agreed"),
                      dict(page=3, row=1, continuation="Q1", answer="agreed"),
                      dict(page=1, row=2, candidates=["Q1", "Q2"], answer="agreed")):
            with self.assertRaises(ValueError):
                parse_minutes(packet([lead, extra]))
        rows = [lead, dict(page=2, row=2, continuation="Q1", answer="agreed")]
        result = parse_minutes(packet(rows))["revisions"][0]["questions"][0]
        self.assertEqual((result["status"], result["answer"]), ("declined", "not\nagreed"))

    def test_private_columns_and_free_text(self):
        report = parse_minutes(fixture(21))
        self.assertNotIn(PHONE, json.dumps(report))
        self.assertTrue(report["alerts"])
        self.assertNotIn("attendees", json.dumps(report))
        for contact in (PHONE, "012 345 6789", "555.0100", "०१२३४५६७८९", "user@example.org"):
            with self.assertRaises(ValueError) as error:
                one(question("Q1", "Who can attend?", contact))
            self.assertNotIn(contact, str(error.exception))

    def test_revision_boundaries(self):
        data = fixture(25)
        data["orders"].reverse()
        with self.assertRaises(ValueError):
            parse_minutes(data)
        data = fixture(25)
        data["orders"][0] = fixture(18)["orders"][0]
        with self.assertRaises(ValueError):
            parse_minutes(data)
        data = fixture(18)
        data["orders"][0] = packet([question("Q9", "Other?")], meeting="M7")["orders"][0]
        with self.assertRaises(ValueError):
            parse_minutes(data)
        data = fixture(18)
        data["orders"][0] = packet([question("Q9", "Other?")], lots=["B"])["orders"][0]
        with self.assertRaises(ValueError):
            parse_minutes(data)


class CommandTests(unittest.TestCase):
    command = ["./tenderctl", "clarifications", "parse-minutes"]

    def test_saved_case_and_aliases(self):
        self.assertEqual(CASES["C067.06"], [6, 7])
        self.assertEqual(CASES["C067.25"], [26])
        self.assertEqual([i for j in range(1, 26) for i in CASES[f"C067.{j:02}"]], list(range(1, 27)))
        with TemporaryDirectory() as folder:
            subprocess.run(self.command+["--case", "C067.06", "--out", folder], check=True, capture_output=True)
            for i in (6, 7):
                path = Path(folder, f"P067.{i:02}", REPORT)
                payload = json.loads(path.read_bytes(), object_pairs_hook=lambda kv: dict(reversed(kv)))
                self.assertEqual(parse_minutes(payload["fixture"]), payload["decision"])
                self.assertTrue(payload["mutation_detected"])
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_exclusive_write_and_bounded_read(self):
        with TemporaryDirectory() as folder:
            src, dst = Path(folder, "private.json"), Path(folder, "result")
            src.write_text(json.dumps(fixture(21)))
            command = self.command+["--input", str(src), "--out", str(dst)]
            workers = [subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                       for _ in range(2)]
            for worker in workers:
                out, err = worker.communicate()
                self.assertNotIn(PHONE.encode(), out+err)
            self.assertEqual(sorted(w.returncode for w in workers), [0, 1])
            report = json.loads((dst / REPORT).read_bytes())
            self.assertTrue(validate(json.loads(src.read_bytes()), report))
            command[-1] = str(Path(folder, "bad"))
            for body in ('{"orders": [], "orders": []}', " "*(4*1024*1024 + 1)):
                src.write_text(body)
                self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
                self.assertFalse(Path(command[-1]).exists())
