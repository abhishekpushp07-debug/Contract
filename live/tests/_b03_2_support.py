"""Offline tripwire and synthetic listing rows for the B03-2 accounting tests.

Arm the tripwire before importing live code. The rows are invented. Their
references only imitate common Indian formats.
"""
from hashlib import sha256
import json
import socket


def _tripped(*args, **kwargs):
    raise AssertionError("Network access attempted in an offline test")


def arm():
    """Make every outbound socket path raise. Safe to call repeatedly."""
    socket.socket.connect = _tripped
    socket.socket.connect_ex = _tripped
    socket.socket.sendto = _tripped
    socket.create_connection = _tripped
    socket.getaddrinfo = _tripped


def prove_tripwire(test):
    # Local-only targets: an unarmed call fails with OSError, never reaching a network.
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as probe:
        calls = (lambda: probe.connect("/nonexistent/b03-2"),
                 lambda: probe.connect_ex("/nonexistent/b03-2"),
                 lambda: probe.sendto(b"x", "/nonexistent/b03-2"),
                 lambda: socket.create_connection(("127.0.0.1", 9), timeout=0.01),
                 lambda: socket.getaddrinfo("127.0.0.1", 9))
        for call in calls:
            with test.assertRaisesRegex(AssertionError, "Network access"):
                call()


def row(tender_id, reference_number, title, **extra):
    """A parsed listing row with the SHA-256 of its canonical JSON as fingerprint."""
    item = dict(tender_id=tender_id, reference_number=reference_number, title=title, **extra)
    canonical = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return dict(item, fingerprint=sha256(canonical.encode()).hexdigest())


def capture(page, coverage, *items):
    return dict(page=page, coverage=coverage, rows=list(items))


def outcomes(account):
    """The disposition of each row in account order."""
    return [(r.page, r.tender_id, r.disposition, r.reason) for r in account.rows]


def assert_rejected(test, book, pattern, call):
    """The call raises ValueError and leaves the writes and account bytes as they were."""
    writes, before = book.writes, book.account().encode()
    with test.assertRaisesRegex(ValueError, pattern):
        call()
    test.assertEqual(book.writes, writes)
    test.assertEqual(book.account().encode(), before)


PWD, RWD = "bihar-pwd/active/1", "bihar-rwd/active/1"
PWD_NEXT = "bihar-pwd/active/2"


def scan():
    """Captures, kinds and an independent ledger for a scan touching every disposition."""
    pwd = dict(issuer="PWD Patna", financial_year="2026-27")
    wall = row("2026_PWD_123456_1", "NIT-04/2026-27",
               "Construction of boundary wall at Block office Saharsa", **pwd)
    award = row("2026_PWD_120001_1", "NIT-01/2026-27", "Award: repair of PWD rest house, Saharsa", **pwd)
    notice = row("2026_PWD_123499_1", "Corr-02/2026-27",
                 "Corrigendum: closing date of NIT-03/2026-27 extended", **pwd)
    eoi = row("2026_UDHD_130007_1", "EOI-07/2026-27", "Expression of interest: city sanitation plan, Gaya",
              issuer="UDHD Patna", financial_year="2026-27")
    unknown = row("2026_PWD_123470_1", "NIT-08/2026-27", "Notice regarding pre-bid meeting venue", **pwd)
    # The same reference under another issuer is a collision, not a copy.
    collision = row("2026_RWD_55012_1", "NIT-04/2026-27", "Rural road from Simri to Bakhtiyarpur",
                    issuer="RWD Gaya", financial_year="2026-27")
    captures = [capture(PWD, "rows", wall, award, notice),
                capture(PWD_NEXT, "partial", wall, eoi),
                capture(PWD_NEXT, "rows", wall, eoi, unknown),
                capture(RWD, "rows", collision)]
    kinds = {wall["fingerprint"]: "invitation", award["fingerprint"]: "award",
             notice["fingerprint"]: "corrigendum", eoi["fingerprint"]: "eoi",
             unknown["fingerprint"]: "unknown_review", collision["fingerprint"]: "invitation"}
    ledger = {"NIT-04/2026-27", "NIT-01/2026-27", "EOI-07 / 2026-27", "NIT-09/2026-27",
              "WRD/EE/14/2026-27"}
    return captures, kinds, ledger
