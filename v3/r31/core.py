"""R31 shared helpers: canonical digests and stable rejection reasons."""
from hashlib import sha256

from identity.model import encode  # reuse the canonical sorted-key JSON encoder

SYNTHETIC = True


class Rejected(ValueError):
    """R31 A control refused its input; `reason` is a stable machine-readable code."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def sha(data):
    return sha256(data).hexdigest()


def fold(text):
    """R31 Comparison form for headings and labels only."""
    return " ".join(str(text).casefold().split())
