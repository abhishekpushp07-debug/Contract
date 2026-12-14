"""R05 shared helpers: canonical digests and a typed rejection."""
import hashlib
import json

SYNTHETIC = True


class Rejected(Exception):
    """R05 A control refused its input; `reason` is a stable code."""

    def __init__(self, reason, detail=None):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()
