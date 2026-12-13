from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from indexing.model import digest
from notices import render_detail
from notices.cli import CASES, REPORT, _write, main
from notices.proofs import fixture, mutate, replay, validate


def example(number):
    return fixture(number)["request"]


def bind(request):
    request["review"]["tender_sha256"] = digest(request["archive"][0])
    return request


class NoticeDetailTests(unittest.TestCase):
    def test_public_lot_and_context(self):
        result = render_detail("bsbccl-nit04-2026", lot="02")
        self.assertEqual(result["issued"], "2026-04-30")
        lot, = result["lots"]
        self.assertEqual(lot["id"], "02")
        self.assertEqual(lot["time_zone"], "IST")
        self.assertEqual(lot["deadline"], "2026-06-22T15:00")
        self.assertEqual([(change["from"], change["to"]) for change in lot["changes"]], [
            ("2026-06-10T15:00", "2026-06-15T15:00"), ("2026-06-15T15:00", "2026-06-22T15:00")])
        self.assertEqual(lot["bidding_route"]["destination"], "Bihar eProc2")
        self.assertIsNone(lot["bidding_route"]["transaction"])
        self.assertIn("BOQ · unverified", result["html"])
        self.assertIn("04052026130035.pdf#page=2", result["html"])
        self.assertNotIn("download=", result["html"])
        other = render_detail("bsbccl-nit04-2026", lot="01")
        self.assertEqual(other["lots"][0]["changes"], [])
        self.assertNotIn("2026-06-22", other["html"])
        self.assertNotIn("Bihar eProc2", render_detail("nlsiu-academic-2025")["html"])

    def test_complete_public_sample_and_exact_lot(self):
        records = json.loads((Path(__file__).resolve().parents[2] / "data/sample.json").read_bytes())
        self.assertEqual(len(records), 18)
        for row in records:
            result = render_detail(row["id"], archive=records)
            self.assertEqual([u["id"] for u in result["lots"]], [u["id"] for u in row["lots"]])
            self.assertNotIn("download=", result["html"])
        for key, code in [("NIT-04/2026-27", "01"), ("bsbccl-nit04-2026", "1")]:
            with self.assertRaises(ValueError):
                render_detail(key, lot=code)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            render_detail(records[0]["id"], archive=[records[0], records[0]])
        records[0]["buyer"] = "Other issuer"
        result = render_detail(records[0]["id"], archive=records)
        self.assertIsNone(result["lots"][1]["bidding_route"])

    def test_binding_and_html_escaping(self):
        request = example(5)
        tender = request["archive"][0]
        tender.update(title='<button onclick="run()">', buyer="रिकॉर्ड & नगर")
        with self.assertRaisesRegex(ValueError, "edition"):
            render_detail(**request)
        tender["lots"][1]["id"] = "B/04"
        request["lot"] = "B/04"
        bind(request)
        before = deepcopy(request)
        result = render_detail(**request)
        self.assertEqual(before, request)
        self.assertEqual(result["permalink"], "/?tender=T22&lot=B%2F04")
        self.assertNotIn("<button", result["html"])
        self.assertIn("रिकॉर्ड &amp; नगर", result["html"])
        self.assertEqual(result["lots"][0]["scope"]["tenant"], "archive")
        request["review"]["lots"][0]["id"] = "C"
        with self.assertRaisesRegex(ValueError, "Unknown lot"):
            render_detail(**request)

    def test_granted_file_has_byte_and_scope_checks(self):
        for key in ("source", "issuer", "canonical_id", "tenant", "lot", "citation", "sha256", "purpose"):
            request = example(7)
            retained = request["review"]["lots"][0]["documents"][0]["retained"]
            retained["grant"][key] = "wrong"
            with self.assertRaisesRegex(ValueError, "grant"):
                render_detail(**request)
        for key in ("sha256", "body_b64", "kind"):
            request = example(7)
            retained = request["review"]["lots"][0]["documents"][0]["retained"]
            retained[key] = "summary"
            with self.assertRaises(ValueError):
                render_detail(**request)
        request = example(7)
        request["archive"][0]["lots"][0]["evidence"][0].pop("access")
        with self.assertRaisesRegex(ValueError, "Source-only"):
            render_detail(**bind(request))
        request = example(7)
        request["review"]["lots"][0]["documents"][0]["retained"].pop("grant")
        self.assertNotIn("download=", render_detail(**request)["html"])

    def test_document_links_do_not_grant_authority(self):
        for url in ("https://user@docs.example/file", "https://docs.example/file?ticket=short",
                    "https://docs.example/file?%74oken=x", "https://docs.example/f#session=2",
                    "javascript:alert(1)", "https://docs.example/a%2Fb.pdf"):
            req = example(8)
            req["archive"][0]["lots"][0]["evidence"][0]["url"] = url
            req["review"]["lots"][0]["documents"][0]["url"] = url
            with self.assertRaises(ValueError):
                render_detail(**bind(req))
        req = example(9)
        req["review"]["lots"][0]["documents"][0].update(version="V1")
        with self.assertRaises(ValueError):
            render_detail(**req)
        req = example(9)
        req["archive"][0]["lots"][0]["evidence"].append(
            dict(label="Alternate citation", url="https://works.example/files/plan.dwg#page=1"))
        with self.assertRaisesRegex(ValueError, "Conflicting document access"):
            render_detail(**bind(req))
        req = example(10)
        req["review"]["lots"][0]["missing"][0]["cited_by"] = "https://other.example/doc"
        with self.assertRaisesRegex(ValueError, "attachment gap"):
            render_detail(**req)

    def test_percentage_deposit_is_never_inferred_as_rupees(self):
        for percent in (0, 2, 100):
            req = example(8)
            unit = req["archive"][0]["lots"][0]
            unit["emdPercent"] = percent
            view = render_detail(**bind(req))
            self.assertEqual(view["lots"][0]["emd_percent"], percent)
            self.assertIsNone(view["lots"][0]["emd"])
            self.assertIn(f"Bid deposit (EMD)</dt><dd>{percent}% of tender value", view["html"])
            self.assertNotIn("Bid deposit (INR)", view["html"])
            unit["emd"] = 0
            view = render_detail(**bind(req))
            self.assertIn("Bid deposit (INR)</dt><dd>0", view["html"])
            self.assertIn(f"Reported EMD basis</dt><dd>{percent}% of tender value", view["html"])
        req = example(19)
        req["archive"][0]["lots"][0].update(emdPercent=2, emd=5000)
        view = render_detail(**bind(req))
        self.assertIsNone(view["lots"][0]["emd"])
        for value in ("₹5000", "₹6000", "Unresolved", "2% of tender value"):
            self.assertIn(value, view["html"])

    def test_dates_revision_and_lifecycle(self):
        for n, key, value in [(18, "published_ist", "2026-06-01T10:00"),
                              (20, "first_seen", "2026-05-11T00:00Z"),
                              (25, "cached_revision", 8), (26, "retired", False)]:
            req = example(n)
            req["review"][key] = value
            with self.assertRaises(ValueError):
                render_detail(**req)
        req = example(4)
        req["archive"][0]["lots"][0]["changes"][1]["from"] = "2026-06-11"
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            render_detail(**bind(req))
        req = example(16)
        req["review"]["lots"][0]["active"] = True
        with self.assertRaisesRegex(ValueError, "Conflicting lot"):
            render_detail(**req)
        req = example(17)
        req["archive"][1]["buyer"] = "Other buyer"
        with self.assertRaisesRegex(ValueError, "issuer"):
            render_detail(**req)

    def test_locator_preserves_public_query_before_page_or_cell_handoff(self):
        for case, file, anchor, label in [(12, "sbd.pdf", "#page=22", "Physical page 22"),
                                          (13, "rates.xlsx", "", "Rates!E9")]:
            req = example(case)
            url = "https://works.example/files/" + file + "?id=7"
            req["archive"][0]["lots"][0]["evidence"][0]["url"] = url
            req["review"]["lots"][0]["documents"][0]["url"] = url
            view = render_detail(**bind(req))
            locator = view["lots"][0]["documents"][0]["locator"]
            self.assertEqual(locator["url"], url + anchor)
            self.assertEqual(locator["location"], label)
            self.assertIn(f'href="{url + anchor}"', view["html"])

    def test_locators_replacements_and_outages(self):
        for cell in ("XFE1", "E10000000", "$D$0", "E9#A1"):
            req = example(13)
            req["review"]["lots"][0]["documents"][0]["locator"]["cell"] = cell
            with self.assertRaisesRegex(ValueError, "worksheet"):
                render_detail(**req)
        req = example(12)
        req["review"]["lots"][0]["documents"][0]["locator"]["physical_page"] = False
        with self.assertRaises(ValueError):
            render_detail(**req)
        req = example(11)
        req["review"]["lots"][0]["documents"][0]["supersedes"] = "V2"
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            render_detail(**req)
        req = example(24)
        req["review"]["lots"][0]["files_unavailable"]["checked"] = "2026-05-08T10:30:00Z"
        with self.assertRaisesRegex(ValueError, "outage"):
            render_detail(**req)

    def test_bounds_and_cli_does_not_echo_or_overwrite(self):
        with self.assertRaises(ValueError):
            render_detail("T22", archive=[{}] * 10000)
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()) as errors:
            base = Path(folder)
            path = base / "request.json"
            args = ["notices", "render-detail", "--input", str(path), "--out", str(base / "result")]
            for value in ['{"canonical_id":"PRIVATE","canonical_id":"T22"}', '{"canonical_id":"PRIVATE"}',
                          "x" * (2**20 + 1)]:
                path.write_text(value)
                self.assertEqual(main(args), 1)
                self.assertNotIn("PRIVATE", errors.getvalue())
                self.assertFalse((base / "result").exists())
            path.write_text(json.dumps(example(8)))
            self.assertEqual(main(args), 0)
            result = base / "result" / REPORT
            self.assertEqual(result.stat().st_mode & 0o777, 0o600)
            before = result.read_bytes()
            self.assertEqual(main(args), 1)
            self.assertEqual(before, result.read_bytes())
            path.unlink()
            path.symlink_to(result)
            self.assertEqual(main(args[:-1] + [str(base / "another")]), 1)

    def test_exclusive_publication_under_contention(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "answer"

            def save(i):
                try:
                    _write(path, dict(index=i))
                    return i
                except FileExistsError:
                    return None

            with ThreadPoolExecutor(max_workers=4) as pool:
                winner, = [i for i in pool.map(save, range(8)) if i is not None]
            self.assertEqual(json.loads((path / REPORT).read_bytes()), {"index": winner})
            self.assertEqual(list(path.iterdir()), [path / REPORT])

    def test_disk_replay_per_case_and_negative_control(self):
        self.assertEqual(CASES["C077.07"], (7, 8))
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            self.assertEqual(main(["notices", "render-detail", "--case", "all", "--out", folder]), 0)
            for n in range(1, 27):
                name = f"P077.{n:02}"
                receipt = json.loads((Path(folder) / name / REPORT).read_bytes())
                self.assertEqual(receipt["case"], name)
                self.assertEqual(receipt["pocket"], f"C077.{n-int(n > 7):02}")
                raw = json.dumps(receipt["fixture"], ensure_ascii=False, sort_keys=True).encode()
                self.assertEqual(sha256(raw).hexdigest(), receipt["input_sha256"])
                decision = replay(receipt["fixture"])
                self.assertEqual(receipt["decision"], decision)
                validate(n, decision)
                mutate(n, decision)
                with self.assertRaises(ValueError) as failure:
                    validate(n, decision)
                self.assertEqual(str(failure.exception), receipt["mutation_detected"])


if __name__ == "__main__":
    unittest.main()
