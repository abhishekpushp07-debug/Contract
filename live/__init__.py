"""Isolated live retrieval layer. It never chooses a URL or starts a collector."""

from .gate import decide, hold, process

__all__ = ["decide", "hold", "process"]
