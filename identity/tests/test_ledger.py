from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from identity import BindingConflict, Ledger, history, resolve
from identity.fixtures import delivery, fixture


def batch(*items):
    return dict(deliveries=list(items))


def review(alias, clause, **qualifiers):
    original = delivery(reference=alias, **qualifiers)
    mirror = delivery("cross", source="press", seq=2, page=3, clause=clause, **qualifiers)
    receipt, = resolve(batch(original))["receipts"]
    mirror["approval"] = dict(operator="staff", approved_at="2026-04-04T11:00:00Z",
                              target_observation=receipt["observation_id"], cited_alias=alias)
    return batch(original, mirror)


class LedgerTests(unittest.TestCase):
    def test_stable_after_reopen_and_modified_title_and_deadline(self):
        first = delivery(reference="NIT-412", title="लेखागार", deadline="2026-06-05")
        second = delivery(reference="NIT-412", title="लेखागार!", deadline="2026-06-11", seq=2)
        with TemporaryDirectory() as root:
            path = Path(root) / "archive.sqlite"
            old = resolve(batch(first), database=path)
            tender = old["public_identity"][0]["tender_id"]
            self.assertEqual(resolve(batch(second))["public_identity"][0]["tender_id"], tender)
            new = resolve(batch(second), database=path)
            self.assertEqual(old["observations"], history(new, tender)[:1])
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            new["observations"][0]["fields"]["title"]["raw"] = "overwritten"
            with Ledger(path) as ledger:
                self.assertEqual(ledger.apply(batch(first))[0]["result"], "retry")
                chain = history(ledger.snapshot(), tender)
                self.assertEqual([e["fields"]["title"]["raw"] for e in chain], ["लेखागार", "लेखागार!"])
                self.assertEqual([e["fields"]["deadline"]["raw"] for e in chain],
                                 ["2026-06-05", "2026-06-11"])
                self.assertEqual(chain[1]["predecessor"], chain[0]["observation_id"])
                self.assertEqual(len(ledger.snapshot()["warnings"]), 2)
                for table in ("opportunities", "records", "observations", "aliases"):
                    with self.assertRaises(sqlite3.IntegrityError), ledger._db:
                        ledger._db.execute("DELETE FROM " + table)
                with self.assertRaises(sqlite3.IntegrityError), ledger._db:
                    ledger._db.execute("UPDATE observations SET event='{}'")
                with self.assertRaises(sqlite3.IntegrityError), ledger._db:
                    ledger._db.execute("INSERT OR REPLACE INTO observations SELECT * FROM observations")
                self.assertEqual(history(ledger.snapshot(), tender), chain)

    def test_identical_title_and_incomplete_ids_require_review(self):
        panel = batch(delivery("x"), delivery("y"), delivery("z", publication_id="42", bulletin="May"))
        report = resolve(panel)
        self.assertEqual(len(report["public_identity"]), 3)
        self.assertTrue(all(row["review_required"] for row in report["public_identity"]))
        self.assertTrue(all(row["provisional"] for row in report["public_identity"]))
        self.assertTrue(all(row["confidence"] == "low" for row in report["observations"]))

    def test_later_evidence_does_not_renumber(self):
        old = resolve(batch(delivery()))
        report = resolve(batch(delivery(), delivery(seq=2, reference="NIT-0009")))
        self.assertEqual(old["observations"][0], report["observations"][0])
        self.assertEqual(report["aliases"][0]["tender_id"], old["public_identity"][0]["tender_id"])
        self.assertFalse(report["public_identity"][0]["provisional"])

    def test_scope_year_round_and_suffix_are_significant(self):
        report = resolve(batch(delivery(tenant="a", portal_id="181"),
                               delivery(tenant="b", portal_id="181"),
                               delivery(source="city", portal_id="181"),
                               delivery(round="Second Call", portal_id="181"),
                               delivery(seq=2, financial_year="2025-26", portal_id="181"),
                               delivery(seq=3, financial_year="2026-27", portal_id="181"),
                               delivery("left", reference="Ab-07 /a"),
                               delivery("right", reference="Ab-07 /A"),
                               delivery("zeros", reference="Ab-7 /a"),
                               delivery("spelling", reference="Ab-07/ a")))
        self.assertEqual(len(report["public_identity"]), 9)
        self.assertEqual(len(report["aliases"]), 9)
        self.assertEqual(report["aliases"][6]["raw"], "Ab-07 /a")
        self.assertEqual(report["aliases"][6]["comparison"], "Ab-07/a")

    def test_bulletin_scopes_and_cross_source_evidence(self):
        report = resolve(batch(delivery("x", reference="R 72", publication_id="5", bulletin="March"),
                               delivery("y", publication_id="5", bulletin="April"),
                               delivery("z", source="register", reference="R 72", portal_id="72")))
        self.assertEqual(len(report["public_identity"]), 2)
        self.assertEqual(report["records"][0]["tender_id"], report["records"][2]["tender_id"])
        self.assertNotEqual(report["records"][0]["tender_id"], report["records"][1]["tender_id"])

    def test_same_fetch_with_many_records_and_changed_envelope_rejected(self):
        panel = batch(delivery("a", reference="A"), delivery("b", reference="B"))
        with Ledger() as db:
            receipts = db.apply(panel)
            self.assertNotEqual(receipts[0]["observation_id"], receipts[1]["observation_id"])
            prior = db.snapshot()
            with self.assertRaisesRegex(BindingConflict, "envelope_reused"):
                db.apply(batch(delivery("a", reference="A", title="Changed")))
            self.assertEqual(prior, db.snapshot())

    def test_mixed_alias_conflict_rolls_back_whole_batch(self):
        with Ledger() as db:
            db.apply(batch(delivery("a", portal_id="A"), delivery("b", reference="B")))
            before = db.snapshot()
            with self.assertRaisesRegex(BindingConflict, "alias_conflict"):
                db.apply(batch(delivery("ok", reference="new"),
                               delivery("conflicting", portal_id="A", reference="B")))
            self.assertEqual(db.snapshot(), before)
            with self.assertRaisesRegex(BindingConflict, "authority_conflict"):
                db.apply(batch(delivery("other", buyer="other", portal_id="A")))
            with self.assertRaisesRegex(BindingConflict, "alias_conflict"):
                db.apply(batch(delivery("b", seq=2, reference="B Second Call")))
            self.assertEqual(db.snapshot(), before)

    def test_no_removal_without_positive_evidence_or_prior_row(self):
        removed = delivery(seq=3, kind="removed", removed="removed")
        with self.assertRaises(ValueError):
            resolve(batch(removed))
        with self.assertRaises(ValueError):
            resolve(batch(delivery(), delivery(seq=2, kind="removed", removed="absent")))
        report = resolve(batch(delivery(reference="R-10"), removed))
        self.assertTrue(report["records"][0]["removed"])
        self.assertEqual(report["aliases"][0]["raw"], "R-10")
        self.assertFalse(report["public_identity"][0]["provisional"])
        with self.assertRaisesRegex(ValueError, "Out-of-order"):
            resolve(batch(delivery(seq=2), delivery(seq=1)))

    def test_review_target_and_document_coordinates(self):
        valid = fixture(22)
        report = resolve(valid)
        self.assertEqual(len(report["public_identity"]), 1)
        self.assertEqual(report["observations"][1]["approval"]["evidence"]["page"], 7)
        for fault in ("wrong_page", "unknown_target", "wrong_alias", "no_clause", "premature",
                      "other_authority", "other_year", "no_document", "fake_pdf"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                panel = deepcopy(valid)
                second = panel["deliveries"][1]
                if fault == "wrong_page":
                    second["observation"]["fields"][1]["page"] = 0
                elif fault == "fake_pdf":
                    second["observation"]["body_b64"] = "YWJj"
                elif fault == "unknown_target":
                    second["approval"]["target_observation"] = "obs-" + "0"*64
                elif fault == "wrong_alias":
                    second["approval"]["cited_alias"] = "NIT-001"
                elif fault == "no_clause":
                    second["observation"]["fields"].pop()
                elif fault == "premature":
                    second["approval"]["approved_at"] = "2026-04-01T00:00:00Z"
                else:
                    config = {"other_authority": dict(buyer="roads", page=2),
                              "other_year": dict(financial_year="2026-27", page=2),
                              "no_document": {}}[fault]
                    replacement = delivery("cross", source="cover", seq=2,
                                           clause="Reprints NIT-001/A.", **config)
                    replacement["approval"] = second["approval"]
                    panel["deliveries"][1] = replacement
                resolve(panel)

    def test_review_requires_a_whole_identifier(self):
        for printed in ("R-22.7", "7.R-22", "R-22+7", "X+R-22", "R-22:7", "7:R-22",
                        "R-22,7", "7,R-22", "R-22#7", "7#R-22", "R-22(7)", "(7)R-22",
                        "R-22X", "XR-22", "R-22/7", "7/R-22", "R-22 / 7", "7 / R-22"):
            with self.subTest(printed=printed), self.assertRaisesRegex(ValueError, "does not cite"):
                resolve(review("R-22", f"Gazette reprint of {printed}. Read the notice."))
        with self.assertRaisesRegex(ValueError, "does not cite"):
            resolve(review("R-22.7", "Gazette reprint of R-22."))
        for alias, clause in (("R-22", "Gazette reprint of R-22. Read the notice."),
                              ("R-22.7", "Reprints R-22.7."), ("R-22", 'Reprints "R-22".'),
                              ("R-22", "R-22, as issued."), ("NIT / 02", "As issued (NIT / 02).")):
            with self.subTest(clause=clause):
                result = resolve(review(alias, clause))
                self.assertEqual(len(result["public_identity"]), 1)
                self.assertEqual(result["observations"][1]["basis"], "reviewed_clause")

    def test_reviews_reject_subsets_of_other_registered_aliases(self):
        for alternate, wording in [
            (dict(reference="R-22 Second Call"), "R-22 Second Call"),
            (dict(reference="R-22 Second Call"), "R-22  sEcONd\tCALL"),
            (dict(reference="R-22 East Works"), "R-22 EAST   Works"),
            (dict(reference="R-22."), "R-22"),
            (dict(publication_id="R-22", bulletin="Public Sale"), "Public Sale R-22"),
            (dict(portal_id="Asset SALE R-22"), "asset sale R-22"),
            (dict(publication_id="R-22 Publication B", bulletin="Works"), "R-22 Publication B"),
            (dict(reference="Supplementary R-22 Office"), "supplementary R-22 Office"),
            (dict(reference="R-22", round="Third edition"), "R-22 third edition"),
            (dict(reference="R-22", financial_year="2026-27"), "2026-27 R-22"),
        ]:
            with self.subTest(printed=wording):
                first, ad = review("R-22", f"Reprint of {wording}. Applications open.")["deliveries"]
                other = delivery("other", **alternate)
                for sequence in ((first, other, ad), (first, ad, other)):
                    with self.assertRaisesRegex(ValueError, "Ambiguous"):
                        resolve(batch(*sequence))

    def test_round_indicators_require_evidence_and_rollback(self):
        for wording in ("R-22 Second Call", "R-22 SECOND    call", "2nd call R-22",
                        "R-22 Round II", "Round 2 R-22", "R-22 (Third Call)"):
            with self.subTest(printed=wording), self.assertRaisesRegex(ValueError, "Ambiguous"):
                resolve(review("R-22", f"Notice for {wording}."))
        first, ad = review("R-22", "Reprint of District East R-22.")["deliveries"]
        with Ledger() as ledger:
            ledger.apply(batch(first, delivery("other", reference="District East R-22")))
            before = ledger.snapshot()
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                ledger.apply(batch(delivery("extra", reference="new"), ad))
            self.assertEqual(ledger.snapshot(), before)

    def test_exact_citation_preserves_the_intended_round(self):
        for identifier, clause, competitor in (
                ("R-22", "Request for R-22 as issued.", "R-22A"),
                ("R-22", "Reprint of R-22. Applications are open.", "R-22 Second Call"),
                ("R-22 Second Call", "Reprint of R-22 Second Call.", "R-22"),
                ("Sale R-22", "Reprint of Sale R-22.", "R-22")):
            with self.subTest(identifier=identifier):
                first, ad = review(identifier, clause)["deliveries"]
                report = resolve(batch(first, delivery("other", reference=competitor), ad))
                self.assertEqual(len(report["public_identity"]), 2)
                events = report["observations"]
                self.assertEqual(events[0]["tender_id"], events[2]["tender_id"])
        scoped = review("R-22", "Reprint of R-22 Second Call.", round="Second Call")
        self.assertEqual(len(resolve(scoped)["public_identity"]), 1)
        first, ad = review("R-22", "Request for Canal R-22.")["deliveries"]
        unrelated = delivery("other", buyer="county", reference="Canal R-22")
        self.assertEqual(len(resolve(batch(first, unrelated, ad))["public_identity"]), 2)

    def test_invalid_inputs_and_missing_evidence_fail_closed(self):
        bad = [batch(delivery(portal_id="N / A")), batch(delivery(reference="   ")),
               batch(delivery(publication_id="B")), batch(delivery(bulletin="March")),
               batch(delivery(financial_year="2025-28")), batch(delivery(forged="x")),
               batch(delivery(extra_field="X"*2049)), batch(*[delivery()] * 257), batch()]
        for path, value in (
            ("profile.tenant", ""), ("profile.source_id", "different"),
            ("profile.evidence.kind", "third_party"), ("observation.sha256", "0"*64),
            ("observation.url", "https://wrong.example/list"),
            ("observation.processed_at", "2026-03-01T10:00:00Z"),
            ("observation.source_key", "other"), ("observation.body_b64", "YWJj"),
            ("observation.fields", []), ("kind", "archived"), ("envelope", False),
        ):
            item = delivery(reference="A")
            parent = item
            *parts, final = path.split(".")
            for part in parts:
                parent = parent[part]
            parent[final] = value
            bad.append(batch(item))
        for idx, panel in enumerate(bad):
            with self.subTest(idx=idx), self.assertRaises(ValueError):
                resolve(panel)

    def test_citations_and_extra_fields_survive_without_raw_body_or_network(self):
        panel = batch(delivery(reference="R-2", extra_division="East", deadline="31/05"))
        with patch("socket.socket", side_effect=AssertionError), \
                patch("socket.getaddrinfo", side_effect=AssertionError):
            report = resolve(panel)
        self.assertFalse(report["fetch_allowed"] or report["publication_allowed"])
        self.assertNotIn("body_b64", json.dumps(report))
        fact = report["observations"][0]["fields"]["extra_division"]
        self.assertEqual(fact["raw"], "East")
        self.assertEqual(fact["evidence"]["sha256"], report["aliases"][0]["evidence"]["sha256"])
        self.assertEqual(report["warnings"][0]["code"], "unresolved_deadline")

    def test_ledger_file_guard(self):
        with TemporaryDirectory() as tmp:
            private = Path(tmp) / "raw.sqlite"
            with sqlite3.connect(private) as db:
                db.execute("CREATE TABLE unrelated(payload)")
            db.close()
            private.chmod(0o600)
            with self.assertRaisesRegex(ValueError, "Unexpected ledger schema"):
                Ledger(private)
            link = Path(tmp) / "redirect"
            link.symlink_to(private)
            with self.assertRaises(OSError):
                Ledger(link)
            private.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "private ledger"):
                Ledger(private)
