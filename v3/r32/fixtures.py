"""R32 synthetic fixtures: small PDF, XLSX, ZIP and inert signature files built in memory."""
from io import BytesIO
import stat
import struct
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from inspection.fixtures import PROTECTED, archive, pdf as plain_pdf
from pdftext.fixtures import pdf as text_pdf
from workbook.fixtures import num, package, row, sheet

SYNTHETIC = True
BASE = "https://portal.invalid/synthetic/"
TENDER = "2026_NHAI_295749_1"  # synthetic replica of a public reference format, not an observation
GEM = "GEM/2026/B/7987573"  # synthetic replica, not an observation

__all__ = ["SYNTHETIC", "BASE", "TENDER", "GEM", "PROTECTED", "archive", "plain_pdf", "text_pdf",
           "encrypted_pdf", "rates_xlsx", "macro_xlsx", "drawing", "inert_executable", "seven_zip",
           "zip_with", "bad_offset", "nested", "bomb", "broken_tree_pdf", "truncated_pdf",
           "two_column_pages", "plain_text_pages", "footer_pages", "numbered_pages", "AbortingStream"]


def encrypted_pdf():
    """R32 One blank page behind a standard security dictionary (no password ever tried)."""
    return plain_pdf(encrypted=True)


def rates_xlsx(value="42.50"):
    """R32 Ordinary one-sheet workbook with a single numeric rate in A1."""
    return package([("Rates", "visible", sheet(row(1, num("A1", value))))])


def macro_xlsx(value="42.50"):
    """R32 Same workbook plus an inert macro project part."""
    return package([("Rates", "visible", sheet(row(1, num("A1", value))))], macro=True)


def drawing(tag=b"site plan"):
    """R32 Drawing signature followed by inert bytes."""
    return b"AC1032" + tag.ljust(64, b"\0")


def inert_executable():
    """R32 Executable magic only; no headers, code or entry point, so it cannot run."""
    return b"MZ" + bytes(62) + b"synthetic inert signature fixture"


def seven_zip():
    """R32 Signature of a container type the readers do not recognise."""
    return b"7z\xbc\xaf\x27\x1c\x00\x04" + bytes(24)


def zip_with(entries, *, compress=False, links=()):
    """R32 ZIP from (name, bytes) pairs; names in `links` are stored as symbolic links."""
    out = BytesIO()
    with ZipFile(out, "w") as z:
        for name, payload in entries:
            info = ZipInfo(name, date_time=(2026, 4, 7, 12, 0, 0))
            info.create_system = 3
            mode = (stat.S_IFLNK | 0o777) if name in links else (stat.S_IFREG | 0o644)
            info.external_attr = mode << 16
            z.writestr(info, payload, compress_type=ZIP_DEFLATED if compress else ZIP_STORED)
    return out.getvalue()


_END = struct.Struct("<4s4H2IH")
_CENTRAL = struct.Struct("<4s6H3I5H2I")


def bad_offset(data, name="zz-final.pdf"):
    """R32 Append one more directory entry whose local header offset lies past the directory."""
    end = len(data) - _END.size
    sig, disk, first, entries, count, size, start, comment = _END.unpack_from(data, end)
    fields = list(_CENTRAL.unpack_from(data, start))  # copy the first entry's shape
    fields[10], fields[11], fields[12] = len(name), 0, 0
    fields[16] = start + 4096  # offset of a local header that does not exist
    entry = _CENTRAL.pack(*fields) + name.encode()
    directory = data[start:start + size] + entry
    tail = _END.pack(sig, disk, first, entries + 1, count + 1, len(directory), start, comment)
    return data[:start] + directory + tail


def nested(levels, leaf=b"%PDF-1.4 leaf"):
    """R32 Archive nested `levels` deep: level 1 is the outer file."""
    body = archive([("leaf.txt", leaf)])
    for level in range(levels - 1, 0, -1):
        body = archive([(f"level{level + 1}.zip", body)])
    return body


def bomb(members=5, size=400_000):
    """R32 Small deflated archive whose members expand to many zero bytes."""
    return archive([(f"filler{n}.txt", bytes(size)) for n in range(1, members + 1)], compress=True)


def broken_tree_pdf():
    """R32 PDF with valid objects whose page tree claims one page more than it has."""
    body = plain_pdf(2)
    return body.replace(b"/Count 2", b"/Count 3", 1)


def truncated_pdf():
    """R32 PDF cut off before its cross-reference table."""
    body = plain_pdf(2)
    return body[:body.index(b"xref")]


def two_column_pages(interleave=False):
    """R32 A two-column page then a one-column page; optionally interleave the columns in the stream."""
    left = [(60, 700, "Left column line one"), (60, 686, "Left column line two"),
            (60, 672, "Left column line three")]
    right = [(330, 700, "Right column line one"), (330, 686, "Right column line two"),
             (330, 672, "Right column line three")]
    runs = [r for pair in zip(left, right) for r in pair] if interleave else left + right
    single = [(60, 700, "Single column annex text"), (60, 686, "continues on this line")]
    return text_pdf([dict(runs=runs), dict(runs=single)])


def plain_text_pages(*texts):
    """R32 One line per page; None makes the font unreadable, bytes add unmappable glyphs."""
    pages = []
    for text in texts:
        if text is None:
            pages.append(dict(runs=[dict(x=60, y=700, text="Unreadable body", font="F9")]))
        elif isinstance(text, bytes):  # a readable line, then glyph codes the font cannot map
            pages.append(dict(runs=[(60, 700, "Schedule of rates continues"),
                                    dict(x=60, y=686, text=text, font="Mark")]))
        else:
            pages.append(dict(runs=[(60, 700, text)]))
    return text_pdf(pages)


FOOTER = "Synthetic tender volume - not an official copy"
LIABILITY = "Liability is capped at the contract value."


def footer_pages(liability_in_footer=False):
    """R32 Three pages with a repeated footer; the liability clause sits in the body or the footer band."""
    pages = []
    for n in range(1, 4):
        runs = [(60, 700, f"Section {n} general conditions"), (60, 30, FOOTER)]
        if n == 2:
            runs.append((60, 44, LIABILITY) if liability_in_footer else (60, 600, LIABILITY))
        pages.append(dict(runs=runs))
    return text_pdf(pages)


def numbered_pages(covers=0, count=6):
    """R32 Numbered pages 1..count with printed folios, after `covers` unnumbered cover pages."""
    pages = [dict(label="", runs=[(60, 700, f"Cover sheet {c} of the synthetic volume")])
             for c in range(1, covers + 1)]
    for n in range(1, count + 1):
        pages.append(dict(label=str(n), runs=[(60, 700, f"Clause body on printed page {n}"),
                                              (300, 30, str(n))]))
    return text_pdf(pages)


class AbortingStream:
    """R32 Byte stream that fails after `abort_at` bytes and charges the clock per chunk."""

    def __init__(self, data, clock, *, abort_at=None, tick=0.5):
        self.data, self.pos, self.clock, self.tick = data, 0, clock, tick
        self.abort_at = len(data) if abort_at is None else abort_at

    def read(self, n=-1):
        if self.pos >= self.abort_at and self.abort_at < len(self.data):
            raise ConnectionAbortedError("synthetic read abort")
        stop = self.abort_at if n < 0 else min(self.abort_at, self.pos + n)
        block = self.data[self.pos:stop]
        self.pos = stop
        if block:
            self.clock.advance(self.tick)
        return block
