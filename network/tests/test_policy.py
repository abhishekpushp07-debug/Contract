import unittest

from network.policy import Blocked, parse, select


class LocatorTests(unittest.TestCase):
    def setUp(self):
        self.origin = "https://bids.example"
        self.target = parse(self.origin + "/public/a", 128)

    def test_schemes_and_default_ports(self):
        self.assertEqual(parse("HTTPS://Bids.Example:443/public/a", 128), self.target)
        self.assertEqual(parse("http://bids.example:80/", 128).port, 80)
        for url in ("file:///a", "mailto:a@b.example", "ftp://bids.example/",
                    "https://u@bids.example/", "https://@bids.example/",
                    self.origin + ":444/", self.origin + ":/", self.origin + "/a\n",
                    self.origin + "#part", self.origin + "\\a", "https://bids.example./"):
            with self.subTest(url=url), self.assertRaises(Blocked):
                parse(url, 128)

    def test_length_includes_resolved_path_and_query(self):
        for url, previous in ((self.origin + "/" + "x"*110, None),
                              ("a?" + "x"*100, self.target)):
            with self.assertRaisesRegex(Blocked, "url_length"):
                parse(url, 128, previous)

    def test_check_raw_locations_before_join(self):
        self.assertEqual(parse("new", 128, self.target).path, "/public/new")
        for location in ("../other", "./other", "https:other", "//@bids.example/a",
                         "///other.example/", "/public//a", "/public/%2f", "a;b", "a?b=%"):
            with self.subTest(location=location), self.assertRaises(Blocked):
                parse(location, 128, self.target)

    def test_scope_is_exact_or_directory(self):
        grants = [dict(origin=self.origin, path=p) for p in ("/public/", "/public/a", "/info")]
        self.assertEqual(select(grants, self.target)["path"], "/public/a")
        self.assertEqual(select(grants, parse("aa", 128, self.target))["path"], "/public/")
        for location in ("/publicity/a", "/INFO", "/info/a", "//x.bids.example/public/a"):
            with self.assertRaises(Blocked):
                select(grants, parse(location, 128, self.target))
