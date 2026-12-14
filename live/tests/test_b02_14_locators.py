"""B02.14: a relative detail link resolves against its own tenant or stays an unresolved locator."""
from hashlib import sha256
import unittest

from live.listing import Capture, _param_kind, read_listing
from _b02_3_support import Verdict, arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

DELTA = "https://delta.example/public/"
CEDAR = "https://cedar.example/public/"


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def markup(href):
    return table(["Tender ID", "Title", "Details"], [["D/1", "Dock one", f"<a href=\"{href}\">View</a>"]])


def read(href, base=DELTA, listing=None, directory=None):
    return read_listing(Capture("src", "t", "active", 200, page(markup(href)),
                                listing or base + "active", directory or base))


def detail(*args, **kwargs):
    outcome = read(*args, **kwargs)
    assert outcome.coverage == "rows", outcome
    return outcome.rows[0].detail


def hashed(href, reason):
    return {"unresolved": True, "reason": reason, "href_sha256": sha256(href.encode()).hexdigest()}


class LocatorTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_relative_link_resolves_against_its_own_tenant(self):
        self.assertEqual(detail("view?id=7"), {"url": "https://delta.example/public/view?id=7"})
        self.assertEqual(detail("view?id=7", base=CEDAR), {"url": "https://cedar.example/public/view?id=7"})
        self.assertEqual(detail("/public/t/9"), {"url": "https://delta.example/public/t/9"})
        self.assertEqual(detail("https://delta.example/public/t/9"),
                         {"url": "https://delta.example/public/t/9"})
        self.assertEqual(detail("view?tenderid=7&page=2"),
                         {"url": "https://delta.example/public/view?tenderid=7&page=2"})

    def test_mutated_links_stay_unresolved_and_carry_only_a_hash(self):
        cases = {
            "https://cedar.example/public/view?id=7": "outside_tenant_path",  # other tenant
            "//cedar.example/public/view": "outside_tenant_path",
            "/public2/view": "outside_tenant_path",  # prefix lookalike
            "/admin/view": "outside_tenant_path",
            "../other/view": "unsupported_link",
            "http://delta.example/public/view": "unsupported_link",  # no https downgrade
            "view#frag": "unsupported_link",
        }
        for href, reason in cases.items():
            with self.subTest(href=href):
                self.assertEqual(detail(href), hashed(href, reason))

    def test_credentials_never_reach_the_output(self):
        cases = (
            "view?sessionid=SECRET", "view?token=SECRET", "view?SESSION_ID=SECRET",
            "view?api-key=SECRET", "view?api_key=SECRET", "view?auth=SECRET", "view?pwd=pa55",
            "view?client_secret=SECRET", "view?X-Amz-Signature=SECRET", "view?x-goog-credential=SECRET",
            "view?%2573essionToken=SECRET", "view?to%6Ben=SECRET", "view?cftoken=SECRET",
            "view;jsessionid=SECRET?id=1", "view;JSESSIONID=SECRET", "view?id=1&phpsessid=SECRET",
            "view?access_key=SECRET", "view;token=SECRET/x?id=1", "view?passwd=pa55", "view?sig=SECRET",
            "view?sessionToken=SECRET", "view?AWSAccessKeyId=SECRET", "view;jsessionid=cookie",
            "https://user:pa55@delta.example/public/view",
        )
        for href in cases:
            with self.subTest(href=href):
                outcome = read(href)
                self.assertEqual(outcome.rows[0].detail, hashed(href, "credential_in_link"))
                text = repr(outcome).lower()
                for word in ("secret", "pa55", "cookie"):
                    self.assertNotIn(word, text)
        for href in ("javascript:alert('SECRET')", "data:text/html,SECRET",
                     "data:text/html," + "SECRET" * 800, "JavaScript:void(0)",
                     "javascript:go('x?token=SECRET')"):
            with self.subTest(href=href[:30]):
                outcome = read(href)
                self.assertEqual(outcome.rows[0].detail["reason"], "unsupported_link")
                self.assertEqual(set(outcome.rows[0].detail), {"unresolved", "reason", "href_sha256"})
                self.assertNotIn("secret", repr(outcome).lower())

    def test_shared_parameter_rule_v2(self):
        credential = """sessionToken authToken accessToken refreshToken idToken userToken csrfToken
            csrftoken clientSecret secretKey privateKey authorization jwt bearer key ticket otp pass
            AWSAccessKeyId SAMLResponse api-key api.key x-api-key page_token sig_date X-Amz-Signature
            X-Goog-Credential %2573essionToken userKey myAuth appSig x-amz-date X-Goog-Algorithm user_pass xsrf PASSWORD""".split()
        session = "JSESSIONID PHPSESSID ASPSESSIONIDQASDF sessid CFTOKEN cfid ASP.NET_SessionId".split()
        plain = """id page sid tenderid sp service component session author authority keyword monkey
            passage footprint tid""".split()
        for name in credential:
            self.assertEqual(_param_kind(name), "credential", name)
        for name in session:
            self.assertEqual(_param_kind(name), "session", name)
        for name in plain:
            self.assertEqual(_param_kind(name), "plain", name)
        self.assertEqual(_param_kind("%252573essionToken"), "credential")  # triple encoding
        self.assertEqual(_param_kind("%256Asessionid"), "session")  # only double decoding reveals it
        self.assertEqual(_param_kind("%25256Asessionid"), "session")
        for name in plain:
            self.assertEqual(detail(f"view?{name}=7"), {"url": f"https://delta.example/public/view?{name}=7"})
        for name in session + credential[:6]:
            self.assertEqual(detail(f"view?{name}=7")["reason"], "credential_in_link", name)

    def test_credential_check_runs_before_the_scope_check(self):
        rows = read_listing(Capture("s", "t", "active", 200, page(markup("view?sig=SECRET")))).rows
        self.assertEqual(rows[0].detail, hashed("view?sig=SECRET", "credential_in_link"))
        rows = read_listing(Capture("s", "t", "active", 200, page(markup("view?id=7")))).rows
        self.assertEqual(rows[0].detail, hashed("view?id=7", "no_tenant_scope"))

    def test_missing_or_ambiguous_links(self):
        body = page(table(["Tender ID", "Title", "Details"],
                          [["D/1", "Dock", "<a href='a'>V</a><a href='b'>W</a>"], ["D/2", "Pier", "none"]]))
        rows = read_listing(Capture("s", "t", "active", 200, body, DELTA + "a", DELTA)).rows
        self.assertEqual(rows[0].detail["reason"], "ambiguous_detail_link")
        self.assertNotIn("locator", rows[0].detail)
        self.assertEqual(rows[1].detail, {"unresolved": True, "reason": "no_detail_link"})

    def test_final_url_outside_the_tenant_is_unknown_not_an_error(self):
        body = page(markup("view"))
        for listing in ("https://sso.example/login", "http://delta.example/public/active",
                        "https://cedar.example/public/active", "https://delta.example/other/active",
                        "https://delta.example/publicity/active", "https://delta.example/public",
                        "https://10.0.0.1/public/active"):
            with self.subTest(listing=listing):
                self.assertEqual(read_listing(Capture("s", "t", "active", 200, body, listing, DELTA)),
                                 Verdict("unknown", ("outside_tenant",), ()))

    def test_malformed_tenant_directory_is_refused(self):
        body = page(markup("view"))
        for listing, directory in ((DELTA + "a", "https://delta.example/public"),
                                   (DELTA + "a", DELTA + "?x=1"), (DELTA + "a", "ftp://delta.example/public/"),
                                   (DELTA, None), (None, DELTA), (DELTA + "a", "http://10.0.0.1/p/"),
                                   (5, DELTA)):
            with self.assertRaises(ValueError, msg=(listing, directory)):
                read_listing(Capture("s", "t", "active", 200, body, listing, directory))

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read("view?id=7")).encode(), repr(read("view?id=7")).encode())
        self.assertEqual(read("../x"), read("../x"))


if __name__ == "__main__":
    unittest.main()
