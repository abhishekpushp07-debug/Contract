"""Static notice and attachment tables, projected through adapter.replay."""
import re

from adapter import Cell, Link
from .reader import DistrictReader, _Board, _check, _destination, _SECRET, column, normalize


_HEADERS = {
    "hi": {"hindi title", "title (hindi)", "हिन्दी शीर्षक", "हिंदी शीर्षक"},
    "en": {"english title", "title (english)", "अंग्रेजी शीर्षक"},
    "start": {"from", "से", "display start"},
    "end": {"to", "तक", "display end"},
    "detail": {"detail", "details", "विस्तृत विवरण"},
    "file": {"attachment", "attachments", "documents", "download", "दस्तावेज़", "दस्तावेज"},
    "annexure": {"annexure", "annexures", "अनुलग्नक"},
}
TITLES = {"title", "hi", "en"}
ATTACHMENTS = {"file", "annexure"}
_LINKS = object()
CDN = re.compile(r"https://cdn\.s3waas\.gov\.in/s3[0-9a-f]{32}/uploads/[A-Za-z0-9./_~-]{1,1900}")


def header(value):
    return column(value) or next((k for k, v in _HEADERS.items() if normalize(value) in v), None)


class _Listing(_Board):
    capture_cells = True
    detail = False

    def _anchor(self, frame):
        attrs, parts = self.link
        self.link = None
        if self.cell is None:
            return
        label = "".join(parts)
        _check(len(label) <= 1024 and not _SECRET.search(label))
        href = attrs.get("href", "")
        problem = _destination(self.source, href)
        # Preserve a safe external anchor only as the adapter's href hash.
        # Reconstitution requires a matching, independently cited CDN URL.
        if ((problem and not (problem == "outside_origin" and CDN.fullmatch(href)))
                or "onclick" in attrs or normalize(attrs.get("aria-disabled", "")) == "true"
                or self._outside(frame)):
            href = "#"
        self.cell[1].setdefault(_LINKS, []).append(Link(label, href, self.ordinal))

    def _listing(self):
        if len(self.table) < 2:
            return
        headers = [raw for _, _, raw in self.table[0]]
        names = [header(value) for value in headers]
        if not set(names).intersection(ATTACHMENTS if self.detail else TITLES):
            return
        seen = [name for name in names if name and name not in ATTACHMENTS]
        _check(len(seen) == len(set(seen)) and len(self.table) <= 257)
        for i, row in enumerate(self.table, 1):
            self.checkpoint()
            _check(len(row) == len(headers))
            cells = [Cell("Position", f"{self.tables}:{i}", "raw_id")]
            selected = next((j for j, (_, _, value) in enumerate(row)
                             if names[j] in TITLES and value.strip()), None)
            if self.detail:
                # A detail table may have only a file column. Use a private
                # row coordinate for the adapter, never as a printed title.
                cells.append(Cell("Position", f"{self.tables}:{i}", "title"))
            for j, (kind, attrs, value) in enumerate(row):
                _check(kind == ("th" if i == 1 else "td")
                       and all(attrs.get(k, "1") == "1" for k in ("colspan", "rowspan"))
                       and len(value) <= (128 if i == 1 else 8192) and not _SECRET.search(value))
                name = "title" if not self.detail and j == selected else None
                cells.append(Cell(headers[j], value, name, tuple(attrs.get(_LINKS, ()))))
            if i > 1:
                self._append(cells)


class _Detail(_Listing):
    detail = True


class ListingReader(DistrictReader):
    name = "district-listing"
    parser = _Listing


class DetailTableReader(DistrictReader):
    # A listing of attached files, not an official-ID lookup.
    name = "district-detail-table"
    parser = _Detail
