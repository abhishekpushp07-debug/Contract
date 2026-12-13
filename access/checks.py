"""Common limits and identifiers for offline policy inputs."""

from datetime import datetime
import re

from identity.model import encode
from policy.model import require


def bounded(data):
    """Bound work even for Python callers passing nested or shared containers."""
    left = 1_048_576

    def visit(obj, depth):
        nonlocal left
        left -= 1
        require(depth <= 20 and left >= 0, "Oversized input")
        if type(obj) is dict:
            require(len(obj) <= 128, "Too many keys")
            for name, value in obj.items():
                require(type(name) is str and len(name) <= 64, "Invalid key")
                visit(name, depth + 1)
                visit(value, depth + 1)
        elif type(obj) is list:
            require(len(obj) <= 1024, "Too many rows")
            for item in obj:
                visit(item, depth + 1)
        elif type(obj) is str:
            left -= len(obj)
            require(left >= 0 and len(obj) <= 262144, "Long string")
        elif type(obj) is int:
            require(abs(obj) < 2**63, "Oversized integer")
        else:
            require(obj is None or type(obj) is bool, "Non-JSON or unsupported number")

    visit(data, 0)
    require(len(encode(data).encode()) <= 1_048_576, "Panel exceeds 1 MiB")


def keys(obj, required, optional=""):
    expected = set(required.split())
    require(type(obj) is dict and expected <= obj.keys() <= expected.union(optional.split()),
            "Unexpected record shape")


def code(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", value)
            and not re.search(r"[0-9]{7}", value), "Expected a short opaque code")
    return value


def time(value):
    require(type(value) is str and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value),
            "UTC with seconds required")
    return datetime.fromisoformat(value)


def integer(value, low, high):
    require(type(value) is int and low <= value <= high, "Integer out of range")
    return value


def array(value, size=256):
    require(type(value) is list and len(value) <= size, "Expected bounded list")
    return value
