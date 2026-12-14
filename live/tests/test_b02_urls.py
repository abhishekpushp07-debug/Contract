from unittest import TestCase

from _b02_2_support import ob  # noqa: F401  (arms the offline tripwire first)
from live import urls

U = urls.canonical_url


class ParamKindTests(TestCase):
    CREDENTIAL = ("sessionToken authToken accessToken refreshToken idToken userToken csrfToken csrftoken "
                  "clientSecret secretKey privateKey authorization jwt bearer key ticket otp pass AWSAccessKeyId "
                  "SAMLResponse api-key api.key x-api-key page_token sig_date app_key auth_key subscription-key "
                  "api_key_v2 keyId X-Amz-Signature X-Goog-Credential %2573essionToken").split()
    SESSION = "JSESSIONID PHPSESSID ASPSESSIONIDQASDF sessid CFTOKEN cfid".split()
    PLAIN = ("id page sid tenderid sp service component session author authority keyword monkey passage "
             "footprint").split()

    def test_rule_v2_vectors(self):
        for kind, names in (("credential", self.CREDENTIAL), ("session", self.SESSION), ("plain", self.PLAIN)):
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(urls.param_kind(name), kind)
        with self.assertRaises(ValueError):
            urls.param_kind(5)

    def test_prefixes_and_repeated_decoding(self):
        for name in ("X-Amz-Date", "x-goog-user-project", "%2578-amz-date"):
            self.assertEqual(urls.param_kind(name), "credential")
        self.assertEqual(urls.param_kind("%2573essionid"), "session")
        self.assertEqual(urls.param_kind("%252573essionid"), "session")

    def test_credentials_refused_in_every_spelling(self):
        for name in self.CREDENTIAL:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    U(f"https://a.example/x?{name}=1")
                self.assertTrue(urls.has_credentials(f"https://a.example/x?{name}=1"))

    def test_false_positives_are_deliberate_fail_closed(self):
        # harmless names such as page_token and sig_date are refused on purpose
        for name in ("page_token", "next-page-token", "tokenType", "sig_date"):
            self.assertEqual(urls.param_kind(name), "credential")

    def test_data_gov_in_style_api_key_refused(self):
        with self.assertRaises(ValueError):
            U("https://api.data.gov.in/resource/abc?api-key=579b464db66ec23bdd000001&format=json")

    def test_nested_signed_url_in_a_query_value_is_a_credential(self):
        for value in ("https%3A%2F%2Fx.example%2Ff%3FX-Amz-Signature%3Dabc",
                      "https%253A%252F%252Fx.example%252Ff%253Ftoken%253D1", "http%3A%2F%2Fu%40x.example%2Ff"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                U(f"https://a.example/x?u={value}")
        self.assertEqual(U("https://a.example/x?u=https%3A%2F%2Fx.example%2Ff%3Fpage%3D2"),
                         "https://a.example/x?u=https%3A%2F%2Fx.example%2Ff%3Fpage%3D2")


class CanonicalUrlTests(TestCase):
    def test_userinfo_and_non_https_refused(self):
        for url in ("https://u@a.example/x", "https://u:p@a.example/x", "http://a.example/x",
                    "ftp://a.example/x", "//a.example/x", "https:///x", "", "https://a.example:abc/x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                U(url)
        self.assertTrue(urls.has_credentials("https://u:p@a.example/x"))
        self.assertFalse(urls.has_credentials("https://a.example/x?page=2"))
        self.assertFalse(urls.has_credentials("https://a.example:abc/x"))

    def test_identity_normalisation(self):
        self.assertEqual(U("HTTPS://A.Example.:443/t/1;jsessionid=AB12?b=2&a=1&JSESSIONID=z&cfid=9#frag"),
                         "https://a.example/t/1?a=1&b=2")
        self.assertEqual(U("https://a.example:8443/x"), "https://a.example:8443/x")
        self.assertEqual(U("https://a.example/svc?wsdl"), "https://a.example/svc?wsdl")
        self.assertEqual(U("https://a.example/x;lang=en;sid=5;JSESSIONID=1"), "https://a.example/x;lang=en")
        self.assertEqual(U("https://a.example"), "https://a.example")

    def test_sid_is_stripped_only_as_a_path_parameter(self):
        self.assertNotEqual(U("https://a.example/x?sid=101"), U("https://a.example/x?sid=102"))
        self.assertEqual(U("https://a.example/x?sid=101"), "https://a.example/x?sid=101")
        self.assertEqual(U("https://a.example/x;sid=101"), "https://a.example/x")

    def test_lossless_path_and_query(self):
        self.assertNotEqual(U("https://a.example/%E9.pdf"), U("https://a.example/%E8.pdf"))
        self.assertNotEqual(U("https://a.example/2026%2F123"), U("https://a.example/2026/123"))
        self.assertEqual(U("https://a.example/a%ZZb%"), "https://a.example/a%ZZb%")
        self.assertEqual(U("https://a.example/%e9%2f%3b%3f%25"), "https://a.example/%E9%2F%3B%3F%25")
        self.assertEqual(U("https://a.example/%41%7e%2d%2E%5f%61"), "https://a.example/A~-._a")   # unreserved only
        self.assertEqual(U("https://a.example/x?q=%e9%7e"), "https://a.example/x?q=%E9~")
        self.assertEqual(U("https://a.example/x?q=a%2Fb"), "https://a.example/x?q=a%2Fb")

    def test_encoded_credential_path_parameter_refused_but_not_rewritten(self):
        with self.assertRaises(ValueError):
            U("https://a.example/x%3Btoken%3D1")
        self.assertEqual(U("https://a.example/x%3Blang%3Den"), "https://a.example/x%3Blang%3Den")

    def test_encoded_session_path_parameter_refused_not_rewritten(self):
        for path in ("x%3Bjsessionid%3DAB12", "x%3BPHPSESSID%3D1", "x%253Bjsessionid%253D1"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                U(f"https://a.example/{path}")

    def test_repeated_query_keys_keep_their_order(self):
        self.assertNotEqual(U("https://a.example/x?id=7&id=5"), U("https://a.example/x?id=5&id=7"))
        self.assertEqual(U("https://a.example/x?id=7&b=1&id=5"), "https://a.example/x?b=1&id=7&id=5")

    def test_replay_same_output(self):
        once = U("https://A.example/p;jsessionid=1?z=1&a=2")
        self.assertEqual(U(once), once)
