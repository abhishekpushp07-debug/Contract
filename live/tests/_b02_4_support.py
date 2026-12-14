"""Socket tripwire and synthetic live items for the B02-4 classification tests.

Every issuer, reference and address below is invented. Hosts use the reserved
.example domain. None of this is real tender data.
"""
import json
import socket
from unittest import mock

ISSUER = "Executive Engineer, Rural Works Division No. 3, Example District"


def _refuse(*args, **kwargs):
    raise AssertionError("Network access attempted in an offline classification test")


def arm(add_cleanup):
    """Make every outbound connection or name lookup fail for the whole test module."""
    for owner, name in ((socket.socket, "connect"), (socket, "create_connection"),
                        (socket, "getaddrinfo")):
        patcher = mock.patch.object(owner, name, _refuse)
        patcher.start()
        add_cleanup(patcher.stop)


def check_tripwire(case):
    with case.assertRaises(AssertionError):
        socket.getaddrinfo("tenders.example", 443)
    with case.assertRaises(AssertionError):
        socket.create_connection(("tenders.example", 443), timeout=1)
    with socket.socket() as sock, case.assertRaises(AssertionError):
        sock.connect(("192.0.2.1", 443))


def item(title, **fields):
    """One parsed listing or detail item from the synthetic issuer."""
    return dict(title=title, issuer=ISSUER, **fields)


def dump(value):
    """Exact bytes, in the caller's own key order."""
    return json.dumps(value, ensure_ascii=False).encode()
