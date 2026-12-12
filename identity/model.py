"""Validate a private, offline source delivery and derive its candidate aliases."""
from base64 import b64decode
from hashlib import sha256
from itertools import accumulate
import json
import re
from unicodedata import normalize

from network.rules import identifier
from policy.model import fields, require, rows
from provenance import explain
from sources.onboarding import evaluate
from validators.metadata import utc


MAX_INPUT = 4 * 1024 * 1024
_UNKNOWN = {"na", "n/a", "nil", "null", "none", "tbd", "unknown", "pending", "not available"}
ALIAS_FIELDS = {"buyer": "reference", "portal": "portal_id", "publication": "publication_id"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def key(prefix, *parts):
    """Encode tuple boundaries, including missing qualifiers, before hashing."""
    return prefix + "-" + sha256(encode(parts).encode()).hexdigest()


def comparison(value):
    # Keep case, word boundaries, leading zeros, years, suffixes and call markers.
    return re.sub(r" ?/ ?", "/", " ".join(value.split()))


def _profile(link):
    fields(link, "buyer source_id tenant selector url evidence")
    for name in ("buyer", "source_id", "tenant", "selector"):
        identifier(link[name])
    require(isinstance(link["url"], str) and len(link["url"]) <= 2048,
            "Invalid capture URL")
    candidate = dict(link, display_name=link["buyer"])
    del candidate["evidence"]
    result = evaluate(dict(candidates=[candidate], links=[link]))
    require(result["profiles"], "An exact official profile citation is required")
    require(len(link["evidence"]["source"]) <= 1024, "Citation too long")
    return result["profiles"][0]


def _extract(record, observation, profile):
    fields(observation, "sequence source_key url observed_at fetched_at processed_at "
           "parser_version normalization_version body_b64 fields", "server_at sha256")
    require(observation["source_key"] == profile["source_key"]
            and observation["url"] == profile["url"], "Capture does not match profile")
    require(1 <= len(rows(observation["fields"], "fields")) <= 24, "Invalid field count")
    # C019 verifies the clocks, static URL, field locations and response digest.
    history = explain(dict(record_id=record, observations=[observation]))
    if observation["url"].lower().endswith(".pdf"):
        body = b64decode(observation["body_b64"], validate=True)
        require(body.startswith(b"%PDF-") and body.rstrip().endswith(b"%%EOF"),
                "Missing PDF envelope")
    facts = {}
    for name, item in history["fields"].items():
        require(name in {"title", "reference", "portal_id", "publication_id", "bulletin",
                         "round", "financial_year", "deadline", "clause", "removed"}
                or name.startswith("extra_"), "Unexpected field")
        require(item["kind"] == ("time" if name == "deadline" else "text"), "Wrong field kind")
        fact = item["observations"][0]
        raw = fact["raw"]
        require(len(raw) <= 2048 and all(c.isprintable() or c in "\t\r\n" for c in raw),
                "Invalid source text")
        if not name.startswith("extra_") and name != "deadline":
            require(raw.strip(), "Empty identity fact")
        if name in (*ALIAS_FIELDS.values(), "bulletin", "round"):
            require(len(raw) <= 256 and any(c.isalnum() for c in raw)
                    and comparison(raw).casefold() not in _UNKNOWN, "Invalid alias")
        facts[name] = {k: fact[k] for k in ("raw", "evidence", "source_time") if k in fact}
    metadata = {k: v for k, v in observation.items() if k not in ("fields", "body_b64")}
    metadata["sha256"] = next(iter(facts.values()))["evidence"]["sha256"]
    return metadata, facts


def _aliases(profile, facts, qualifiers):
    require(("publication_id" in facts) == ("bulletin" in facts), "Incomplete bulletin alias")
    source = dict(source_id=profile["source_id"], tenant=profile["tenant"])
    aliases = []
    for kind, name in ALIAS_FIELDS.items():
        if name not in facts:
            continue
        fact = facts[name]
        namespace = dict(authority=profile["buyer"]) if kind == "buyer" else source.copy()
        if kind == "publication":
            namespace["bulletin"] = facts["bulletin"]["raw"]
        aliases.append(dict(kind=kind, namespace=namespace, **qualifiers, field=name,
                            raw=fact["raw"],
                            comparison=comparison(fact["raw"]) if kind == "buyer" else fact["raw"],
                            evidence=fact["evidence"]))
    return aliases


def _citation_spans(clause, cited):
    """Match a complete literal, optionally enclosed as a quotation or parenthesis."""
    forms = [cited]
    for left, right in ("()", "[]", '""', "''", "“”", "‘’"):
        forms.append(left + cited + right)
    # A full stop only terminates a sentence before whitespace or the end.
    # In particular neither side of the dot in R-22.7 is a token boundary.
    token = r"(?<!\S)(?:" + "|".join(map(re.escape, forms)) + r")[.,;:!?।]?(?!\S)"
    for match in re.finditer(token, clause):
        # Spacing around a slash does not divide a buyer reference.
        if (not clause[:match.start()].rstrip().endswith("/")
                and not clause[match.end():].lstrip().startswith("/")):
            yield match.span()


_NUMBER = r"(?:[0-9]+(?:st|nd|rd|th)?|[ivxlcdm]+|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)"
_ROUND = re.compile(rf"(?:{_NUMBER}(?:call|round)|(?:call|round)(?:no)?{_NUMBER}|retender|recall)")


def _words(text):
    # Conservative veto only. A folded spelling can never authorize a merge.
    return re.findall(r"[^\W_]+", normalize("NFKC", text).casefold())


def _compact(text):
    return "".join(_words(text))


def _check_round(before, after, declared):
    # A round may appear on either side of an otherwise exact identifier, even
    # when that round has no entry in the current register.
    for size in range(1, 4):
        for marker in ("".join(before[-size:]), "".join(after[:size])):
            require(not _ROUND.fullmatch(marker) or marker == declared,
                    "Ambiguous review round")


def check_review_scope(event, alternatives):
    """Veto a short reference contained in another tender's longer identifier."""
    approval = event["approval"]
    clause, cited = approval["clause"], approval["cited_alias"]
    short = _compact(cited)
    words = _words(clause)
    text = "".join(words)
    boundaries = set(accumulate(map(len, words), initial=0))
    spans = []
    for start, end in _citation_spans(clause, cited):
        before, after = _words(clause[:start]), _words(clause[end:])
        _check_round(before, after, _compact(event["round"] or ""))
        left = sum(map(len, before))
        spans.append((left, left + len(short)))

    for code, year, call, namespace in alternatives:
        base = _compact(code)
        # Even punctuation alone may be part of a registered code.
        if base == short:
            exact, other = comparison(cited).casefold(), comparison(code).casefold()
            if len(other) > len(exact) and exact in other:
                require(not any(_citation_spans(comparison(clause).casefold(), other)),
                        "Ambiguous review punctuation")
        candidates = {base}
        for qualifier in (year, call, json.loads(namespace).get("bulletin")):
            if qualifier:
                label = _compact(qualifier)
                candidates.update((label + base, base + label))
        for longer in candidates:
            if len(longer) <= len(short) or short not in longer:
                continue
            # Both outer word boundaries matter. R-22A must not collide with
            # "R-22 as issued". Only the actual citation span is relevant.
            start = text.find(longer)
            while start >= 0:
                end = start + len(longer)
                if (start in boundaries and end in boundaries
                        and any(start <= left and right <= end for left, right in spans)):
                    raise ValueError("Ambiguous review alias")
                start = text.find(longer, start + 1)


def _approval(item, facts, metadata):
    require(("approval" in item) == ("clause" in facts), "Approval needs its clause")
    if "approval" not in item:
        return None
    approval = item["approval"]
    fields(approval, "target_observation operator approved_at cited_alias")
    identifier(approval["operator"])
    target = approval["target_observation"]
    require(isinstance(target, str) and re.fullmatch("obs-[0-9a-f]{64}", target),
            "Expected an existing observation ID")
    require(utc(approval["approved_at"]) >= utc(metadata["processed_at"]), "Premature review")
    clause = facts["clause"]
    require("page" in clause["evidence"] and metadata["url"].lower().endswith(".pdf"),
            "Review requires a PDF page")
    cited = approval["cited_alias"]
    require(isinstance(cited, str) and 0 < len(cited) <= 256 and cited.strip()
            and any(_citation_spans(clause["raw"], cited)),
            "Clause does not cite this alias")
    return dict(approval, clause=clause["raw"], evidence=clause["evidence"])


def _prepare(item):
    fields(item, "profile record envelope kind observation", "approval")
    require(item["kind"] in ("listing", "detail", "removed"), "Unknown delivery kind")
    record, envelope = item["record"], item["envelope"]
    identifier(record)
    identifier(envelope)
    profile = _profile(item["profile"])
    metadata, facts = _extract(record, item["observation"], profile)
    if item["kind"] == "removed":
        require(facts.get("removed", {}).get("raw") == "removed"
                and facts.keys() <= {"removed", "financial_year", "round"},
                "Expected explicit row removal evidence")
    else:
        require("title" in facts and "removed" not in facts, "Missing title or ambiguous removal")
    year = facts.get("financial_year", {}).get("raw")
    if year is not None:
        require(re.fullmatch(r"[1-9][0-9]{3}-[0-9]{2}", year)
                and (int(year[:4]) + 1) % 100 == int(year[-2:]), "Invalid financial year")
    qualifiers = dict(financial_year=year, round=facts.get("round", {}).get("raw"))
    scope = profile["source_key"]
    event = dict(kind=item["kind"], profile=profile, record=record, envelope=envelope,
                 observation_id=key("obs", scope, record, envelope),
                 record_id=key("rec", scope, record, qualifiers), **qualifiers,
                 metadata=metadata, fields=facts, aliases=_aliases(profile, facts, qualifiers),
                 approval=_approval(item, facts, metadata))
    return event


def prepare(panel):
    """Freeze the caller's data so no raw response is ever stored in the ledger."""
    fields(panel, "deliveries")
    deliveries = rows(panel["deliveries"], "deliveries")
    require(1 <= len(deliveries) <= 256, "Expected 1 through 256 deliveries")
    serialized = encode(deliveries)
    require(len(serialized.encode()) <= MAX_INPUT, "Input too large")
    return [_prepare(item) for item in json.loads(serialized)]
