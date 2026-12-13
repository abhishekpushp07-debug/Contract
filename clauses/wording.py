"""Conservative English wording tags. No currency conversion or eligibility decisions."""
from collections import defaultdict
from decimal import Decimal
import re

from policy.model import require

_QUALIFIER = re.compile(
    r"\b(?:except(?:\s+for)?|unless|excluding|subject\s+to|provided(?:\s+that)?|"
    r"only\s+(?:if|on|with)|conditional\s+on|other\s+than|save\s+for|without|"
    r"if|where|however|but|notwithstanding)\b", re.I)
_MODAL = re.compile(r"\b(shall|must|may|can|should)(\s+not)?\b", re.I)
_NEGATIVE = re.compile(r"\b(?:not|no|never|cannot|neither|ineligible|prohibited|without)\b", re.I)
_LIMITATION = re.compile(
    r"\b(?:except(?:ions?|ed|ing)|exempt(?:s|ed|ions?)?|exclusions?|exclude[ds]?|"
    r"waiv(?:e[ds]?|ing|ers?)|relax(?:ed|ations?)|concessions?|conditional(?:ly)?|"
    r"restricted|limited\s+to|applies\s+to|applicable\s+to|only|otherwise|"
    r"alternatively|in\s+lieu\s+of|instead|or|may|needn't|doesn't|shan't)\b", re.I)


def may_qualify(section):
    """Flag possible limitations for joint review without assigning their legal scope."""
    raw, start = section["raw"], section["body_start"]
    return any(marker.search(raw, start) for marker in (_QUALIFIER, _NEGATIVE, _LIMITATION))


_DEFINITION = re.compile(
    r"""[‘'“"]([^‘’'"“”\n]{1,80})[’'”"]\s+(?:means|refers\s+to|is\s+defined\s+as)\s+(\S.*)""",
    re.I | re.S)
_REFERENCE = re.compile(
    r"\b(schedule|annexure)\s+([a-z0-9]{1,12}(?:[-.][a-z0-9]{1,6})*)"
    r"(?![\w(/-]|\.[a-z0-9])", re.I)
_COUNT = r"(?:[0-9]{1,4}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_INDIAN = r"[1-9][0-9]?(?:,[0-9]{2}){0,5},[0-9]{3}"
_WESTERN = r"[1-9][0-9]{0,2}(?:,[0-9]{3}){1,4}"
_AMOUNT = rf"(?:[0-9]{{1,15}}|{_INDIAN}|{_WESTERN})(?:\.[0-9]{{1,4}})?"
_PERCENT = r"(?:100(?:\.0{1,3})?|[0-9]{1,2}(?:\.[0-9]{1,3})?)\s*%"
_MONEY = rf"(?P<currency>₹|INR|USD)\s*(?P<amount>{_AMOUNT})(?:\s*(?P<unit>cr|crores?|lakh))?"
_PATH = re.compile(rf"({_COUNT})(?: (?:similar )?works?)? (?:at|of) ({_PERCENT})", re.I)

# Match the entire body. A second role, counterexample or extra provision
# must not lend an amount, timeframe or payment method to the first.
_TERMS = {
    "experience": rf"(?:experience[: ]+)?(?:at least )?(?P<count>{_COUNT}) "
                  rf"(?P<work>roads?|bridges?|(?:similar )?works?) in (?:the )?"
                  rf"(?P<window>(?:previous|last) {_COUNT} years?)",
    "turnover": rf"(?:(?P<minimum>minimum) )?(?:(?P<average>average) )?"
                rf"(?:(?P<annual>annual) )?turnover(?: of| shall be| is)?[: ]+{_MONEY}"
                rf"(?: (?:in|over) (?:the )?(?P<window>(?:(?:last|previous) )?{_COUNT} "
                rf"(?:FYs?|financial years?)))?",
    "payment": r"(?P<role>EMD|bid security|document fee|pre-bid deposit) "
               r"(?:payable|shall be paid|must be paid) (?:by|via|through) "
               r"(?P<method>NEFT|RTGS|UPI|demand draft|cash|bank transfer)",
    "exemption": r"(?P<category>MSME|MSE) (?P<role>EMD|bid security) exemption "
                 r"(?P<condition>(?:conditional on|subject to|only (?:on|with)) "
                 r"(?:proof of )?(?:a )?(?:valid )?(?:registration |MSME )?certificate"
                 r"(?: (?:as proof|of registration))?)",
    "joint_venture": rf"(?:the )?(?P<partner>(?:lead |each )?JV partner)"
                     rf"(?: shall hold| must hold)?[: ]+(?P<operator>≥|>=|at least|more than) ?"
                     rf"(?P<share>{_PERCENT})",
    "duration": rf"(?:minimum )?(?P<basis>continuous|aggregate) work for (?:at least )?"
                rf"(?P<duration>{_COUNT} (?:days?|months?|years?))",
    "annual_value": rf"annual value(?: of| is)?[: ]+{_MONEY}",
    "validity": rf"bid validity from (?:the )?(?P<anchor>(?:bid )?opening|issuance|submission)"
                rf"[: ]+(?P<duration>{_COUNT} days?)",
    "performance_guarantee":
        r"(?:(?:the )?successful bidder (?:shall|must) (?:furnish|submit|provide) )?"
        r"(?:a )?performance guarantee"
        r"(?: of| equal to| shall be| is| at| amounting to| shall be equal to"
        r"| shall be (?:submitted|provided|furnished) (?:at|for))?"
        rf"(?:\s*[:@]\s*|\s+[-–—]\s+|\s+)(?P<rate>{_PERCENT})"
        r"(?: (?:of|on) (?:the )?(?P<basis>(?:accepted )?(?:contract|tender|tendered|bid|work order) "
        r"(?:value|price|sum|amount)))?"
        r"(?: (?:is required|shall be (?:provided|submitted|furnished))"
        r"(?: by (?:the )?successful bidder)?)?"
        r"(?: \(?(?P<timing>(?:only )?(?:upon|after) award)\)?)?",
    "pre_bid_deposit": rf"(?P<role>EMD|pre-bid deposit|earnest money deposit)"
                       rf"(?: of| shall be| is)?[: ]+{_MONEY}",
}
_PATTERNS = {name: re.compile(pattern+r"\.?", re.I) for name, pattern in _TERMS.items()}


