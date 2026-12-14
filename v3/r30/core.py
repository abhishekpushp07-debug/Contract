"""R30 shared helpers: stable rejections, canonical digests and the existing search folding."""
from indexing.model import digest, tokens  # canonical JSON digest and word splitting of the index
from search.rank import _fold as search_fold, _reference as reference_key  # existing query folding

__all__ = ["Rejected", "digest", "words", "reference_key", "search_fold"]


class Rejected(ValueError):
    """R30 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def words(text):
    """R30 Folded search words (NFKC, casefold, Devanagari digits) used for every text comparison."""
    return tokens(search_fold(text or ""))
