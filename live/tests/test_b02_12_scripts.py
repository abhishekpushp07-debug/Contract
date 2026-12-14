"""B02.12: mixed Hindi and English text keeps both scripts and the printed reference."""
import unicodedata
import unittest

from live.listing import Capture, read_listing
from _b02_3_support import arm_tripwire, disarm_tripwire, page, table, tripwire_is_armed

TITLE = "सड़क निर्माण कार्य / Road construction work, Block-II"
REFERENCE = "PWD/रोड/2026-27/04"


def setUpModule():
    arm_tripwire()


def tearDownModule():
    disarm_tripwire()


def read(title=TITLE, reference=REFERENCE, status=200):
    markup = table(["Tender Reference Number", "Title"], [[reference, title]])
    return read_listing(Capture("src-delta", "delta", "active", status, page(markup)))


class ScriptTests(unittest.TestCase):
    def test_tripwire_is_armed(self):
        self.assertTrue(tripwire_is_armed())

    def test_mixed_scripts_survive_with_exact_codepoints(self):
        outcome = read()
        self.assertEqual(outcome.coverage, "rows")
        row = outcome.rows[0]
        self.assertEqual([ord(c) for c in row.title], [ord(c) for c in TITLE])
        self.assertEqual([ord(c) for c in row.reference_number], [ord(c) for c in REFERENCE])
        self.assertTrue(any("ऀ" <= c <= "ॿ" for c in row.title))
        self.assertTrue(any("A" <= c <= "z" for c in row.title))

    def test_normalisation_form_is_preserved_not_altered(self):
        mixed = TITLE + " / Caf\u00e9"  # precomposed e-acute differs between NFC and NFD
        for form in ("NFC", "NFD"):
            title = unicodedata.normalize(form, mixed)
            reference = unicodedata.normalize(form, REFERENCE)
            row = read(title, reference).rows[0]
            self.assertEqual((row.title, row.reference_number), (title, reference), form)
        self.assertNotEqual(unicodedata.normalize("NFC", mixed), unicodedata.normalize("NFD", mixed))

    def test_ascii_whitespace_collapses_and_unicode_spaces_stay(self):
        row = read("  सड़क\n\t निर्माण\r\n  कार्य ", "PWD/\n      रोड/04").rows[0]
        self.assertEqual(row.reference_number, "PWD/ रोड/04")
        self.assertEqual(row.title, "सड़क निर्माण कार्य")
        kept = read("Road\u00a0works\u2003Block", "R\u00a0/1").rows[0]
        self.assertEqual((kept.title, kept.reference_number), ("Road\u00a0works\u2003Block", "R\u00a0/1"))
        edge = read("\u00a0Road\u00a0", "R/1").rows[0]
        self.assertEqual(edge.title, "\u00a0Road\u00a0")  # not ASCII space: untouched

    def test_mutation_non_utf8_bytes_are_refused_not_mangled(self):
        # Same text in a legacy encoding would be mojibake; it must not be read as rows.
        legacy = table(["Tender ID", "Title"], [["A/1", TITLE]]).encode("utf-16")
        outcome = read_listing(Capture("k", "t", "active", 200, legacy))
        self.assertEqual((outcome.coverage, outcome.rows), ("unknown", ()))
        self.assertEqual(read(status=500).coverage, "unknown")

    def test_replay_is_byte_identical(self):
        self.assertEqual(repr(read()).encode(), repr(read()).encode())
        self.assertEqual(read(), read())


if __name__ == "__main__":
    unittest.main()
