"""The reader supplies source cells. The common adapter layer owns the output schema."""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


class Unreadable(ValueError):
    """There is no reliable observation in this layout."""


class UnexpectedContent(ValueError):
    """The page belongs to another content class."""


@dataclass(frozen=True)
class Context:
    operation: str
    official_id: str | None
    source_key: str
    tenant: str
    selector: str
    url: str


@dataclass(frozen=True)
class Link:
    label: str
    href: str
    ordinal: int  # one-based anchor number in the source
    page: int | None = None


@dataclass(frozen=True)
class Cell:
    label: str
    raw: str
    name: str | None = None
    files: tuple[Link, ...] = ()


@dataclass(frozen=True)
class Row:
    index: int
    cells: tuple[Cell, ...]


@dataclass(frozen=True)
class Page:
    rows: tuple[Row, ...]
    table: str
    empty: bool = False
    base: str | None = None
    next_page: Link | None = None


class Reader(Protocol):
    """Implement this in trusted code. Never load a reader named by a capture."""

    name: str
    release: int
    operations: tuple[str, ...]
    mime: str
    pagination: bool

    def parse(self, body: bytes, *, context: Context, checkpoint: Callable[[], None]) -> Page:
        """Read only the supplied bytes. Check time during work and raise on ambiguity."""
        ...