_LEADING_RATE = re.compile(
    rf"(?:(?:the )?successful bidder (?:shall|must) (?:furnish|submit|provide) )?"
    rf"(?:a )?(?P<rate>{_PERCENT}) performance guarantee(?: is required)?\.?", re.I)


def _modality(match):
    modal, negative = match[1].casefold(), match[2]
    if modal in ("shall", "must"):
        return "prohibition" if negative else "obligation"
    if modal in ("may", "can") and not negative:
        return "permission"
    return "review"


def _markers(pattern, raw, start):
    return [dict(text=m[0], range=list(m.span())) for m in pattern.finditer(raw, start)]


def _routes(body):
    routes = re.split(r"\s+or\s+", body.removesuffix("."), flags=re.I)
    if not 2 <= len(routes) <= 8:
        return None
    parts = [_PATH.fullmatch(route) for route in routes]
    if all(parts) and re.search(r"\bworks?\b", routes[0], re.I):
        return dict(operator="OR", routes=[dict(text=m[0], count=m[1], threshold=m[2]) for m in parts])


def _describe(section):
    raw, start = section["raw"], section["body_start"]
    body = " ".join(raw[start:].split())
    conditions = _markers(_QUALIFIER, raw, start)
    section.update(
        qualifiers=conditions, negations=_markers(_NEGATIVE, raw, start),
        modalities=[dict(text=m[0], range=list(m.span()), meaning=_modality(m))
                    for m in _MODAL.finditer(raw, start)],
        fields=dict(turnover=None, performance_guarantee=None, pre_bid_deposit=None),
        alternatives=None, conflicts=[], references=[], definitions=[])
    if (section["kind"] != "clause" or section["incomplete"] or section["context"]
            or "duplicate_heading" in section["warnings"]):
        return
    section["alternatives"] = _routes(body)
    for name, pattern in _PATTERNS.items():
        match = pattern.fullmatch(body)
        if not match and name == "performance_guarantee":
            match = _LEADING_RATE.fullmatch(body)
        if match:
            value = match.groupdict()
            if "currency" in value:
                whole, _, fractional = value["amount"].partition(".")
                grouping = _WESTERN if value["currency"].upper() == "USD" else _INDIAN
                if ("," in whole and not re.fullmatch(grouping, whole)) or (
                        not value["unit"] and len(fractional) > 2):
                    section["warnings"].append("unrecognized_amount")
                    break
            section["fields"][name] = dict(wording=raw[start:], **value)
            break


def _conflicts(sections):
    # Only compare like-for-like, unconditional minima in the same branch.
    groups = defaultdict(list)
    for section in sections:
        value = section["fields"]["turnover"]
        if not value or not value["minimum"] or "parent_unresolved" in section["warnings"]:
            continue
        currency = value["currency"].upper().replace("₹", "INR")
        unit = (value["unit"] or "").casefold()
        basis = (currency, "cr" if unit in ("crore", "crores") else unit,
                 bool(value["average"]), bool(value["annual"]), (value["window"] or "").casefold())
        groups[section["segment"], section["container_id"], section["parent_id"], basis].append((section, value["amount"]))
    conflicts = []
    for group in groups.values():
        if len({Decimal(amount.replace(",", "")) for _, amount in group}) > 1:
            for section, _ in group:
                section["conflicts"].append("turnover")
                section["warnings"].append("conflicting_minima")
            conflicts.append(dict(field="turnover", value=None,
                                  evidence=[s["id"] for s, _ in group]))
    return conflicts


def _link(section, name, target, rows):
    candidates = target.get((section["segment"], name), [])
    entry = dict(label=name, section_id=None)
    if len(candidates) == 1 and not candidates[0]["incomplete"] and (
            "duplicate_heading" not in candidates[0]["warnings"]):
        entry["section_id"] = candidates[0]["id"]
    else:
        warning = "ambiguous_reference" if len(candidates) > 1 else "unresolved_reference"
        if warning not in section["warnings"]:
            section["warnings"].append(warning)
    rows.append(entry)


def describe(sections):
    attachments = defaultdict(list)
    for section in sections:
        _describe(section)
        if section["kind"] == "attachment":
            attachments[section["segment"], section["number"]].append(section)
    definitions = defaultdict(lambda: defaultdict(list))
    total = 0
    for section in sections:
        if section["kind"] != "clause":
            continue
        body = section["raw"][section["body_start"]:]
        for match in _REFERENCE.finditer(body):
            name = match[1].title()+" "+match[2].upper()
            _link(section, name, attachments, section["references"])
        definition = _DEFINITION.fullmatch(body)
        folded = " ".join(body.casefold().split())
        local = definitions[section["container_id"]]
        for segment, name in local:
            if segment == section["segment"] and re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)", folded):
                _link(section, name, local, section["definitions"])
        if definition:
            term = " ".join(definition[1].casefold().split())
            if term:
                local[section["segment"], term].append(section)
                require(sum(map(len, definitions.values())) <= 128, "Too many defined terms")
        total += len(section["references"]) + len(section["definitions"])
        require(total <= 1024, "Too many references")
    return _conflicts(sections)
