"""Read a bounded set of original observations for one issuer, tender and lot."""
from decimal import Decimal
import json

from budget.model import fields
from detail.readers import key
from identity.model import MAX_INPUT, encode
from policy.model import require
from .fields import FINANCE, EVENTS, normalize, defaults
from .sources import read


_LABELS = {role.replace("_", " "): role for role in FINANCE | EVENTS}
_LABELS.update({
    "tender fee": "fee", "portal processing fee": "processing_fee",
    "bid security": "security", "bid security exemption": "security_exemption",
    "estimated value": "estimate", "estimated cost": "estimate", "estimated": "estimate",
    "award value": "award", "awarded value": "award", "accepted price": "award",
    "awarded": "award", "emd amount": "emd", "earnest money": "emd",
    "deposit amount": "deposit", "bid opening": "opening", "open": "opening",
    "bid receipt": "receipt", "submit": "submission_end", "closing": "submission_end",
    "pre-bid meeting": "pre_bid", "delivery period": "delivery",
})


def _options(provenance):
    options = defaults(provenance["locale"])
    context = provenance["context"]
    for label, option, choices in (
        ("date format", "date_order", {"DD/MM/YYYY": "DMY", "MM/DD/YYYY": "MDY"}),
        ("portal time zone", "portal_zone", {"IST": "IST", "UTC": "UTC"}),
    ):
        if label in context:
            text = context[label]["raw"].strip().upper()
            require(text in choices and options.setdefault(option, choices[text]) == choices[text],
                    "Unrecognized or conflicting declaration")
    return options


def _reading(record, options):
    name = key(record["label"])
    tentative = name.startswith("tentative ") or name.endswith(" (tentative)")
    role = _LABELS.get(name.removeprefix("tentative ").removesuffix(" (tentative)"))
    require(role and (not tentative or role in EVENTS), "Unsupported field label")
    raw = record["raw"]
    notes = record.get("qualifiers", [])
    if notes:
        require(len(notes) == 1 and role in FINANCE and raw.endswith(notes[0]["marker"]),
                "Unresolved qualification")
        raw = raw.removesuffix(notes[0]["marker"])
    value = normalize(raw, role, options)
    if tentative and not value["tentative"]:
        value["tentative"] = True
        value["warnings"].append("tentative")
    if notes:
        value["warnings"].append("qualified_by_note")
    return dict(value, **record)


def _comparable(item):
    """Compare the meaning of the field, keeping source wording in the observations."""
    facts = dict(role=item["role"], state=item["state"])
    if item["role"] in EVENTS:
        facts.update(tentative=item["tentative"], precision=item.get("precision"))
        if item["state"] == "relative":
            names = ("quantity", "unit", "anchor", "deadline")
        elif item["state"] == "window":
            names = ("start", "end", "inclusive")
        elif item["utc"] is not None:
            # A complete instant already accounts for crossing a local date boundary.
            names = ("utc",)
        elif item["utc_time"] is not None:
            # With no complete date, keep any day shift relative to the printed day.
            names = ("date", "utc_time", "utc_day_shift")
        else:
            names = ("date", "time")
        facts.update((name, item[name]) for name in names)
        return facts

    # Figures are already in base units. Keep the direction and inclusivity of
    # each bound, independently of its wording and the number of decimal places.
    for name in ("currency", "tax_basis", "comparison", "approximate", "base", "eligibility"):
        facts[name] = item.get(name)
    for name in ("amount", "minimum", "maximum", "percent"):
        if item.get(name) is not None:
            facts[name] = Decimal(item[name])
    if item.get("tax_wording"):
        facts["tax_scope"] = "gst" if "gst" in key(item["tax_wording"]) else "taxes"
    if item["state"] == "conditional":
        facts["exclusive"] = "only" in key(item["condition"]).split()
    facts["notes"] = [x["text"].removeprefix(x["marker"]).strip() for x in item.get("qualifiers", [])]
    return facts


def _status(observations, sources):
    uncertain = {"ambiguous", "unknown", "conflict", "reference", "unavailable", "blank"}
    known = [x for x in observations if x["state"] not in uncertain and "zone_conflict" not in x["warnings"]]
    # An extra unreadable field must not hide disagreement between two readable ones.
    if len(known) > 1:
        first = _comparable(known[0])
        if any(_comparable(x) != first for x in known[1:]):
            kinds = {sources[x["source"]-1]["kind"] for x in known}
            return "changed" if len(kinds) == 1 else "conflict"
    if len(known) != len(observations):
        return "unresolved"
    return "single" if len(known) == 1 else "consistent"


def _report(data):
    fields(data, "sources")
    sources = data["sources"]
    require(type(sources) is list and 1 <= len(sources) <= 8, "Use one to eight sources")
    report = dict(scope=None, fields={}, sources=[], warnings=[], access="private",
                  publication_allowed=False, network_started=False, download_allowed=False,
                  alert_allowed=False)
    seen = set()
    for index, source in enumerate(sources, 1):
        scope, provenance, records = read(source)
        require(report["scope"] in (None, scope), "Different source, tenant, tender or lot")
        report["scope"] = scope
        ident = (provenance["kind"], provenance["version"])
        require(ident not in seen, "Repeated source version")
        seen.add(ident)
        options = _options(provenance)
        require(1 <= len(records) <= 32, "No terms or too many terms")
        report["sources"].append(provenance)
        roles = set()
        for record in records:
            item = _reading(record, options)
            role = item["role"]
            require(role not in roles, "Duplicate field role")
            roles.add(role)
            item.update(source=index, version=source["version"])
            group = report["fields"].setdefault(role, dict(observations=[]))
            group["observations"].append(item)
            for warning in item["warnings"]:
                report["warnings"].append(dict(role=role, source=index, code=warning))
    for role, group in report["fields"].items():
        group["status"] = status = _status(group["observations"], report["sources"])
        if status in ("conflict", "changed", "unresolved"):
            report["warnings"].append(dict(role=role, code=status))
    return report


def replay(data):
    """Rebuild a private report from saved JSON without relying on dictionary order."""
    try:
        encoded = encode(data).encode()
        require(len(encoded) <= MAX_INPUT, "Request too large")
        return _report(json.loads(encoded))
    except (TypeError, AttributeError, KeyError, OverflowError, RecursionError, IndexError, UnicodeError):
        raise ValueError("Invalid source evidence") from None


def validate(data, report):
    """Reconstruct all typed fields and provenance and identify the first differing path."""
    def check(left, right, path):
        msg = "Value mismatch at " + path
        require(type(left) is type(right), msg)
        if isinstance(left, list):
            require(len(left) == len(right), msg)
            for i, item in enumerate(left):
                check(item, right[i], f"{path}.{i}")
        elif isinstance(left, dict):
            for k, item in left.items():
                require(k in right, msg+"."+k)
                check(item, right[k], path+"."+k)
            require(left.keys() == right.keys(), msg)
        else:
            require(left == right, msg)

    check(replay(data), report, "report")
    return True
