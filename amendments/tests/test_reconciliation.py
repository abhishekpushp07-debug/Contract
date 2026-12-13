"""Clock and evidence invariants for coalesced observations."""
import itertools
import unittest

from adapter import replay
from sources.onboarding import evaluate
from amendments import discover_amendments
from amendments.fixtures import NOW, PREVIOUS, row, stream

EARLY = "2026-04-07T10:00:00Z"
LATE = "2026-04-07T11:20:00Z"
PUBLISHED = "2026-04-06T10:30:00Z"
VISIBLE = "2026-04-07T09:58:00Z"


def notice(**kwargs):
    return row("NIT-008", "CR-4", **dict(dict(published=PUBLISHED, visible=VISIBLE), **kwargs))


def reference(scan, position=0, phase="current"):
    return replay(scan[phase][0])["observations"][position]["reference"]


def run(scans, **kw):
    return discover_amendments(dict(as_of=NOW, scans=scans, **kw))


def link(a, b):
    return dict(primary=a, secondary=b, citation="Bulletin 43, issue 8")


def secondary_board(batch):
    # This publisher runs two different registers on a shared host.
    scan = stream("corrections", [batch], at=LATE)
    page, = scan["current"]
    for obj in [page["request"], *page["identity"]["candidates"], *page["identity"]["links"]]:
        obj["source_id"] = "bulletin"
    page["capture"]["source_key"] = evaluate(page["identity"])["profiles"][0]["source_key"]
    return scan


class ReconciliationTests(unittest.TestCase):
    def test_syndication_discovery_and_backfill_are_independent_of_primary(self):
        for kind in ("archive", "corrections"):
            early = stream(kind, [[notice()]], at=EARLY, portal="district")
            late = stream(kind, [[notice()]], at=LATE, portal="board")
            a, b = reference(early), reference(late)
            for scans in itertools.permutations((early, late)):
                for primary, secondary in ((a, b), (b, a)):
                    result = run(list(scans), syndications=[link(primary, secondary)])
                    candidate, = result["candidates"]
                    self.assertEqual([primary, secondary], candidate["observations"])
                    self.assertEqual(primary, candidate["syndication"]["primary"])
                    self.assertEqual(a, candidate["discovery_reference"])
                    self.assertEqual(a, candidate["changes"][0]["current"])
                    self.assertEqual(EARLY, candidate["first_seen"])
                    self.assertEqual(EARLY, candidate["discovered_at"])
                    self.assertEqual(120, candidate["lag_seconds"])
                    self.assertEqual(84600, candidate["age_seconds"])
                    self.assertEqual("archive" if kind == "archive" else "observed", candidate["discovery"])

    def test_unknown_earliest_visibility_stays_unknown(self):
        early = stream("archive", [[notice(visible="")]], at=EARLY, portal="district")
        late = stream("archive", [[notice()]], at=LATE, portal="board")
        result = run([late, early], syndications=[link(reference(late), reference(early))])
        self.assertIsNone(result["candidates"][0]["lag_seconds"])
        self.assertIsNone(result["candidates"][0]["visible_at"])

    def test_different_manifest_coordinates_are_preserved(self):
        early = stream("corrections", [[notice(documents=[])]], at=EARLY)
        late = stream("corrections", [[row("X-2", "Other", documents=["BOQ"]),
                                        notice(documents=[])]], at=LATE, portal="district")
        refs = reference(early), reference(late, 1)
        d = run([early, late], syndications=[link(*refs)])
        candidate, = [c for c in d["candidates"] if c["identity"]["native"] == "CR-4"]
        self.assertEqual(list(refs), candidate["observations"])
        self.assertEqual([2, 3], [s["current"]["pages"][0]["rows"][-1]["manifest"]["cell"]["row"]
                                 for s in d["checks"]])

    def test_matching_links_can_move_but_different_content_is_rejected(self):
        early = stream("corrections", [[notice(documents=["NIT", "BOQ"])]], at=EARLY)
        late = secondary_board([row("X-2", "Other", documents=["X"]), notice(documents=["BOQ", "NIT"])])
        d = run([early, late], syndications=[link(reference(early), reference(late, 1))])
        self.assertEqual(2, len(d["candidates"]))
        self.assertEqual([2, 5], [next(e["ordinal"] for e in s["current"]["pages"][0]["rows"][-1]
                                        ["manifest"]["entries"] if e["name"] == "NIT")
                                 for s in d["checks"]])
        for alternative in (notice(documents=[]), notice(documents=["NIT", "BOQ"], extent="partial"),
                            notice(documents=["NIT", "SBD"]), notice()):
            mismatch = secondary_board([alternative])
            with self.assertRaisesRegex(ValueError, "syndication"):
                run([early, mismatch], syndications=[link(reference(early), reference(mismatch))])
        different_host = stream("corrections", [[notice(documents=["NIT", "BOQ"])]], portal="district")
        with self.assertRaisesRegex(ValueError, "syndication"):
            run([early, different_host], syndications=[link(reference(early), reference(different_host))])

    def test_daily_and_archive_clocks_stay_on_discovery_capture(self):
        for first, classification in (("archive", "late_backfill"), ("corrections", "observed")):
            item = notice(published="2026-04-06T09:30:00Z")
            other = "corrections" if first == "archive" else "archive"
            a = stream(first, [[item]], at=EARLY)
            b = stream(other, [[item]], at=LATE)
            for scans in ([a, b], [b, a]):
                result = run(scans)
                candidate, = result["candidates"]
                self.assertEqual(reference(a), candidate["discovery_reference"])
                self.assertEqual(classification, candidate["discovery"])
                self.assertEqual(120, candidate["lag_seconds"])
                self.assertEqual([], result["reconciliation"])

    def test_current_evidence_distinct_from_prior_and_unchanged_daily_copy(self):
        original = notice(visible="2026-04-07T09:01:00Z")
        daily = stream("corrections", [[original]], [[original]], at=EARLY)
        archive = stream("archive", [[notice(body="New condition")]], at=LATE)
        for scans in ([daily, archive], [archive, daily]):
            d = run(scans)
            candidate, = d["candidates"]
            self.assertEqual(PREVIOUS, candidate["first_seen"])
            self.assertEqual(reference(daily, phase="previous"), candidate["first_seen_reference"])
            self.assertEqual(reference(archive), candidate["discovery_reference"])
            self.assertEqual(LATE, candidate["discovered_at"])
            self.assertEqual(4920, candidate["lag_seconds"])
            self.assertEqual("archive", candidate["discovery"])
            self.assertEqual("body_hash", candidate["trigger"])
            self.assertEqual("inconsistent_sources", d["warnings"][0]["reason"])

    def test_notice_copy_cannot_hide_missing_daily_entry(self):
        archive = stream("archive", [[notice()]], at=LATE)
        notices = stream("notices", [[notice()]], at=EARLY)
        daily = stream("corrections", [[]], at=LATE)
        gap, = run([notices, archive, daily])["reconciliation"]
        self.assertEqual("missing_from_daily", gap["reason"])
        self.assertEqual(reference(archive), gap["reference"])
        self.assertEqual([], run([notices, archive])["reconciliation"])
