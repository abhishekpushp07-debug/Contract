"""R26 shared helpers: canonical digests, comparison keys and decision errors."""
from hashlib import sha256
import unicodedata

from identity.model import encode


class Rejected(ValueError):
    """R26 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def fold(text):
    """R26 Comparison form only (NFC, casefold, single spaces); never shown to readers."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def words(text):
    """R26 Split NFC-folded text into letter, mark and number runs (keeps Devanagari signs)."""
    folded = unicodedata.normalize("NFC", text).casefold()
    return "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in folded).split()
