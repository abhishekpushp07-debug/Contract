"""Offline field provenance for caller-supplied responses and assertions."""
from .clocks import parse_time
from .history import explain

__all__ = ["explain", "parse_time"]
