"""R29 shared helpers: digests, stable rejections, rupee text and comparison folding."""
import unicodedata

from cards.model import _money as rupee_text  # reuse the card renderer's Indian grouping for known amounts
from indexing.model import digest  # reuse the index's canonical JSON digest

__all__ = ["Rejected", "digest", "fold", "rupees"]


class Rejected(ValueError):
    """R29 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def fold(text):
    """R29 Comparison form only: NFKC, casefold, punctuation to spaces, single spaces."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in folded).split())


def rupees(value):
    """R29 Whole rupees as Indian-grouped text; callers must never pass an unknown amount here."""
    if type(value) is not int or value < 0:
        raise Rejected("amount_not_known_integer", value=repr(value))
    return rupee_text(value)
