"""Shared synthetic fixtures for the B02-3 listing tests. Reserved domains only."""
import socket
from unittest import mock

_PATCHES = []


def arm_tripwire():
    def refuse(*args, **kwargs):
        raise AssertionError("network used in an offline test")
    for target in ("socket.socket.connect", "socket.create_connection", "socket.getaddrinfo"):
        patch = mock.patch(target, refuse)
        patch.start()
        _PATCHES.append(patch)


def disarm_tripwire():
    while _PATCHES:
        _PATCHES.pop().stop()


def tripwire_is_armed():
    try:
        socket.getaddrinfo("delta.example", 443)
    except AssertionError:
        return True
    return False


def table(headers, rows):
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<html><body><table><tr>{head}</tr>{body}</table></body></html>"


def page(markup):
    return markup.encode("utf-8")
