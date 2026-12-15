"""R29 group 5 (trust and recovery): A, B and A-prime runs on synthetic searches, retries and traces."""
import copy
import unittest

from v3.r29 import firstview as V
from v3.r29 import fixtures as F
from v3.r29 import recovery as R
from v3.r29.core import Rejected, digest

CHECKED = F.editions()["E-CUR-7"]["checked_districts"]


class TestR29_21(unittest.TestCase):
    """R29.21 Zero matches name the requested districts this edition never checked as unknown."""

    def run_original(self):
        return R.zero_explanation(["br-patna", "br-gaya"], CHECKED, 0)

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"total": 0, "covered_no_match": ["br-patna", "br-gaya"],
                                               "unknown": [], "text": "No matches in checked districts"})
        self.assertIsNone(R.zero_explanation(["br-patna"], CHECKED, 3))

    def test_b_changed(self):
        base = self.run_original()
        z = R.zero_explanation(["br-patna", "br-gaya", "br-saharsa"], CHECKED, 0)
        self.assertEqual(z["unknown"], ["br-saharsa"])
        self.assertEqual(z["covered_no_match"], base["covered_no_match"])
        self.assertEqual(z["text"], "No matches in checked districts; 1 district(s) not checked: br-saharsa")
        self.assertEqual(digest(self.run_original()), digest(base))

    def test_a_replay(self):
        first = self.run_original()
        R.zero_explanation(["br-saharsa"], CHECKED, 0)
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_22(unittest.TestCase):
    """R29.22 The wider suggestion drops only the district and the obsolete cursor."""

    BASE = {"q": "road", "department": "auth-br-rcd", "district": "br-saharsa"}

    def run_original(self):
        return R.suggest_wider(dict(self.BASE))

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"filters": {"q": "road", "department": "auth-br-rcd"},
                                               "label": "Search without the district restriction"})

    def test_b_changed(self):
        base = self.run_original()
        chosen = dict(self.BASE, emd_max="250000", sort="closing", cursor="c2")
        before = copy.deepcopy(chosen)
        s = R.suggest_wider(chosen)
        self.assertEqual(s["filters"], {"q": "road", "department": "auth-br-rcd", "emd_max": "250000",
                                        "sort": "closing"})
        self.assertEqual(chosen, before)  # the contractor's own search is not mutated
        self.assertEqual(digest(self.run_original()), digest(base))
        with self.assertRaises(Rejected) as refused:
            R.suggest_wider(dict(chosen, radius="5km"))
        self.assertEqual(refused.exception.reason, "unknown_filter")
        self.assertIsNone(R.suggest_wider({"q": "road"}))

    def test_a_replay(self):
        first = self.run_original()
        R.suggest_wider(dict(self.BASE, emd_max="250000", sort="closing"))
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_23(unittest.TestCase):
    """R29.23 Retry keeps the timed-out query and stops at the configured cap."""

    QUERY = {"q": "road", "district": "br-gaya"}

    def run_original(self):
        r = R.Retry(cap=2)
        r.submit("req-1", self.QUERY)
        r.timed_out("req-1")
        retried = r.retry("req-1")
        return retried, r.answered("req-1")

    def test_a_original(self):
        retried, answered = self.run_original()
        self.assertEqual((retried["retries"], retried["query"]), (1, self.QUERY))
        self.assertEqual(answered["state"], "answered")

    def test_b_changed(self):
        r = R.Retry(cap=2)
        query = dict(self.QUERY)
        r.submit("req-1", query)
        r.submit("req-2", {"q": "school"})
        query["q"] = "edited after submit"  # the snapshot is what retries use
        for attempt in (1, 2):
            self.assertTrue(r.timed_out("req-1")["can_retry"])
            self.assertEqual(r.retry("req-1")["query"], self.QUERY)
        final = r.timed_out("req-1")  # stalled across the final permitted retry
        self.assertEqual((final["state"], final["retries"], final["can_retry"]), ("stopped", 2, False))
        self.assertEqual(final["message"], "Search stopped after 2 retries. Your query is kept.")
        with self.assertRaises(Rejected) as refused:
            r.retry("req-1")
        self.assertEqual(refused.exception.reason, "retry_not_allowed")
        # Sibling request has its own count.
        self.assertEqual(r.view("req-2")["retries"], 0)
        self.assertEqual(r.timed_out("req-2")["message"], "Search timed out. 2 retries left.")
        with self.assertRaises(Rejected):
            r.submit("req-1", self.QUERY)

    def test_a_replay(self):
        first = self.run_original()
        stalled = R.Retry(cap=2)
        stalled.submit("req-1", self.QUERY)
        for _ in range(2):
            stalled.timed_out("req-1")
            stalled.retry("req-1")
        stalled.timed_out("req-1")
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(again[1]["retries"], 1)


