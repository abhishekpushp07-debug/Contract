"""Route verified local files without running their readers."""
from .routing import classify, replay, validate

__all__ = ["classify", "replay", "validate"]
