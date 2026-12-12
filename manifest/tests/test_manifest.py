"""Exercise independent lot, evidence, access and completeness boundaries."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from identity.fixtures import delivery
from identity.model import encode
from lots import scope
from manifest import discover, lookup
from manifest.cli import CASES, REPORT, main
from manifest.fixtures import BASE, detail, exit_example, fixture, invitation, listing, notice, review
from manifest.proofs import prove


class ManifestTests(unittest.TestCase):
    def test_exit(self):
        panel = exit_example()
        before = encode(panel)
        report = discover(panel)
        group, = report["lots"]
        self.assertEqual([d["role"] for d in report["documents"]], ["nit", "boq", "drawing"])
        self.assertEqual(len(group["obtained"]), 2)
        self.assertEqual(len(group["expected"]), 3)
        self.assertEqual(group["accessible_completeness"], "2/2")
        missing, = group["outstanding"]
        self.assertEqual((missing["role"], missing["reason"]), ("drawing", "expected_unlocated"))
        self.assertNotIn("body_b64", encode(report))
        self.assertFalse(any(report[k] for k in ("download_allowed", "fetch_allowed", "publication_allowed")))
        self.assertEqual(encode(panel), before)

    def test_reference_identity(self):
        panel = dict(invitation=invitation(), listings=[listing("NIT", "invitation.txt")],
                     details=[detail(("NIT", "Group 1 | url=" + BASE + "invitation.txt"),
                                     ("Form", "Group 1 | url=" + BASE + "invitation.txt"))],
                     notices=[notice("Group 1 | Sec 1 | Drawing", "Group 1 | Sec 2 | Drawing")])
        docs = discover(panel)["documents"]
        self.assertEqual([d["role"] for d in docs], ["nit", "form", "drawing", "drawing"])
        self.assertEqual(len(docs[0]["references"]), 2)
        self.assertEqual(len({r["reference_id"] for d in docs for r in d["references"]}), 5)
        self.assertEqual(len({d["document_id"] for d in docs}), 4)
        panel["reviews"] = [review(docs[0], retrieved=True)]
        del panel["listings"]
        with self.assertRaisesRegex(ValueError, "Unbound"):
            discover(panel)
        del panel["reviews"]
        self.assertEqual(discover(panel)["documents"][0]["document_id"], docs[0]["document_id"])

    def test_lot_bound_lookup_and_projection(self):
        panel = fixture(5)
        one = discover(panel, select="1")
        self.assertEqual(len(one["documents"]), 3)
        self.assertNotIn("dock.pdf", encode(one))
        doc_id = one["documents"][0]["document_id"]
        self.assertEqual(lookup(panel, "1", doc_id), one["documents"][0])
        with self.assertRaisesRegex(ValueError, "outside lot"):
            lookup(panel, "2", doc_id)
        with self.assertRaisesRegex(ValueError, "Unknown lot"):
            discover(panel, select="01")
        self.assertEqual(discover(fixture(12), select="1")["sources"], {})

    def test_import_lot_events_without_expanding_rights(self):
        panel = dict(invitation=invitation(), listings=[listing("NIT")])
        panel["invitation"]["events"][0]["documents"] = [
            dict(id="notice", role="nit", url=BASE + "NIT.pdf",
                 access="official_link_only", citation="Register, row 2", shared=True)]
        first, sibling = discover(panel)["documents"]
        self.assertEqual([first["state"], sibling["state"]], ["link_only", "link_only"])
        self.assertNotEqual(first["document_id"], sibling["document_id"])
        self.assertEqual(len(first["references"]), 2)
        panel["reviews"] = [review(first)]
        with self.assertRaisesRegex(ValueError, "Cannot expand"):
            discover(panel)

    def test_unusable_links_do_not_erase_names(self):
        panel = dict(invitation=invitation(), listings=[listing("New tender code", "bad?marker")],
                     details=[detail(("Form A", "Group 1 | url=https://other.example/path#marker"))])
        report = discover(panel)
        self.assertNotIn("marker", encode(report))
        self.assertTrue(all(d["state"] == "expected_unlocated" for d in report["documents"]))
        self.assertIsNone(report["documents"][0]["role"])
        self.assertEqual([r["code"] for r in report["warnings"]].count("unsupported_link"), 2)
        self.assertIsNone(report["lots"][0]["accessible_completeness"])

    def test_scope_and_receipts(self):
        for kind in ("tenant", "tender", "source_digest", "lot", "filename", "duplicate"):
            with self.subTest(kind=kind):
                panel = fixture(1)
                capture = panel["listings"][0]["capture"]
                if kind in ("tenant", "tender"):
                    parent = delivery(tenant="north" if kind == "tenant" else "east",
                                      reference="HAR-071" if kind == "tenant" else "HAR-71")
                    panel["invitation"]["delivery"] = parent
                    panel["invitation"]["events"][0]["scope"] = scope(parent)
                elif kind == "source_digest":
                    capture["sha256"] = "e" * 64
                elif kind == "lot":
                    panel["notices"] = [notice("Group 01 | A | Drawing")]
                elif kind == "filename":
                    panel["listings"] = [listing("BOQ", "BOQ-Lot-2.xls")]
                else:
                    panel["listings"].append(deepcopy(panel["listings"][0]))
                with self.assertRaises(ValueError):
                    discover(panel)

    def test_bad_receipts(self):
        for change in (dict(complete=False), dict(sha256="0"*64), dict(length=True),
                       dict(body_b64=""), dict(url=BASE + "other"), dict(outcome="failed"),
                       dict(at="2026-04-02T09:00:00Z"), dict(length=524289)):
            panel = fixture(18)
            panel["reviews"][0]["attempts"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                discover(panel)

    def test_rights_and_retries(self):
        for mode in ("official_link_only", "restricted", "public"):
            panel = fixture(18)
            panel["reviews"][0].update(access=mode)
            if mode == "restricted":
                panel["reviews"][0].update(route="Records desk")
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                discover(panel)
        panel = fixture(10)
        panel["reviews"] = [review(discover(panel)["documents"][0])]
        with self.assertRaisesRegex(ValueError, "Cannot expand"):
            discover(panel)
        panel = fixture(23)
        self.assertEqual(discover(panel)["lots"][0]["accessible_completeness"], "0/1")
        attempts = panel["reviews"][0]["attempts"]
        attempts.append(dict(attempts[0], at="2026-04-07T08:00:00Z"))
        self.assertEqual(discover(panel)["lots"][0]["accessible_completeness"], "1/1")
        attempts.append(dict(attempts[0]))
        with self.assertRaisesRegex(ValueError, "attempt order"):
            discover(panel)

    def test_replacements(self):
        panel = fixture(22)
        panel["details"] = [detail(("BOQ-I", "Group 2 | url=" + BASE + "first.xls"))]
        with self.assertRaisesRegex(ValueError, "replacement"):
            discover(panel)
        panel["notices"] = [notice("Group 1 | New | BOQ-II | replaces=BOQ-I",
                                   "Group 1 | Old | BOQ-I | replaces=BOQ-II", heading="Corrigendum")]
        with self.assertRaisesRegex(ValueError, "Cyclic replacement"):
            discover(panel)

    def test_limits(self):
        panel = dict(invitation=invitation())
        self.assertEqual(discover(panel)["documents"], [])
        for data in [dict(listings=[listing()] * 17),
                     dict(notices=[notice("Group 1 | A | Form", number=129)]),
                     dict(notices=[notice("Group 1 | A | Form | size=100")]),
                     dict(notices=[notice("Group 1 | A | Form | replaces=Prior")]),
                     dict(notices=["a" * 4194304])]:
            with self.assertRaises(ValueError):
                discover(dict(panel, **data))

    def test_all_cases_and_mapping(self):
        self.assertEqual(CASES["C041.24"], (24, 25))
        self.assertEqual(CASES["C041.25"], (26,))
        for n in CASES["all"]:
            with self.subTest(n=n):
                proof = prove(n)
                self.assertEqual(proof["pocket"], f"C041.{n-int(n > 24):02}")
                self.assertEqual(proof["input_sha256"], sha256(encode(proof["fixture"]).encode()).hexdigest())
                self.assertEqual(proof["decision"], discover(proof["fixture"]))

    def test_cli_exclusive_publication(self):
        with TemporaryDirectory() as private, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            path = Path(private) / "local.json"
            path.write_text(encode(exit_example()))
            args = ["manifest", "discover", "--input", str(path), "--out", private]
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertEqual(sorted(pool.map(main, [args, args])), [0, 1])
            out = Path(private) / REPORT
            self.assertEqual(json.loads(out.read_text()), discover(exit_example()))
            self.assertEqual(out.stat().st_mode & 0o077, 0)
            path.write_text('{"a":1,"a":2}')
            self.assertEqual(main(args[:-1] + [private + "/another"]), 1)
            self.assertFalse((Path(private) / "another" / REPORT).exists())
