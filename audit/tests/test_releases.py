"""Historical reads validate the entire supplied approval chain, including later links."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from audit import baseline
from audit.engine import UnlinkedRelease
from audit.fixtures import fixture
from audit.proofs import drop_predecessor, prove, verify


class Releases(unittest.TestCase):
    def test_read_old_and_new_after_review_and_verify_hashes(self):
        panel = fixture(26)
        original = baseline(dict(panel, releases=panel["releases"][:1]))
        old, new = baseline(panel), baseline(dict(panel, read="r2"))
        self.assertEqual(original["windows"], old["windows"])
        self.assertEqual(old["windows"][0]["matched"], ["R12"])
        self.assertEqual(new["windows"][0]["missing"], ["R21"])
        self.assertEqual(old["current"], "r2")
        self.assertEqual(old["history"], new["history"])
        self.assertFalse(new["identities_verified"])
        self.assertEqual(new["coverage"], "unknown")
        first, second = old["history"]
        self.assertEqual((first["status"], second["status"]), ("superseded", "current"))
        self.assertEqual(first["sha256"], original["history"][0]["sha256"])
        self.assertEqual(first["sha256"], second["predecessor_sha256"])
        for version in old["history"]:
            immutable = {k: v for k, v in version.items() if k not in ("sha256", "status")}
            data = json.dumps(immutable, sort_keys=True, ensure_ascii=False, allow_nan=False)
            self.assertEqual(sha256(data.encode()).hexdigest(), version["sha256"])
        self.assertEqual(panel, fixture(26))
        panel["releases"][0]["review"]["reason"] = "Changed annotation"
        old["windows"][0]["matched"].clear()
        self.assertEqual(first["windows"], original["windows"])
        self.assertEqual(first["review"], original["history"][0]["review"])
        changed = baseline(panel)
        self.assertNotEqual(changed["history"][0]["sha256"], first["sha256"])
        self.assertNotEqual(changed["history"][1]["sha256"], second["sha256"])

    def test_third_revision_cannot_fork_or_skip_a_predecessor(self):
        panel = fixture(26)
        third = deepcopy(panel["releases"][1])
        third.update(id="r3", predecessor="r2")
        third["review"].update(reason="Corrected job title", reviewed_at="2026-12-02T10:00:00Z")
        third["panel"]["measurements"][0]["label"] = "Reservoir works"
        panel["releases"].append(third)
        self.assertEqual(baseline(dict(panel, read="r2"))["windows"][0]["label"], "Reservoir")
        self.assertEqual(baseline(dict(panel, read="r3"))["windows"][0]["label"], "Reservoir works")
        for value in (None, "r1", "r3", "R2", "", 0, {}):
            third["predecessor"] = value
            with self.subTest(value=value), self.assertRaises(UnlinkedRelease):
                baseline(panel)

    def test_missing_or_ambiguous_approval_and_changed_frame_are_rejected(self):
        panel = fixture(26)
        for key in ("unknown", "R1", None):
            with self.subTest(read=key), self.assertRaises(ValueError):
                baseline(dict(panel, read=key))
        for path, value in (
            (("id",), "r1"), (("id",), "Ｒ１"), (("prepared_by",), "AUDITOR-B"),
            (("review", "reviewer"), "Clerk-a"), (("review", "approved"), False),
            (("review", "approved"), 1), (("review", "approved"), "yes"),
            (("review", "reviewed_at"), "2026-11-30T14:30:00+05:30"),
            (("review", "reviewed_at"), "2026-12-01T01:00:00"), (("review", "reason"), " "),
            (("review", "reason"), "Bearer private-marker"),
            (("panel", "measurements", 0, "source"), "other"), (("panel", "measurements", 0, "stratum"), "other"),
            (("panel", "measurements", 0, "start"), "2026-11-28"),
            (("panel", "measurements", 0, "collector", "invitations"), ["R21"]),
            (("panel", "measurements", 0, "reference", "invitations"), []), (("panel",), fixture(26)),
        ):
            changed = deepcopy(panel)
            node = changed["releases"][1]
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = value
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                baseline(changed)
        panel["releases"][0]["review"]["reviewed_at"] = "2026-11-27T19:00:00Z"
        with self.assertRaisesRegex(ValueError, "predates"):
            baseline(panel)

    def test_detach_and_repeat_the_historical_read(self):
        report = prove(26)
        panel = report["fixture"]
        with patch("audit.proofs.baseline", wraps=baseline) as run, self.assertRaises(UnlinkedRelease):
            drop_predecessor(panel)
        expected = fixture(26)
        expected["releases"][1]["predecessor"] = None
        run.assert_called_once_with(expected)
        self.assertEqual(panel, fixture(26))
        with patch("audit.proofs.drop_predecessor", return_value=report["decision"]), self.assertRaisesRegex(
                AssertionError, "Undetected"):
            prove(26)
        with patch("audit.proofs.drop_predecessor", side_effect=ValueError("other")), self.assertRaisesRegex(
                ValueError, "other"):
            prove(26)
        report["decision"]["history"][0]["windows"].clear()
        with self.assertRaises(AssertionError):
            verify(26, report["decision"])
