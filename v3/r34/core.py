"""R34 Shared helpers: digests, stable rejection reasons, amounts, numerals and a private review ledger."""
from hashlib import sha256
import json
from pathlib import Path
import re

from identity.model import encode  # reuse the canonical sorted-key JSON encoder
from values import normalize  # reuse the existing amount grammar (lakh and crore included)

SYNTHETIC = True
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10}
COUNT = r"(?:[0-9]{1,2}|one|two|three|four|five|six|seven|eight|nine|ten)"
MONEY = r"(?:₹|Rs\.?|INR)\s?[0-9][0-9,]*(?:\.[0-9]+)?(?:\s+(?:crores?|lakhs?))?"


class Rejected(ValueError):
    """R34 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def fold(text):
    return " ".join(str(text).casefold().split())


def number(word):
    """R34 Count numeral as an integer ('two' and '2' alike)."""
    word = word.casefold()
    return WORDS[word] if word in WORDS else int(word)


def amount(token):
    """R34 Keep the printed token and a separate scaled decimal; refuse anything the grammar cannot read."""
    read = normalize(token, "amount", "en-IN")
    if read["state"] != "number" or read["currency_origin"] != "stated":
        raise Rejected("unreadable_amount", token=token)
    return {"token": token, "currency": read["currency"], "scale": read.get("unit") or "units",
            "decimal": read["amount"]}


def stem(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def terms(text, stop=frozenset({"of", "the", "and", "a", "an", "for", "work", "works", "contracts", "contract",
                                 "construction", "synthetic"})):
    return {stem(w) for w in re.findall(r"[a-z0-9]+", fold(text))} - {stem(s) for s in stop}


def without(value, keys=("file", "section", "locators")):
    """R34 Copy without per-file identity, to compare rules across two document versions."""
    if isinstance(value, dict):
        return {k: without(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [without(v, keys) for v in value]
    return value


class Ledger:
    """R34 Private append-only JSON-lines diff and review record; an identical record is never written twice."""

    def __init__(self, path):
        self.path = Path(path)

    def rows(self):
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def record(self, kind, key, payload):
        entry = {"kind": kind, "key": key, "digest": digest(payload)}
        for row in self.rows():
            if (row["kind"], row["key"]) == (kind, key):
                if row["digest"] != entry["digest"]:
                    raise Rejected("conflicting_record", key=key)
                return False
        with self.path.open("a", encoding="utf-8") as out:
            out.write(encode(dict(entry, payload=payload)) + "\n")
        return True


def diff(before, after):
    """R34 Keys whose values differ between two flat mappings (the private diff kept by group checks)."""
    keys = sorted(set(before) | set(after))
    return {k: {"before": before.get(k), "after": after.get(k)} for k in keys if before.get(k) != after.get(k)}
