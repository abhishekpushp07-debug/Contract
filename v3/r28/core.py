"""R28 shared helpers: digests, stable rejections and comparison folding."""
import unicodedata

from indexing.model import digest  # reuse the index's canonical JSON digest

__all__ = ["Rejected", "digest", "fold"]


class Rejected(ValueError):
    """R28 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def fold(text):
    """R28 Comparison form only: NFKC, casefold, punctuation to spaces, single spaces."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in folded).split())
