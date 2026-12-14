"""Socket tripwire and synthetic live items for the B02-4 classification tests.

Every issuer, reference and address below is invented. Hosts use the reserved
.example domain. None of this is real tender data.
"""
import json
import socket
from unittest import mock

from live.classify import admit

ISSUER = "Executive Engineer, Rural Works Division No. 3, Example District"
OBSERVED = "2026-06-01T10:00"  # When the synthetic items were seen, on the issuer's clock.
OPEN_UNTIL = "2026-06-30T15:00"  # A closing time still ahead of OBSERVED.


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


def admitted(register, notice, observed_at=OBSERVED):
    """The admit() status for a notice. One that states no closing time gets OPEN_UNTIL.

    These suites test which kinds may be written. The deadline gate itself is tested
    in test_b02_20_submission.py with the closing time each item really carries.
    """
    dates = notice.get("dates", {}) if isinstance(notice, dict) else None
    if isinstance(dates, dict) and "closing" not in dates:
        notice = dict(notice, dates=dict(dates, closing=OPEN_UNTIL))
    return admit(register, notice, observed_at)["status"]
