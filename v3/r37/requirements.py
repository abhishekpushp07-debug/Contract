"""R37 group 4 (requirement updates): branch patches, turnover rules, EMD exemptions, authority and holds."""
import copy
import re

from v3.r37.core import Rejected

SCALE = {"crore": 10**7, "lakh": 10**5, "lakhs": 10**5, "inr": 1, "rs": 1}


def patch_branch(group, patch):
    """R37.16 Change one alternative, found by clause and branch key, and copy the rest of the group as is."""
    if patch.get("clause") != group["clause"]:
        raise Rejected("clause_mismatch", clause=patch.get("clause"))
    if not patch.get("branch"):
        raise Rejected("branch_required", clause=group["clause"])
    if patch["branch"] not in group["branches"]:
        raise Rejected("unknown_branch", branch=patch["branch"])
    out = copy.deepcopy(group)
    branch = out["branches"][patch["branch"]]
    branch["history"] = branch.get("history", []) + [{"order": patch["order"], "before": branch[patch["field"]]}]
    branch[patch["field"]] = patch["value"]
    branch["citation"] = patch["citation"]
    return out


def turnover_rule(text, citation):
    """R37.17 Normalise 'Average annual turnover of last 3 FY >= INR 2.5 crore' into comparable parts."""
    m = re.fullmatch(r"(?P<period>.+?)\s*(?P<op>>=|>)\s*(?P<cur>INR|Rs\.?)\s*(?P<num>[0-9][0-9,]*(?:\.[0-9]+)?)\s*"
                     r"(?P<unit>crore|lakhs?|)", " ".join(text.split()), re.I)
    if not m:
        raise Rejected("unparsed_turnover", text=text)
    num = m["num"].replace(",", "")
    whole, _, frac = num.partition(".")
    scale = SCALE[(m["unit"] or "inr").lower()]
    amount = int(whole) * scale + (int(frac) * scale // 10 ** len(frac) if frac else 0)
    return {"period": " ".join(m["period"].casefold().split()), "operator": m["op"], "currency": "INR",
            "amount": amount, "text": text, "citation": citation}


def compare_turnover(old, new):
    """R37.17 Match on period, operator and currency; then compare the scaled amount."""
    if (old["period"], old["operator"], old["currency"]) != (new["period"], new["operator"], new["currency"]):
        return "review_needed"
    return "unchanged" if old["amount"] == new["amount"] else "replaced"


def inr(amount):
    s = str(amount)
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "INR " + ",".join(([head] if head else []) + groups + [tail])


class FinancialSummary:
    """R37.17 Current financial summary regenerated only when a matched rule really changed."""

    def __init__(self, rules):
        self.rules, self.history, self.builds, self.held = dict(rules), [], 0, {}
        self.summary = self._build()

    def _build(self):
        self.builds += 1
        return {name: ({"state": "suspended", "value": None, "pending": [self.held[name]]} if name in self.held else
                       f"{r['period']} {r['operator']} {inr(r['amount'])}") for name, r in sorted(self.rules.items())}

    def suspend(self, name, pending):
        """R37-4 Withdraw a figure whose replacement clause is still unverified; never show the old one as current."""
        if name not in self.rules:
            raise Rejected("unknown_rule", name=name)
        if self.held.get(name) != pending:
            self.held[name] = pending
            self.summary = self._build()
        return self.summary[name]

    def amend(self, name, rule):
        verdict = compare_turnover(self.rules[name], rule)
        if verdict == "replaced":
            self.history.append(self.rules[name])
            self.rules[name] = rule
        lifted = verdict != "review_needed" and self.held.pop(name, None) is not None
        if verdict == "replaced" or lifted:
            self.summary = self._build()
        return verdict


class EmdConditions:
    """R37.18 Category exemptions with validity; current conditions come from surviving exemptions only."""

    def __init__(self, amount, exemptions):
        self.amount = amount
        self.rows = [dict(e, valid_to=None) for e in exemptions]

    def withdraw(self, category, at, order):
        live = [r for r in self.rows if r["category"] == category and r["valid_to"] is None]
        if not live:
            raise Rejected("no_live_exemption", category=category)
        for row in live:
            row["valid_to"], row["withdrawn_by"] = at, order
        return category

    def current(self, day):
        exempt = sorted(r["category"] for r in self.rows
                        if r["valid_from"] <= day and (r["valid_to"] is None or day < r["valid_to"]))
        return {"emd": self.amount, "exempt": exempt}

    def history(self):
        return [dict(r) for r in self.rows]


def apply_answer(terms, answer, grants):
    """R37.19 An answer supersedes a term only with a cited, matching grant of amendment authority."""
    out = copy.deepcopy(terms)
    auth = answer.get("authority") or {}
    grant = grants.get(auth.get("grant"))
    binding = bool(grant and grant["issuer"] == answer["issuer"] and auth.get("citation")
                   and answer["term"] in grant["terms"])
    if binding:
        out["terms"][answer["term"]] = {"value": answer["value"], "source": answer["id"], "authority": auth["grant"]}
        return out, "amended"
    note = {"answer": answer["id"], "term": answer["term"], "text": answer["text"], "status": "advisory"}
    if answer.get("claims_binding"):
        note["flag"] = "binding_claim_without_authority"
    out["notes"].append(note)
    return out, "noted"


class RequirementSummary:
    """R37.20 Summary fields depend on clauses; an unreadable replacement suspends every dependent field."""

    def __init__(self, clauses, depends, render):
        self.clauses = {k: {"text": v, "state": "verified"} for k, v in clauses.items()}
        self.depends, self.render = depends, render

    def replace(self, clause, replacement, min_confidence=0.9):
        readable = bool(replacement["text"].strip()) and replacement["confidence"] >= min_confidence
        self.clauses[clause] = ({"text": replacement["text"], "state": "verified"} if readable else
                                {"text": None, "state": "pending_verification", "replaced_by": replacement["id"]})
        return self.clauses[clause]["state"]

    def summary(self):
        out = {}
        for field, clauses in sorted(self.depends.items()):
            held = [c for c in clauses if self.clauses[c]["state"] != "verified"]
            out[field] = ({"state": "suspended", "value": None, "pending": held} if held else
                          {"state": "current", "value": self.render[field](*[self.clauses[c]["text"] for c in clauses])})
        return out
