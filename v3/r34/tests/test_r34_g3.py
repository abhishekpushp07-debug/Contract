"""R34 group 3 (other conditions): A, B and A-prime runs on a synthetic conditions section."""
import tempfile
import unittest
from pathlib import Path

from v3.r34 import conditions as C
from v3.r34 import fixtures as F
from v3.r34.core import Ledger, diff, digest, without

LICENSED = {"class": "Class I", "type": "contractor registration", "jurisdiction": "Bihar"}
LEASED = {"equipment": {"hot mix plant": "lease"}, "staff": {"site engineer": 1, "quality engineer": 1}}


def table(entries):
    return [(e["clause"], e["item"], e["phrase"], e["strength"]) for e in entries]


class TestR34_11(unittest.TestCase):
    """R34.11 The Bihar Class I registration is keyed on both class and state, so a Jharkhand one misses."""

    def test_a_original(self):
        req, = C.licences(F.conditions_doc())
        self.assertEqual((req["key"], req["authority"], req["source"]["clause"]),
                         (["Bihar", "Class I", "contractor registration"], "Government of Bihar", "4.1"))
        self.assertEqual(req["wording"],
                         "The bidder shall hold a Class I contractor registration issued by the Government of Bihar.")
        self.assertEqual(C.licence_probe(req, LICENSED), [])

    def test_b_changed(self):
        packet = F.conditions_doc()
        req, = C.licences(packet)
        other_state = dict(LICENSED, jurisdiction="Jharkhand")  # same class, another state's licence
        self.assertEqual(C.licence_probe(req, other_state), ["jurisdiction"])
        self.assertEqual((req["class"], req["jurisdiction"]), ("Class I", "Bihar"))
        self.assertEqual(digest(C.bid_security(packet)), digest(C.bid_security(F.conditions_doc())))  # sibling

    def test_a_replay(self):
        first = C.licences(F.conditions_doc())
        C.licence_probe(first[0], dict(LICENSED, jurisdiction="Jharkhand"))
        self.assertEqual(digest(C.licences(F.conditions_doc())), digest(first))


class TestR34_12(unittest.TestCase):
    """R34.12 The MSE exemption line names who qualifies next to the proof it asks for, or says none is given."""

    def test_a_original(self):
        rule, = C.bid_security(F.conditions_doc())
        ex, = rule["exceptions"]
        self.assertEqual((rule["base"]["token"], rule["base"]["decimal"]), ("₹4 lakh", "400000"))
        self.assertEqual((ex["category"], ex["state"], ex["evidence"], ex["applies_to"]),
                         ("MSE", "conditional", ["Udyam registration certificate"], "base"))
        self.assertEqual(C.waiver_line(rule), "EMD ₹4 lakh (clause 4.2). Exemption only for MSE bidders, "
                                              "with Udyam registration certificate (clause 4.2).")

    def test_b_changed(self):
        base_rule, = C.bid_security(F.conditions_doc())
        packet = F.conditions_doc(waiver_evidence=False)
        rule, = C.bid_security(packet)
        ex, = rule["exceptions"]
        self.assertEqual((ex["category"], ex["state"], ex["evidence"], ex["evidence_state"]),
                         ("MSE", "conditional", [], "not_stated"))
        self.assertEqual(rule["base"], base_rule["base"])  # the base amount is never replaced by the waiver
        self.assertEqual(C.waiver_line(rule), "EMD ₹4 lakh (clause 4.2). Exemption only for MSE bidders, "
                                              "supporting evidence not stated; read the clause (clause 4.2).")
        self.assertEqual(without(C.licences(packet)), without(C.licences(F.conditions_doc())))  # sibling 4.1

    def test_a_replay(self):
        first = C.bid_security(F.conditions_doc())
        C.bid_security(F.conditions_doc(waiver_evidence=False))
        self.assertEqual(digest(C.bid_security(F.conditions_doc())), digest(first))


class TestR34_13(unittest.TestCase):
    """R34.13 A permitted equipment lease stays separate from the mandatory staffing group."""

    def test_a_original(self):
        groups = C.resources(F.conditions_doc())
        equipment, = groups["equipment"]
        staffing, = groups["staffing"]
        self.assertEqual((equipment["op"], [b["mode"] for b in equipment["branches"]], equipment["item"]),
                         ("OR", ["own", "lease"], "hot mix plant"))
        self.assertEqual((staffing["op"], staffing["mandatory"], [r["role"] for r in staffing["roles"]]),
                         ("AND", True, ["site engineer", "quality engineer"]))
        self.assertEqual(C.resources_probe(groups, LEASED),
                         {"equipment": {"hot mix plant": {"mode": "lease", "held": True}},
                          "staffing": {"missing": [], "complete": True}})

    def test_b_changed(self):
        groups = C.resources(F.conditions_doc())
        base = C.resources_probe(groups, LEASED)
        short = {"equipment": {"hot mix plant": "lease"}, "staff": {"site engineer": 1}}
        got = C.resources_probe(groups, short)
        self.assertEqual(got["staffing"], {"missing": ["quality engineer"], "complete": False})
        self.assertEqual(got["equipment"], base["equipment"])  # the lease is still a permitted branch

    def test_a_replay(self):
        groups = C.resources(F.conditions_doc())
        first = C.resources_probe(groups, LEASED)
        C.resources_probe(groups, {"equipment": {}, "staff": {}})
        again = C.resources(F.conditions_doc())
        self.assertEqual((digest(again), digest(C.resources_probe(again, LEASED))), (digest(groups), digest(first)))


