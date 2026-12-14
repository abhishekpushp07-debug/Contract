"""R30 group 3 (accessible design): A, B and A-prime runs on glass contrast, layout, keyboard and wrapping."""
import unittest

from v3.r30 import design as D
from v3.r30 import fixtures as F
from v3.r30.core import digest

LONG = F.LONG_DEPARTMENT


class TestR30_11(unittest.TestCase):
    """R30.11 Maroon labels stay legible on pale teal glass, even beneath the brightest highlight."""

    def test_a_original(self):
        glass = D.read_glass()
        self.assertEqual(glass["linear"][-1], (1.0, (201, 239, 235)))  # darkest teal stop #c9efeb
        report = D.contrast_report(F.glass_labels(), glass)
        self.assertEqual([(r["id"], r["min_ratio"], r["at"]) for r in report["rows"]],
                         [("more-filters", 12.49, (100.0, 31.0)), ("show-results", 12.49, (89.0, 31.0)),
                          ("filters-toggle", 12.49, (44.0, 31.0))])
        self.assertTrue(report["passed"])

    def test_b_changed(self):
        labels, glass = F.glass_labels(), D.read_glass()
        before = D.contrast_report(labels, glass)
        target = D.smallest(labels)
        self.assertEqual(target, "more-filters")
        after = D.contrast_report(labels, glass, highlight_under=target)
        self.assertEqual(after["rows"][0], {"id": "more-filters", "min_ratio": 13.24, "at": (100.0, 31.0),
                                            "threshold": 4.5, "ok": True})
        self.assertEqual(after["rows"][1:], before["rows"][1:])  # other labels keep their own highlight
        # The guard is the threshold: a pale label on the same glass is refused.
        pale = dict(labels[0], color="#a45f70")
        self.assertFalse(D.contrast_report([pale], glass, highlight_under=target)["passed"])

    def test_a_replay(self):
        first = D.contrast_report(F.glass_labels(), D.read_glass())
        D.contrast_report(F.glass_labels(), D.read_glass(), "more-filters")
        self.assertEqual(digest(D.contrast_report(F.glass_labels(), D.read_glass())), digest(first))


class TestR30_12(unittest.TestCase):
    """R30.12 At 320 and 390 px every filter opens without overlapping adjacent controls."""

    def test_a_original(self):
        for width in (320, 390):
            report = D.overlap_report(F.filter_boxes(width), width)
            self.assertEqual((report["controls"], report["problems"]), (8, []))

    def test_b_changed(self):
        for width in (320, 390):
            trigger = D.truncation_safe(F.department_trigger(width, LONG))
            self.assertEqual((trigger["height"], trigger["problems"]), (44, []))
            self.assertTrue(D.overlap_report(F.filter_boxes(width), width)["ok"])
        # Guard: a label that grows the trigger without reflow is refused with the pair named.
        spilled = D.overlap_report(F.filter_boxes(320, spill=True), 320)
        self.assertEqual(spilled["problems"], ["overlap:department/amended"])
        self.assertEqual(F.filter_boxes(320, spill=True)[:5], F.filter_boxes(320)[:5])  # controls above unchanged
        hidden = dict(F.department_trigger(320, LONG), title="All departments")
        self.assertEqual(D.truncation_safe(hidden)["problems"], ["full_name_hidden"])

    def test_a_replay(self):
        first = D.overlap_report(F.filter_boxes(320), 320)
        D.overlap_report(F.filter_boxes(320, spill=True), 320)
        self.assertEqual(digest(D.overlap_report(F.filter_boxes(320), 320)), digest(first))


class TestR30_13(unittest.TestCase):
    """R30.13 Keyboard focus stays visible and the selected tab is exposed to assistive technology."""

    def test_a_original(self):
        trace = D.keyboard_trace(F.tab_steps())
        self.assertEqual((trace["final_selected"], trace["problems"]), (["tab-0"], []))

    def test_b_changed(self):
        trace = D.keyboard_trace(F.tab_steps(activate_next=True))
        self.assertEqual((trace["final_focused"], trace["final_selected"], trace["ok"]), ("tab-1", ["tab-1"], True))
        stale = F.tab_steps(activate_next=True)
        stale[-1]["selected"] = ["tab-0"]  # focus moved but aria-selected did not
        self.assertEqual(D.keyboard_trace(stale)["problems"], ["selection_not_announced"])
        self.assertEqual(F.tab_steps(activate_next=True)[0], F.tab_steps()[0])  # first step unchanged

    def test_a_replay(self):
        first = D.keyboard_trace(F.tab_steps())
        self.assertEqual(digest(D.keyboard_trace(F.tab_steps())), digest(first))


class TestR30_14(unittest.TestCase):
    """R30.14 With reduced motion and 200 % text every control stays readable and usable."""

    def test_a_original(self):
        result = D.readability(F.readable_state())
        self.assertEqual((result["text_scale"], result["problems"]), (1.0, []))

    def test_b_changed(self):
        result = D.readability(F.readable_state(reduced=True, scale=2.0))
        self.assertEqual((result["text_scale"], result["problems"], result["ok"]), (2.0, [], True))
        ignored = F.readable_state(scale=2.0)
        ignored["reduced_motion"] = True  # the preference is set but the element still animates
        self.assertEqual(D.readability(ignored)["problems"], ["animates:load-more"])
        self.assertEqual(F.readable_state(reduced=True, scale=2.0)["elements"][0],
                         F.readable_state()["elements"][0])

    def test_a_replay(self):
        first = D.readability(F.readable_state())
        self.assertEqual(digest(D.readability(F.readable_state())), digest(first))


class TestR30_15(unittest.TestCase):
    """R30.15 A Hindi title, a rupee amount and a long reference wrap without losing characters."""

    def test_a_original(self):
        self.assertEqual(D.wrap_check(F.card_fields())["problems"], [])

    def test_b_changed(self):
        fields = F.card_fields(combined=True)
        result = D.wrap_check(fields)
        self.assertEqual((result["fields"], result["problems"]), (["title", "reference", "estimate", "buyer"], []))
        self.assertEqual(fields[2]["visible"], "₹13,61,62,606")
        self.assertEqual(fields[3], F.card_fields()[3])  # buyer field unchanged
        clamped = F.card_fields(combined=True)
        clamped[0].update(visible="बाबा कारू खिरहर संग्रहालय भवन का", scroll_height=88)
        self.assertEqual(D.wrap_check(clamped)["problems"], ["characters_lost:title", "clipped:title"])

    def test_a_replay(self):
        first = D.wrap_check(F.card_fields())
        self.assertEqual(digest(D.wrap_check(F.card_fields())), digest(first))


class TestGroupR30_3(unittest.TestCase):
    """R30-3 A selected tab remains identifiable without colour or animation."""

    def scenario(self):
        cues = D.tab_cues(*F.tab_styles(reduced=True))
        trace = D.keyboard_trace(F.tab_steps(activate_next=True))
        motion = D.readability(F.readable_state(reduced=True, scale=2.0))
        return {"cues": cues, "trace": trace["final_selected"], "motion": motion["ok"]}

    def test_group(self):
        first = self.scenario()
        self.assertEqual(first["cues"], {"cues": ["weight", "indicator_shape"], "aria": True, "ok": True})
        self.assertEqual((first["trace"], first["motion"]), (["tab-1"], True))
        self.assertEqual(digest(self.scenario()), digest(first))


if __name__ == "__main__":
    unittest.main()
