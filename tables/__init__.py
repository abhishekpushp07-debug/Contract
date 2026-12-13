"""Read private table evidence from a caller-provided PDF."""
from .decoder import build_table, reopen, validate

__all__ = ["build_table", "reopen", "validate"]
