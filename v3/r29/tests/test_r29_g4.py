"""R29 group 4 (issuer handoff): A, B and A-prime runs on synthetic attachments and official pages."""
import copy
import unittest

from v3.r29 import fixtures as F
from v3.r29 import handoff as H
from v3.r29.core import Rejected, digest

LONG_REF = "RLYDLIENGG2026TENDER000000000000000000000000077"  # synthetic unbroken portal reference


class TestR29_16(unittest.TestCase):
    """R29.16 A drawing link renders only when its attachment ID and revision match the permitted URL."""

    def run_original(self):
        return H.document_link(F.documents()[1], F.permitted())

    def test_a_original(self):
        self.assertEqual(self.run_original(), {
            "attachment": "DRG-02-A", "revision": 1,
            "href": "https://br-eproc.invalid/tender/2026_BCD_401_1/att/DRG-02-A?rev=1"})

    def test_b_changed(self):
        base = self.run_original()
        docs = F.documents()
        docs[1]["url"] = docs[0]["url"]  # lot 02 drawing now points at lot 01's drawing
        with self.assertRaises(Rejected) as refused:
            H.document_link(docs[1], F.permitted())
        self.assertEqual(refused.exception.reason, "attachment_url_mismatch")
        stale = dict(F.documents()[1], revision=2)
        with self.assertRaises(Rejected) as unknown:
            H.document_link(stale, F.permitted())
        self.assertEqual(unknown.exception.reason, "attachment_not_permitted")
        # Sibling: lot 01's drawing still links to its own attachment; the register is unchanged.
        self.assertEqual(H.document_link(docs[0], F.permitted())["href"],
                         "https://br-eproc.invalid/tender/2026_BCD_401_1/att/DRG-01-A?rev=2")
        self.assertEqual(digest(self.run_original()), digest(base))

    def test_a_replay(self):
        first = self.run_original()
        docs = F.documents()
        docs[1]["url"] = docs[0]["url"]
        with self.assertRaises(Rejected):
            H.document_link(docs[1], F.permitted())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_17(unittest.TestCase):
    """R29.17 A login-only document says so in its visible and accessible label."""

    def run_original(self):
        return [H.document_label(d) for d in F.documents()]

    def test_a_original(self):
        labels = self.run_original()
        self.assertEqual(labels[0], {"text": "Drawing DRG-01-A (rev 2)", "aria": "Drawing DRG-01-A (rev 2)",
                                     "warns": False})
        self.assertFalse(any(label["warns"] for label in labels))

    def test_b_changed(self):
        base = self.run_original()
        docs = F.documents()
        docs[2]["access"] = "login"
        labels = [H.document_label(d) for d in docs]
        self.assertEqual(labels[2], {"text": "Bill of quantities BOQ-01 (rev 1) · Sign-in required",
                                     "aria": "Bill of quantities BOQ-01 (rev 1), sign-in required on the issuer portal",
                                     "warns": True})
        entry = H.document_entry(docs[2], F.handoff_notice(), F.permitted())
        self.assertEqual((entry["kind"], entry["text"]), ("file", "Bill of quantities BOQ-01 (rev 1) · Sign-in required"))
        # Siblings unchanged.
        self.assertEqual(labels[:2], base[:2])
        del docs[0]["access"]
        with self.assertRaises(Rejected) as refused:
            H.document_label(docs[0])
        self.assertEqual(refused.exception.reason, "access_unclassified")

    def test_a_replay(self):
        first = self.run_original()
        docs = F.documents()
        docs[2]["access"] = "login"
        [H.document_label(d) for d in docs]
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_18(unittest.TestCase):
    """R29.18 Link-only documents offer the permitted source page; unavailable ones stay labelled."""

    def run_original(self):
        notice = F.handoff_notice()
        return [H.document_entry(d, notice, F.permitted()) for d in F.documents()]

    def test_a_original(self):
        entries = self.run_original()
        self.assertEqual([e["kind"] for e in entries], ["file", "file", "file"])

    def test_b_changed(self):
        base = self.run_original()
        docs = F.documents()
        docs[0]["access"], docs[2]["access"] = "link_only", "unavailable"  # first file and its lot-01 sibling
        notice = F.handoff_notice()
        entries = [H.document_entry(d, notice, F.permitted()) for d in docs]
        self.assertEqual((entries[0]["kind"], entries[0]["href"]), ("source", "https://official-bcd-401.invalid/notice"))
        self.assertEqual(entries[0]["text"], "Drawing DRG-01-A (rev 2) · Open on the official notice page")
        self.assertEqual((entries[2]["kind"], entries[2]["href"]), ("unavailable", None))
        self.assertEqual(entries[2]["text"], "Bill of quantities BOQ-01 (rev 1) · File unavailable")
        # Sibling: lot 02's public drawing is unchanged.
        self.assertEqual(entries[1], base[1])

    def test_a_replay(self):
        first = self.run_original()
        docs = F.documents()
        docs[0]["access"] = "link_only"
        H.document_entry(docs[0], F.handoff_notice(), F.permitted())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_19(unittest.TestCase):
    """R29.19 On a 320 px phone the official bid action stays reachable without horizontal scrolling."""

    def run_original(self):
        return H.phone_layout("RLY/DLI/ENGG/77/2026", 390)

    def test_a_original(self):
        layout = self.run_original()
        self.assertEqual(layout["lines"], ["RLY/DLI/ENGG/77/2026"])
        self.assertFalse(layout["horizontal_scroll"])
        self.assertTrue(layout["action_reachable"])

    def test_b_changed(self):
        base = self.run_original()
        layout = H.phone_layout(LONG_REF, 320)
        self.assertEqual(layout["lines"], [LONG_REF[:32], LONG_REF[32:]])
        self.assertEqual(layout["page_width"], 320)
        self.assertFalse(layout["horizontal_scroll"])
        self.assertEqual(layout["action"], {"x": 154, "right": 304})
        self.assertTrue(layout["action_reachable"])
        # Without wrapping the same reference overflows and pushes the action off screen (guard is live).
        unwrapped = H.phone_layout(LONG_REF, 320, wrapping=False)
        self.assertEqual((unwrapped["page_width"], unwrapped["horizontal_scroll"]), (455, True))
        self.assertFalse(unwrapped["action_reachable"])
        self.assertEqual(digest(self.run_original()), digest(base))

    def test_a_replay(self):
        first = self.run_original()
        H.phone_layout(LONG_REF, 320)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_20(unittest.TestCase):
    """R29.20 An expired attachment still leaves the canonical official notice page."""

    def run_original(self):
        return H.handoff(F.handoff_notice(), F.documents()[0], {"status": 200}, F.permitted())

    def test_a_original(self):
        h = self.run_original()
        self.assertEqual((h["attachment"]["kind"], h["fallback"]), ("file", False))
        self.assertEqual(h["official"], {"href": "https://official-bcd-401.invalid/notice",
                                         "label": "Official notice page"})

    def test_b_changed(self):
        base = self.run_original()
        h = H.handoff(F.handoff_notice(), F.documents()[0], {"status": 403, "reason": "expired"}, F.permitted())
        self.assertEqual((h["attachment"]["kind"], h["attachment"]["href"], h["fallback"]), ("failed", None, True))
        self.assertEqual(h["attachment"]["text"], "Drawing DRG-01-A (rev 2) · Link expired")
        self.assertEqual(h["official"], base["official"])
        # Sibling attachment answered normally and keeps its link.
        sibling = H.handoff(F.handoff_notice(), F.documents()[1], {"status": 200}, F.permitted())
        self.assertEqual(sibling["attachment"]["href"], F.documents()[1]["url"])
        signed = F.handoff_notice()
        signed["official_url"] = "https://official-bcd-401.invalid/notice?expires=1765700000&signature=abc"
        with self.assertRaises(Rejected) as refused:
            H.handoff(signed, F.documents()[0], {"status": 200}, F.permitted())
        self.assertEqual(refused.exception.reason, "canonical_not_stable")

    def test_a_replay(self):
        first = self.run_original()
        H.handoff(F.handoff_notice(), F.documents()[0], {"status": 410, "reason": "expired"}, F.permitted())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR29_4(unittest.TestCase):
    """R29-4 An expired file link falls back to the verified source page."""

    def scenario(self):
        notice, docs = F.handoff_notice(), F.documents()
        docs[2] = dict(docs[2], access="login")
        responses = [{"status": 410, "reason": "expired"}, {"status": 200}, {"status": 403, "reason": "expired"}]
        rows = [H.handoff(notice, d, r, F.permitted()) for d, r in zip(docs, responses)]
        layout = H.phone_layout(notice["source_record"]["tender_id"], 320)
        return rows, layout

    def test_group(self):
        rows, layout = self.scenario()
        self.assertEqual([r["fallback"] for r in rows], [True, False, True])
        self.assertEqual({r["official"]["href"] for r in rows}, {"https://official-bcd-401.invalid/notice"})
        self.assertEqual(rows[2]["attachment"]["text"], "Bill of quantities BOQ-01 (rev 1) · Sign-in required · Link expired")
        self.assertEqual(rows[1]["attachment"]["href"], F.documents()[1]["url"])
        self.assertFalse(layout["horizontal_scroll"])
        tampered = copy.deepcopy(F.documents()[0])
        tampered["url"] = F.documents()[1]["url"]
        with self.assertRaises(Rejected):
            H.handoff(F.handoff_notice(), tampered, {"status": 410, "reason": "expired"}, F.permitted())
        self.assertEqual(digest(self.scenario()), digest((rows, layout)))


if __name__ == "__main__":
    unittest.main()
