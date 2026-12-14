"""B02.14: a relative detail link resolves against its own tenant or stays an unresolved locator."""
import unittest

from live.listing import Capture, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

DELTA = "https://delta.example/public/"
CEDAR = "https://cedar.example/public/"


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def read(href, base=DELTA, listing=None, directory=None):
    markup = table(["Tender ID", "Title", "Details"],
                   [["D/1", "Dock one", f"<a href=\"{href}\">View</a>"]])
    return read_listing(Capture("src", "t", "active", 200, page(markup),
                                listing or base + "active", directory or base))


def detail(*args, **kwargs):
    outcome = read(*args, **kwargs)
    assert outcome.coverage == "rows", outcome
    return outcome.rows[0].detail


class LocatorTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_relative_link_resolves_against_its_own_tenant(self):
        self.assertEqual(detail("view?id=7"), {"url": "https://delta.example/public/view?id=7"})
        self.assertEqual(detail("view?id=7", base=CEDAR), {"url": "https://cedar.example/public/view?id=7"})
        self.assertEqual(detail("/public/t/9"), {"url": "https://delta.example/public/t/9"})
        self.assertEqual(detail("https://delta.example/public/t/9"),
                         {"url": "https://delta.example/public/t/9"})

    def test_mutated_links_stay_unresolved_locators(self):
        cases = {
            "https://cedar.example/public/view?id=7": "outside_tenant_path",  # other tenant
            "//cedar.example/public/view": "outside_tenant_path",
            "/public2/view": "outside_tenant_path",  # prefix lookalike
            "/admin/view": "outside_tenant_path",
            "../other/view": "unsupported_link",
            "http://delta.example/public/view": "unsupported_link",  # no https downgrade
            "javascript:open(1)": "unsupported_link",
            "view#frag": "unsupported_link",
            "view?sessionid=abc": "session_link",
        }
        for href, reason in cases.items():
            with self.subTest(href=href):
                result = detail(href)
                self.assertEqual((result["unresolved"], result["reason"]), (True, reason))
                self.assertNotIn("url", result)
                if reason == "session_link":
                    self.assertNotIn("abc", repr(result))
                else:
                    self.assertEqual(result["locator"], href)

    def test_missing_scope_or_link_is_unresolved_and_bad_scope_refused(self):
        markup = page(table(["Tender ID", "Title", "Details"],
                            [["D/1", "Dock", "<a href='view'>V</a>"], ["D/2", "Pier", "none"]]))
        rows = read_listing(Capture("s", "t", "active", 200, markup)).rows
        self.assertEqual(rows[0].detail, {"unresolved": True, "reason": "no_tenant_scope", "locator": "view"})
        scoped = read_listing(Capture("s", "t", "active", 200, markup, DELTA + "a", DELTA)).rows
        self.assertEqual(scoped[1].detail, {"unresolved": True, "reason": "no_detail_link"})
        for listing, directory in ((CEDAR + "a", DELTA), (DELTA + "a", "https://delta.example/public"),
                                   (DELTA, None), ("http://10.0.0.1/p/", "http://10.0.0.1/p/")):
            with self.assertRaises(ValueError):
                read_listing(Capture("s", "t", "active", 200, markup, listing, directory))

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read("view?id=7")).encode(), repr(read("view?id=7")).encode())
        self.assertEqual(read("../x"), read("../x"))


if __name__ == "__main__":
    unittest.main()
