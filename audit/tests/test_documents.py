"""File references are scoped to cited invitations and counted independently."""

from copy import deepcopy
import unittest

from audit import baseline
from audit.fixtures import fixture


def _window(number=11):
    return fixture(number)["documents"][0]


def _result(row):
    return baseline(dict(documents=[row]))["windows"][0]


class Documents(unittest.TestCase):
    def test_two_annexures_on_one_invitation_and_one_omission(self):
        row = _window()
        first, second = row["reference"]["files"]
        row["reference"]["files"] = [second, first, dict(first)]
        row["reference"]["invitations"].append(dict(id="P3", lots=["03"]))
        row["collector"]["files"].append(dict(first))
        original = deepcopy(row)
        result = _result(row)
        self.assertEqual(row, original)
        self.assertEqual(result["reference_count"], 1)
        self.assertEqual(result["invitations"], [dict(id="P3", lots=["01", "02", "03"])])
        self.assertEqual(result["matched"], ["P3"])
        self.assertEqual(result["files"], dict(reference=[first, second], collector=[first],
                                               matched=[first], missing=[second], collector_only=[]))
        row["collector"].update(invitations=[], files=[])
        result = _result(row)
        self.assertEqual(result["missing"], ["P3"])
        self.assertEqual(result["files"]["missing"], [first, second])

    def test_same_file_id_cannot_hide_mismatched_evidence(self):
        row = _window(12)
        drawing, = row["reference"]["files"]
        for change in (dict(invitation="other"), dict(lot="02"), dict(kind="boq"),
                       dict(id="plan-4"), dict(status="public")):
            with self.subTest(change=change):
                other = dict(drawing, **change)
                row["collector"].update(invitations=["L9", "other"], files=[other])
                files = _result(row)["files"]
                self.assertEqual(files, dict(reference=[drawing], collector=[other], matched=[],
                                             missing=[drawing], collector_only=[other]))

    def test_neither_another_lot_nor_a_different_period_or_source_can_cover_a_boq(self):
        row = _window()
        invitation = "38/Civil/D3/2026-27"
        first = dict(invitation=invitation, lot="01", id="अनुलग्नक १.pdf", kind="boq", status="public")
        second = dict(first, lot="02")
        row["reference"].update(invitations=[dict(id=invitation, lots=["01", "02"])], files=[first, second])
        row["collector"].update(invitations=[invitation], files=[first])
        other = dict(deepcopy(row), source="other")
        other["collector"]["files"].append(second)
        later = dict(other, source=row["source"], start="2026-11-08", end="2026-11-30")
        one, two, three = baseline(dict(documents=[row, other, later]))["windows"]
        self.assertEqual(one["files"]["matched"], [first])
        self.assertEqual(one["files"]["missing"], [second])
        for result in (two, three):
            self.assertEqual(result["files"]["matched"], [first, second])
        later["start"] = row["end"]
        with self.assertRaises(ValueError):
            baseline(dict(documents=[row, later]))

    def test_unknown_and_checked_empty_files(self):
        for side in ("reference", "collector"):
            row = _window(12)
            absent = _result(dict(row, **{side: None}))
            row[side]["files"] = None
            unknown = _result(row)
            self.assertEqual(unknown["matched"], ["L9"])
            self.assertEqual(unknown["files"], absent["files"])
            for key in (side, "matched", "missing", "collector_only"):
                self.assertIsNone(unknown["files"][key])
            row[side]["files"] = []
            checked = _result(row)["files"]
            self.assertEqual(checked[side], [])
            self.assertEqual(checked["matched"], [])
            if side == "collector":
                self.assertEqual(checked["missing"], row["reference"]["files"])
            else:
                self.assertEqual(checked["collector_only"], row["collector"]["files"])
        row["reference"].update(invitations=[], files=[])
        self.assertIsNone(_result(row)["files"]["reference"])
        row["reference"]["zero_confirmed"] = True
        self.assertEqual(_result(row)["files"]["reference"], [])

    def test_invalid_or_ambiguous_file_evidence(self):
        for side in ("reference", "collector"):
            row = _window(12)
            snapshot = row[side]
            item, = snapshot["files"]
            for invalid in (
                {}, False, [None], [dict(id="A")], [item, dict(item, status="public")],
                [item, dict(item, kind="boq")],
                *([dict(item, **change)] for change in (
                    dict(invitation="other"), dict(id="../plan"), dict(id="folder/plan"),
                    dict(id="plan?token=example"), dict(id=" A"), dict(id=""), dict(id=[]),
                    dict(lot=""), dict(lot=None), dict(status="protected"), dict(status=False),
                    dict(kind=""), dict(kind="Drawing"), dict(url="private"), dict(content=b"data"))),
            ):
                with self.subTest(side=side, invalid=invalid), self.assertRaises(ValueError):
                    _result(dict(row, **{side: dict(snapshot, files=invalid)}))
            del snapshot["files"]
            with self.assertRaises(ValueError):
                _result(row)

    def test_check_parent_lot_and_independent_citations(self):
        row = _window()
        reference = row["reference"]
        for invalid in (
            dict(reference, invitations=[dict(id="P3", lots=["01"])]),
            dict(reference, origin="collector"), dict(reference, citation=row["collector"]["citation"]),
            dict(reference, citation="https://private.invalid"), dict(reference, citation="Bearer example"),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _result(dict(row, reference=invalid))
        later = _window(12)
        later["collector"]["citation"] = reference["citation"]
        for panel in (dict(documents=[]), dict(documents=[row], windows=[]), dict(documents=[row, later])):
            with self.assertRaises(ValueError):
                baseline(panel)
