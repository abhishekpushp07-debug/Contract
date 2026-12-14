"""Shared offline fixtures for the L02 GePNIC tests. All titles, ids and organisations are
invented; only the field names and value formats follow the public portal."""
from contextlib import ExitStack
import json
from unittest import TestCase
from unittest.mock import patch

ORIGIN = "https://etenders.demo.example"
SOURCE_KEY = "gepnic:demo"
TENANT = "demo"
SERVICE = "nggepnic_home_service"

_TRIPWIRE = ("socket.socket.connect", "socket.socket.connect_ex", "socket.socket.sendto",
             "socket.create_connection", "socket.getaddrinfo")


def tripwire():
    """Make every outbound network step raise. The socket constructor is left alone."""
    stack = ExitStack()
    for target in _TRIPWIRE:
        stack.enter_context(patch(target, side_effect=AssertionError(f"network used: {target}")))
    return stack


class Offline(TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(tripwire())


def home_page(*names, extra=""):
    """A synthetic Vue-era home page that declares warName in each of its script blocks."""
    blocks = "".join(f'<script>\nvar ipAddress = window.location.host;\nvar uiWarName = "";\n'
                     f'var warName = "{name}";\nvar domainName = protocol +ipAddress + \'/\'+warName;\n'
                     f'</script>\n' for name in names)
    return (f"<!DOCTYPE html><html><head><title>eProcurement System Demo State</title></head>"
            f"<body>\n{blocks}{extra}</body></html>").encode()


HOME = home_page(SERVICE + "/", SERVICE + "/", SERVICE + "/")
EXPIRED = (b"<html><body><p>Your session in the client area has expired.</p>"
           b"<a href=\"/nicgep/app\">Home</a></body></html>")


def encode(doc):
    return json.dumps(doc, ensure_ascii=False).encode()


def portal_content(portal_url=ORIGIN + "/", code="demo"):
    return encode({"multistatePortal": False, "multistateDelimit": "", "defaultLanguage": "en",
                   "defaultColour": "saffron", "portalUrl": portal_url, "code": code,
                   "subDomainName": None, "enableGuidedTour": True,
                   "addressbar": "eProcurement System Demo State"})
