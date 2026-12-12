"""Offline tender adapter API."""
from .contract import manifest, replay
from .html import TableReader
from .model import Cell, Context, Link, Page, Reader, Row, UnexpectedContent, Unreadable
from .records import amendments_for, decode_v1

__all__ = ["Cell", "Context", "Link", "Page", "Reader", "Row", "TableReader", "UnexpectedContent",
           "Unreadable", "amendments_for", "decode_v1", "manifest", "replay"]
