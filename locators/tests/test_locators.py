"""Offline scope, disclosure and temporal boundary checks."""
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from identity.model import encode
from manifest import discover
from manifest.fixtures import notice, review
from locators import resolve, validate
from locators.cli import CASES, REPORT, main
from locators.fixtures import DIRECTORY, ENTRY, FILES, example, fixture, materialize, renewal
from locators.proofs import prove


def change(item, old, new):
    """Model a newly saved page, including recomputed representation bindings."""
    capture = item["detail"]["capture"]
    body = b64decode(capture["body_b64"]).decode()
    if old not in body:
        raise AssertionError("Missing original attribute")
    body = body.replace(old, new).encode()
    capture.update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
    for probe in item["probes"]:
        probe.update(page_sha256=capture["sha256"])


class LocatorTests(unittest.TestCase):
    def test_expiry_to_renewal(self):
        spec = renewal()
        spec.update(file="Q-903", lot="2")
        spec["history"][1]["anchors"][0].update(href="renewed/Quantities.csv")
        panel = materialize(spec)
        initial = deepcopy(panel)
        initial["history"].pop()
        initial["as_of"] = "2026-04-06T12:29:59Z"
        with patch("socket.getaddrinfo", side_effect=AssertionError), patch(
                "socket.socket", side_effect=AssertionError):
            self.assertEqual(resolve(initial)["access_state"], "verified")
            initial["as_of"] = "2026-04-06T12:30:00Z"
            self.assertEqual(resolve(initial)["access_state"], "expired")
            result = resolve(panel)
        self.assertEqual(result["live"], [2])
        self.assertEqual(result["landing"]["url"], ENTRY)
        self.assertTrue(result["refreshes"][0]["recovered"])
        self.assertEqual(len(result["versions"]), 1)
        self.assertEqual(result["scope"]["lot"], "2")
        self.assertTrue(validate(panel, result))
        self.assertNotIn("Quantities.csv", encode(result))
        self.assertNotIn("body_b64", encode(result))
        for value in ("fetch_allowed", "download_allowed", "publication_allowed"):
            self.assertIs(result[value], False)
        result["events"][2]["receipt"]["length"] = True
        with self.assertRaisesRegex(ValueError, r"Incorrect events\.2\.receipt\.length"):
            validate(panel, result)

    def test_new_bytes_are_not_recovery(self):
        data = renewal()
        data["history"][1]["anchors"][0]["probe"]["contents"] = "N,quantity\nF,10"
        report = resolve(materialize(data))
        self.assertEqual([v["version"] for v in report["versions"]], [1, 2])
        self.assertFalse(report["refreshes"][0]["recovered"])

    def test_rebinding_a_section_fails(self):
        for old, new in (('file="B-22"', 'file="B-23"'), ('lot="1"', 'lot="2"'),
                         ('role="boq"', 'role="drawing"'), ("HAR-071", "HAR-072"),
                         ('id="HAR-071"', 'id="HAR-071" round="01"'),
                         ('complete="yes"', 'complete="no"'), ("catalogue/boq", "catalogue/other"),
                         ('visibility="public"', 'visibility="private"')):
            with self.subTest(change=old):
                panel = materialize(renewal())
                change(panel["history"][-1], old, new)
                with self.assertRaisesRegex(ValueError, "^Invalid locator evidence$"):
                    resolve(panel)

    def test_identity_and_review(self):
        for attr in ("source", "tenant", "detail", "revision", "lot", "review", "link_only"):
            with self.subTest(attr=attr):
                panel = materialize(renewal())
                detail = panel["history"][-1]["detail"]
                if attr == "source":
                    panel["policy"]["source"] += "x"
                elif attr == "tenant":
                    detail["request"]["tenant"] = "west"
                elif attr == "detail":
                    detail["capture"]["url"] = DIRECTORY + "other"
                elif attr == "revision":
                    panel["revision_id"] += "x"
                elif attr == "lot":
                    panel["lot"] = "2"
                elif attr == "review":
                    del panel["manifest"]["reviews"]
                elif attr == "link_only":
                    panel["manifest"]["reviews"][0]["access"] = "official_link_only"
                with self.assertRaises(ValueError):
                    resolve(panel)

    def test_sibling_restriction_cannot_be_ignored(self):
        panel = materialize(example())
        checklist = panel["manifest"]
        checklist["notices"] = [notice("Group 2 | Clause 8 | Drawing | url=" +
                                         DIRECTORY + "docs/boq.pdf")]
        doc, = discover(checklist, select="2")["documents"]
        checklist["reviews"].append(review(doc, "restricted", route="Office only"))
        checklist["select"] = "1"
        item = resolve(panel)["events"][0]
        self.assertEqual(item["denial"], "controlled_resource")
        self.assertIsNone(item["url"])

    def test_unknown_rights_and_gated_file(self):
        panel = materialize(example())
        del panel["manifest"]["reviews"]
        result = resolve(panel)
        self.assertEqual(result["access_state"], "unknown_access")
        self.assertIsNone(result["events"][0]["url"])
        gated = resolve(materialize(fixture(22)))
        self.assertIsNone(gated["events"][0]["url"])
        self.assertEqual(gated["access_state"], "restricted")
        self.assertEqual(gated["versions"], [])

    def test_no_hidden_request_parameter(self):
        for bad in ("?lot=01", "?lot=1&lot=1", "?lot=2", "?LOT=1", "?%6cot=2",
                    "/%2e%2e/other", "/../other", "#end", "//bad", "?lot=1;other=2"):
            with self.subTest(suffix=bad):
                spec = example()
                spec["history"][0]["anchors"][0]["href"] += bad
                with self.assertRaises(ValueError):
                    resolve(materialize(spec))
        spec = example()
        spec["history"][0]["anchors"][0]["href"] += "?other=Opaque%2BHint&lot=1"
        item = resolve(materialize(spec))["events"][0]
        self.assertEqual(item["hops"][0]["lot"], "1")
        self.assertIsNone(item["url"])
        self.assertNotIn("Opaque", encode(item))

    def test_redirect_checks(self):
        for url in ("https://untested.example/approved/boq", "http://attachments.example/approved/x",
                    "https://attachments.example/approved2/x", DIRECTORY + "docs/boq.pdf",
                    FILES + "../escape", FILES + "x?lot=2"):
            with self.subTest(destination=url):
                spec = fixture(12)
                spec["history"][0]["anchors"][0]["probe"]["redirects"][0]["location"] = url
                with self.assertRaises(ValueError):
                    resolve(materialize(spec))
        spec = fixture(12)
        spec["history"][0]["anchors"][0]["probe"]["redirects"].append(
            dict(status=307, location=FILES + "hidden.pdf?key=MarkerTemporary"))
        result = resolve(materialize(spec))
        self.assertTrue(all(h["url"] is None for h in result["events"][0]["hops"]))
        self.assertNotIn("MarkerTemporary", encode(result))
        self.assertNotIn("hidden.pdf", encode(result))
        self.assertEqual(result["access_state"], "unknown_expiry")

    def test_malformed_receipt(self):
        for changes in (dict(complete=False), dict(sha256="f"*64), dict(length=True),
                        dict(format="pdf"), dict(body_b64="----")):
            panel = materialize(renewal())
            panel["history"][0]["probes"][0]["copy"].update(changes)
            with self.assertRaises(ValueError):
                resolve(panel)
        for key in ("start_sha256", "end_sha256", "page_sha256", "ordinal", "at"):
            panel = materialize(renewal())
            panel["history"][0]["probes"][0][key] = (
                "2026-04-06T12:30:00Z" if key == "at" else 2 if key == "ordinal" else "0"*64)
            with self.assertRaises(ValueError):
                resolve(panel)
        spec = renewal()
        spec["history"][0]["anchors"][0]["probe"]["contents"] = "<html>Sign,in</html>"
        with self.assertRaises(ValueError):
            resolve(materialize(spec))

    def test_visibility_base_and_order(self):
        spec = fixture(3)
        spec["history"][0]["base"] = FILES
        spec["public_paths"].append(FILES)
        with self.assertRaises(ValueError):
            resolve(materialize(spec))
        panel = materialize(renewal())
        panel["history"].reverse()
        with self.assertRaises(ValueError):
            resolve(panel)
        panel = materialize(renewal())
        panel["history"] *= 17
        with self.assertRaises(ValueError):
            resolve(panel)
        panel = materialize(example())
        panel["public_paths"] = [ENTRY]
        record = resolve(panel)["events"][0]
        self.assertEqual(record["state"], "unreviewed_route")
        self.assertIsNone(record["url"])

    def test_ambiguous_and_one_use(self):
        spec = fixture(21)
        for item in spec["history"]:
            item["anchors"][0]["once"] = "yes"
        with self.assertRaises(ValueError):
            resolve(materialize(spec))
        spec["history"].pop()
        self.assertEqual(resolve(materialize(spec))["access_state"], "spent")
        a = spec["history"][0]["anchors"]
        a.append(deepcopy(a[0]))
        with self.assertRaises(ValueError):
            resolve(materialize(spec))

    def test_altered_metadata_does_not_echo_query(self):
        spec = example()
        a = spec["history"][0]["anchors"][0]
        a.update(href="page?x=Private%2BMarker", label="Private+Marker")
        with self.assertRaisesRegex(ValueError, "^Invalid locator evidence$") as exc:
            resolve(materialize(spec))
        self.assertIsNone(exc.exception.__context__)

    def test_cli_privacy_and_collision(self):
        with TemporaryDirectory() as temp:
            src = Path(temp) / "caller.json"
            dest = Path(temp) / "out"
            opts = ["locators", "resolve", "--input", str(src), "--out", str(dest)]
            panel = materialize(renewal())
            src.write_text(encode(panel))
            log = StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                with ThreadPoolExecutor(max_workers=2) as workers:
                    self.assertEqual(sorted(workers.map(main, [opts, opts])), [0, 1])
                target = dest / REPORT
                original = target.read_bytes()
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
                self.assertEqual(json.loads(original)["access_state"], "verified")
                for bad in ('{"PrivateMarker":1,"PrivateMarker":2}', '{"PrivateMarker":5}',
                            " " * (4 * 1024 * 1024 + 1)):
                    src.write_text(bad)
                    self.assertEqual(main(opts[:-1] + [str(dest / "another")]), 1)
                self.assertEqual(target.read_bytes(), original)
                self.assertFalse((dest / "another").exists())
            for value in ("PrivateMarker", "token=", "edition-1/bill.csv",
                          sha256(b"edition-1/bill.csv").hexdigest()):
                self.assertNotIn(value, log.getvalue() + original.decode())

    def test_saved_fixture_replay(self):
        with TemporaryDirectory() as temp, redirect_stdout(StringIO()):
            self.assertEqual(main(["locators", "resolve", "--case", "all", "--out", temp]), 0)
            for n in CASES["all"]:
                with self.subTest(n=n):
                    path = Path(temp) / f"P043.{n:02}" / REPORT
                    proof = json.loads(path.read_bytes())
                    decision = resolve(materialize(proof["fixture"]))
                    self.assertEqual(encode(decision), encode(proof["decision"]))

    def test_attribute_order_independent_of_input(self):
        spec = renewal()
        reordered = deepcopy(spec)
        for item in reordered["history"]:
            item["anchors"] = [dict(reversed(a.items())) for a in item["anchors"]]
        self.assertTrue(materialize(spec) == materialize(reordered))

    def test_ordered_cases(self):
        self.assertEqual(CASES["C043.02"], (2, 3))
        for n in CASES["all"]:
            with self.subTest(n=n):
                proof = prove(n)
                self.assertIn(n, CASES[proof["pocket"]])
                self.assertEqual(proof["case"], f"P043.{n:02}")
                self.assertEqual(proof["input_sha256"], sha256(encode(proof["fixture"]).encode()).hexdigest())
                self.assertTrue(proof["mutation_detected"])
                self.assertEqual((proof["result"], proof["replay"]), ("pass", "pass"))
