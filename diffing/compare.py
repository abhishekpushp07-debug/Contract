"""Private revisions over two explicitly ordered, independently reviewed packets."""
from collections import Counter
from decimal import Context, localcontext
import json

from budget.model import fields
from identity.model import MAX_INPUT, encode
from policy.model import require

from .evidence import align, order_evidence, read
from .semantics import evaluate


def _pair(left, right, reason, packets, version):
    old, new = (f[0] if f else None for f in (left, right))
    pair = dict(version=version, before=old, after=new, role=(old or new)["role"], pairing=reason,
                recomputed=False, material=None, changes=[], events=[], warnings=[])
    if not (old and new):
        known = packets[0 if not old else 1]["complete"]
        pair["status"] = ("added" if new else "removed") if known else "absence_unconfirmed"
        pair["warnings"].append("unpaired_file")
        return pair
    require(old["role"] == new["role"], "Different document roles")
    if old["filename"] != new["filename"]:
        pair["events"].append("rename")
    if old["url_sha256"] != new["url_sha256"]:
        pair["events"].append("url_changed")
    if old["sha256"] == new["sha256"]:
        pair.update(status="identical_content", material=False)
        return pair
    pair["events"].append("file_changed")
    held = [m["blocked"] for m in (old, new) if m["blocked"]]
    if held:
        pair.update(status="unreadable", warnings=held)
        return pair
    comparison = evaluate(left[1], right[1], old["role"], packets, version)
    pair.update(comparison, status="compared", recomputed=True)
    if not pair.get("fully_indexed", True):
        pair["warnings"].append("unindexed_content")
    if not pair["changes"]:
        pair["warnings"].append("no_change_in_compared_fields")
    if any(c["severity"] == "critical" for c in pair["changes"]):
        pair["material"] = True
    return pair


def _excerpt(entry):
    if not isinstance(entry, dict):
        return None
    value = entry["excerpt"]
    # Never split or round a number to fit a preview.
    return value if len(value) <= 256 else None


def _summary(pairs):
    counts = Counter()
    review, highlights = [], []
    for index, pair in enumerate(pairs):
        if pair["status"] not in ("identical_content", "compared") or pair["warnings"]:
            reason = pair["warnings"][0] if pair["status"] == "compared" else pair["status"]
            review.append(dict(pair=index, change=None, reason=reason))
        for i, change in enumerate(pair["changes"]):
            severity = change["severity"]
            counts[severity] += 1
            if severity not in ("critical", "review"):
                continue
            entry = dict(pair=index, change=i, reason=change["kind"])
            review.append(entry)
            evidence = pair["before"] if change["after"] is None else pair["after"]
            highlights.append(dict(entry, severity=severity, before=_excerpt(change["before"]),
                                   after=_excerpt(change["after"]), source=evidence["publication"]["url"]))
    highlights.sort(key=lambda entry: entry["severity"] != "critical")
    return dict(review=review, counts=dict(counts), digest=highlights[:5],
                more_highlights=max(0, len(highlights)-5))


def _compare(old_hash, new_hash, old, new, version="v2", order=None, previous=None):
    require(version in ("v1", "v2"), "Unsupported comparator")
    scope, before = read(old, old_hash)
    other, after = read(new, new_hash)
    require(scope == other, "Unsupported cross-scope comparison")
    instruction = order_evidence(order, scope, old_hash, new_hash)
    matches = list(align(before, after, instruction))
    packets = [dict(complete=p["complete"], citation=p["citation"]) for p in (old, new)]

    def run(release):
        pairs = []
        remaining = 4*MAX_INPUT
        for a, b, basis in matches:
            pair = _pair(a, b, basis, packets, release)
            remaining -= len(encode(pair).encode())
            require(remaining >= 0, "Expanded comparison too large")
            pairs.append(pair)
        return dict(version=release, scope=scope, old_hash=old_hash, new_hash=new_hash,
                    reviews=packets,
                    order=instruction, pairs=pairs,
                    recomputed=[i for i, pair in enumerate(pairs) if pair["recomputed"]],
                    warnings=[] if all(p["complete"] for p in packets) else ["partial_packet"],
                    access="private", publisher_authenticated=False, network_started=False,
                    publication_allowed=False, download_allowed=False, **_summary(pairs))

    if previous is not None:
        require(version == "v2" and encode(previous) == encode(run("v1")), "Changed comparison history")
    report = run(version)
    if previous is not None:
        report["previous"] = previous
    return report


class Differ:
    """Bind an immutable JSON snapshot of reviewed local evidence before selecting hashes."""

    def __init__(self, old, new, order=None, previous=None, version="v2"):
        try:
            self._snapshot = encode(dict(old=old, new=new, order=order, previous=previous,
                                         version=version)).encode()
            require(len(self._snapshot) <= MAX_INPUT, "Oversized evidence")
        except (TypeError, RecursionError, OverflowError, UnicodeError):
            raise ValueError("Invalid evidence") from None

    def compare(self, old_hash, new_hash):
        try:
            data = json.loads(self._snapshot)
            with localcontext(Context(prec=64)):
                return _compare(old_hash, new_hash, **data)
        except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError, RecursionError,
                UnicodeError, StopIteration, OSError, AssertionError):
            raise ValueError("Invalid comparison evidence") from None


def compare(old_hash, new_hash, *, old, new, order=None, previous=None, version="v2"):
    return Differ(old, new, order=order, previous=previous, version=version).compare(old_hash, new_hash)


def replay(panel):
    fields(panel, "old_hash new_hash old new", "order previous version")
    try:
        require(len(encode(panel).encode()) <= MAX_INPUT, "Oversized comparison")
        return compare(**panel)
    except (TypeError, RecursionError, OverflowError, UnicodeError):
        raise ValueError("Invalid comparison") from None


def _check(expected, actual, path="decision"):
    message = "Mismatch at "+path
    require(type(expected) is type(actual), message)
    if isinstance(expected, dict):
        require(actual.keys() == expected.keys(), message)
        for k, v in expected.items():
            _check(v, actual[k], path+"."+k)
    elif isinstance(expected, list):
        require(len(expected) == len(actual), message)
        for i, v in enumerate(expected):
            _check(v, actual[i], path+"."+str(i))
    else:
        require(expected == actual, message)


def validate(panel, report):
    """Reopen the originals and check each decision value and its JSON type."""
    _check(replay(panel), report)
    return True
