"""Shared fixtures for the B04-2 traffic tests: the offline tripwire and a ledger on an injected clock."""
import unittest

from _b03_2_support import arm, prove_tripwire  # noqa: F401  (the same socket tripwire)

MIDNIGHT = 1797359400  # 2026-12-15T18:30:00Z = 2026-12-16 00:00 IST
T0 = MIDNIGHT - 3600  # 2026-12-15 23:00 IST


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now


def ledger(hosts, portals, clock=None, gap=0.0):
    from live.traffic import Ledger
    return Ledger(hosts, portals, clock or Clock(), gap=gap)


class Base(unittest.TestCase):
    def test_tripwire_fires(self):
        prove_tripwire(self)

    def assert_unchanged(self, led, call, pattern="."):
        before = led.snapshot()
        with self.assertRaisesRegex(ValueError, pattern):
            call()
        self.assertEqual(led.snapshot(), before)
