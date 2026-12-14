"""Isolated live retrieval layer. It never chooses a URL or starts a collector."""

from .gate import decide, hold, process
from .worker import Worker

__all__ = ["Worker", "decide", "hold", "process"]