class TestR29_24(unittest.TestCase):
    """R29.24 The missing-department action stays outside the options and reachable when nothing matches."""

    def run_original(self):
        return R.department_picker("road", F.department_options())

    def test_a_original(self):
        p = self.run_original()
        self.assertEqual([o["value"] for o in p["options"]], ["auth-br-rcd"])
        self.assertEqual(p["tab_order"], ["search", "option:auth-br-rcd", "missing-department"])

    def test_b_changed(self):
        base = self.run_original()
        p = R.department_picker("Zila Parishad Saharsaa", F.department_options())
        self.assertEqual((p["options"], p["status"]), ([], "No matching department"))
        self.assertEqual(p["tab_order"], ["search", "missing-department"])
        self.assertEqual(p["missing_action"], {"role": "button", "text": "Department not listed? Tell us its name",
                                               "carries": "Zila Parishad Saharsaa", "outside_list": True})
        self.assertNotIn(p["missing_action"], p["options"])
        self.assertEqual(digest(self.run_original()), digest(base))

    def test_a_replay(self):
        first = self.run_original()
        R.department_picker("Zila Parishad Saharsaa", F.department_options())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR29_25(unittest.TestCase):
    """R29.25 A sampled card and its official evidence share reference, issuer and lot."""

    def run_original(self):
        return [R.trace(c, F.evidence_register()) for c in F.sampled_cards()]

    def test_a_original(self):
        rows = self.run_original()
        self.assertEqual([(r["notice"], r["status"]) for r in rows], [("BCD-501", "matched"), ("UPP-502", "matched")])

    def test_b_changed(self):
        base = self.run_original()
        cards = F.sampled_cards()
        cards[0]["evidence"] = "EV-501-01"  # sibling lot's evidence, same issuer and reference
        rows = [R.trace(c, F.evidence_register()) for c in cards]
        self.assertEqual((rows[0]["status"], rows[0]["mismatch"]), ("mismatch", ["lot"]))
        self.assertEqual(rows[1], base[1])
        cards[0]["evidence"] = "EV-999"
        self.assertEqual(R.trace(cards[0], F.evidence_register())["status"], "no_permitted_evidence")

    def test_a_replay(self):
        first = self.run_original()
        cards = F.sampled_cards()
        cards[0]["evidence"] = "EV-501-01"
        R.trace(cards[0], F.evidence_register())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR29_5(unittest.TestCase):
    """R29-5 A failed search must differ visibly from a valid zero-match search."""

    def scenario(self):
        edition = F.editions()["E-CUR-7"]
        request = {"q": "hostel", "district": "br-patna", "sort": "closing"}
        zero = V.search(edition, request)
        retry = R.Retry(cap=1)
        retry.submit("req-9", request)
        first = retry.timed_out("req-9")
        first_state = R.result_state({"kind": "failed", "reason": first["message"]}, request, edition, first)
        retry.retry("req-9")
        stopped = retry.timed_out("req-9")
        return {
            "zero": R.result_state({"kind": "ok", "ids": zero["ids"]}, request, edition),
            "first_failure": first_state,
            "failed": R.result_state({"kind": "failed", "reason": stopped["message"]}, request, edition, stopped),
            "unchecked": R.result_state({"kind": "ok", "ids": []}, dict(request, district="br-saharsa"), edition),
            "picker": R.department_picker("hostel board", F.department_options())["tab_order"],
        }

    def test_group(self):
        s = self.scenario()
        zero, failed = s["zero"], s["failed"]
        self.assertEqual((zero["heading"], zero["role"], zero["count"]), ("0 notices", "status", 0))
        self.assertEqual((failed["heading"], failed["role"], failed["count"]), ("Search failed", "alert", None))
        # Under the cap the failure offers Retry; once stopped at the cap it does not (R29.23).
        self.assertEqual(s["first_failure"]["actions"], ["retry"])
        self.assertEqual(s["first_failure"]["detail"], "Search timed out. 1 retry left.")
        self.assertNotIn("retry", failed["actions"])
        self.assertEqual(failed["actions"], ["edit_search"])
        self.assertEqual(failed["detail"], "Search stopped after 1 retry. Your query is kept.")
        self.assertEqual(failed["query_kept"], {"q": "hostel", "district": "br-patna", "sort": "closing"})
        self.assertEqual(zero["actions"], ["wider_search"])
        self.assertEqual(zero["suggestion"]["filters"], {"q": "hostel", "sort": "closing"})
        self.assertEqual(zero["coverage"]["covered_no_match"], ["br-patna"])
        self.assertEqual(s["unchecked"]["coverage"]["unknown"], ["br-saharsa"])
        differing = [k for k in ("heading", "role", "count", "actions") if zero[k] != failed[k]]
        self.assertEqual(differing, ["heading", "role", "count", "actions"])
        self.assertEqual(s["picker"], ["search", "missing-department"])
        self.assertEqual(digest(self.scenario()), digest(s))


if __name__ == "__main__":
    unittest.main()