class TestR34_14(unittest.TestCase):
    """R34.14 The 51% floor binds the lead partner alone; the turnover duty is held by the whole venture."""

    def test_a_original(self):
        rule, = C.joint_venture(F.conditions_doc())
        self.assertEqual((rule["party_rules"], rule["group_rules"]),
                         ([{"role": "lead partner", "min_share": "51"}],
                          [{"role": "joint venture", "obligation": "turnover", "scope": "together"}]))
        got = C.jv_probe(rule, {"lead partner": "55", "junior partner": "45"})
        self.assertEqual((got["party"][0]["below"], got["group"]["total_share"]), (False, "100"))

    def test_b_changed(self):
        rule, = C.joint_venture(F.conditions_doc())
        base = C.jv_probe(rule, {"lead partner": "55", "junior partner": "45"})
        got = C.jv_probe(rule, {"lead partner": "45", "junior partner": "55"})
        self.assertEqual((got["party"][0]["share"], got["party"][0]["below"]), ("45", True))
        self.assertEqual(got["group"], base["group"])  # the joint venture's own obligation is unchanged

    def test_a_replay(self):
        first = C.joint_venture(F.conditions_doc())
        C.jv_probe(first[0], {"lead partner": "45"})
        self.assertEqual(digest(C.joint_venture(F.conditions_doc())), digest(first))


class TestR34_15(unittest.TestCase):
    """R34.15 An optional meeting never appears among the mandatory attendance and certificate entries."""

    def test_a_original(self):
        got = C.checklist(F.conditions_doc())
        self.assertEqual(table(got["mandatory"]), [("4.6", "pre-bid meeting", "shall", "mandatory"),
                                                   ("4.7", "site inspection certificate", "shall", "mandatory")])
        self.assertEqual(table(got["not_mandatory"]), [("4.8", "briefing", "may", "optional")])

    def test_b_changed(self):
        base = C.checklist(F.conditions_doc())
        got = C.checklist(F.conditions_doc(pre_bid="may"))
        self.assertEqual(table(got["mandatory"]), [("4.7", "site inspection certificate", "shall", "mandatory")])
        self.assertEqual(table(got["not_mandatory"]), [("4.6", "pre-bid meeting", "may", "optional"),
                                                       ("4.8", "briefing", "may", "optional")])
        self.assertEqual(without(got["mandatory"][0]), without(base["mandatory"][1]))  # sibling certificate

    def test_a_replay(self):
        first = C.checklist(F.conditions_doc())
        C.checklist(F.conditions_doc(pre_bid="may"))
        self.assertEqual(digest(C.checklist(F.conditions_doc())), digest(first))


class TestGroupR34_3(unittest.TestCase):
    """R34-3 A conditional exemption never appears unconditional."""

    def scenario(self, ledger):
        out = {}
        for name, packet in (("stated", F.conditions_doc()), ("unstated", F.conditions_doc(waiver_evidence=False))):
            rule, = C.bid_security(packet)
            listed = [e["item"] for e in C.checklist(packet)["mandatory"]]
            out[name] = {"line": C.waiver_line(rule), "states": [e["state"] for e in rule["exceptions"]],
                         "base": rule["base"]["token"], "mandatory": listed}
        ledger.record("diff", "R34-3", diff(out["stated"], out["unstated"]))
        ledger.record("review", "R34-3", {"lines": [v["line"] for v in out.values()], "reviewer": "pending"})
        return out

    def test_group(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger(Path(tmp) / "review.jsonl")
            out = self.scenario(ledger)
            for view in out.values():
                self.assertEqual((view["states"], view["base"]), (["conditional"], "₹4 lakh"))
                self.assertTrue(view["line"].startswith("EMD ₹4 lakh (clause 4.2). Exemption only for MSE bidders"))
                self.assertNotIn("Udyam registration certificate", view["mandatory"])
            self.assertIn("supporting evidence not stated", out["unstated"]["line"])
            self.assertEqual(sorted(diff(out["stated"], out["unstated"])), ["line"])
            self.assertEqual(digest(self.scenario(ledger)), digest(out))
            self.assertEqual(len(ledger.rows()), 2)


if __name__ == "__main__":
    unittest.main()
