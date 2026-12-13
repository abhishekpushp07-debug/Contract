"""Offline, evidence-only retrieval of clauses in one approved PDF."""
from .index import extract_sections, open_section, validate

__all__ = ["extract_sections", "open_section", "validate"]
