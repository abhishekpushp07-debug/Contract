"""Shared synthetic fixtures for the B02-3 listing tests. Reserved domains only."""
import socket
from unittest import mock

_PATCHES = []


def arm_tripwire():
    def refuse(*args, **kwargs):
        raise AssertionError("network used in an offline test")
    for target in ("socket.socket.connect", "socket.create_connection", "socket.getaddrinfo",
                   "socket.socket.connect_ex", "socket.socket.sendto"):
        patch = mock.patch(target, refuse)
        patch.start()
        _PATCHES.append(patch)


def disarm_tripwire():
    while _PATCHES:
        _PATCHES.pop().stop()


def tripwire_is_armed():
    def on_socket(method, *args):
        with socket.socket() as sock:
            return getattr(sock, method)(*args)
    probes = (lambda: socket.getaddrinfo("delta.example", 443),
              lambda: socket.create_connection(("delta.example", 443)),
              lambda: on_socket("connect", ("192.0.2.1", 1)),
              lambda: on_socket("connect_ex", ("192.0.2.1", 1)),
              lambda: on_socket("sendto", b"x", ("192.0.2.1", 1)))
    for probe in probes:
        try:
            probe()
        except AssertionError:
            continue
        return False
    return True


def table(headers, rows):
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<html><body><table><tr>{head}</tr>{body}</table></body></html>"


def page(markup):
    return markup.encode("utf-8")


class Verdict:
    """Compare an Outcome by coverage, reasons and rows, ignoring its binding fields."""

    def __init__(self, coverage, reasons, rows=()):
        self.shape = (coverage, tuple(reasons), tuple(rows))

    def __eq__(self, other):
        return (other.coverage, other.reasons, other.rows) == self.shape

    __hash__ = None

    def __repr__(self):
        return f"Verdict{self.shape}"


HEADERS = ("Tender ID", "Title")


def empty_table(headers=HEADERS, marker="No Results"):
    """The listing template with the official marker inside it, after the header row."""
    head = "".join(f"<th>{h}</th>" for h in headers)
    return f"<table><tr>{head}</tr><tr><td colspan='{len(headers)}'>{marker}</td></tr></table>"


def empty_page(before="", after="", headers=HEADERS, marker="No Results"):
    return f"<html><body>{before}{empty_table(headers, marker)}{after}</body></html>"


KNOWN = table(HEADERS, [["T-9", "Known record"]])
