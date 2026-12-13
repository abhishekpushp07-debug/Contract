"""Keep all source observations in C092 development days and allow delayed follow-up."""
import unittest

from freshness import replay
from freshness.examples import at, event, health, intent, log, panel
from sampling import draw, freeze
from sampling.design import digest

PREV, DAY, NEXT = "2026-06-02", "2026-06-03", "2026-06-04"
OUTSIDE = "Source observation outside selected development days"


def selected(request, reserved, days=(DAY,)):
    """Select the nominated days and hold back or omit every other day for this source."""
    v = request["visibility"]
    design = v["frame"]["design"]
    hidden = 30 - len(days) if reserved else 0
    design["allocation"][0].update(heavy_days=list(days), heavy=dict(sample=len(days), reserve=0),
                                   ordinary=dict(sample=hidden, reserve=hidden))
    v["frame"] = freeze(design, v["seed"])
    request["stage_timestamps"]["visibility_sha256"] = digest(v)
    return request


class DevelopmentDays(unittest.TestCase):
    def test_neighbouring_observations_never_enter_a_bound(self):
        before, after = at("18:29", PREV), at("18:30", DAY)
        for reserved in (False, True):
            for when, result in [(before, "absent"), (before, "unavailable"), (before, "transition"),
                                 (after, "present"), (after, "unavailable")]:
                with self.subTest(reserved=reserved, when=when, result=result):
                    e = event(sid="estuary", date=DAY)
                    extra = dict(at=when, result=result, reference="Other")
                    e["probes"].insert(0 if when == before else 2, extra)
                    request = selected(panel([e], [log(e, at("10:20", DAY))]), reserved)
                    v = request["visibility"]
                    manifest = draw(v["frame"], v["seed"])
                    self.assertEqual(manifest["selected_ids"], ["estuary@" + DAY])
                    self.assertEqual(manifest["holdout"]["count"], 29 if reserved else 0)
                    with self.assertRaisesRegex(ValueError, OUTSIDE):
                        replay(request)

    def test_late_absence_and_ist_boundary(self):
        e = event(sid="estuary", date=DAY)
        e["probes"][0]["at"] = at("18:25", PREV)
        def request(days):
            return selected(panel([e], [log(e, at("10:20", DAY))]), True, days)
        with self.assertRaisesRegex(ValueError, OUTSIDE):
            replay(request([DAY]))
        # The same pair is legitimate when both days were selected.
        row = replay(request([PREV, DAY]))["events"][0]
        self.assertEqual(row["visibility_to_publication"]["maximum_seconds"], 57300)
        e["probes"][0]["at"] = at("18:30", PREV)  # Midnight on the selected IST date.
        row = replay(request([DAY]))["events"][0]
        self.assertEqual(row["visibility_to_publication"]["maximum_seconds"], 57000)

    def test_issuer_and_refresh_are_source_observations(self):
        for reserved in (False, True):
            for attrs in (dict(date=PREV), dict(at=at("18:29", PREV))):
                e = event(date=DAY)
                e["publisher"] = dict(attrs, reference="OldIssue")
                with self.assertRaisesRegex(ValueError, OUTSIDE):
                    replay(selected(panel([e], []), reserved))
            request = panel([event(date=DAY)], [])
            update = dict(reference="Tick", at=at("18:31", DAY))
            request["visibility"]["refresh"] = [dict(source="canal", stated_seconds=300,
                                                      reference="Terms", updates=[update])]
            with self.assertRaisesRegex(ValueError, OUTSIDE):
                replay(selected(request, reserved))

    def test_unselected_telemetry_and_revision_inputs(self):
        for reserved in (False, True):
            e = event(date=DAY)
            data = health()
            data["jobs"][0]["attempted_at"] = at("18:25", PREV)
            data["jobs"][1]["attempted_at"] = at("10:00", DAY)
            with self.assertRaisesRegex(ValueError, OUTSIDE):
                replay(selected(panel([e], [], health=[data]), reserved))
            dispatch = intent(e, at("10:20", DAY), at("10:23", DAY))
            dispatch["updates"] = [dict(tender=e["tender"], lot=e["lot"], version=3,
                                        at=at("01:00", NEXT), evidence="Revision3")]
            with self.assertRaisesRegex(ValueError, OUTSIDE):
                replay(selected(panel([e], [], dispatch=[dispatch]), reserved))

    def test_unselected_response_and_later_processing(self):
        e = event(date=DAY)
        data = health()
        data["jobs"] = data["jobs"][:1]
        response = dict(observed_at=at("18:29", DAY), fetched_at=at("18:29", DAY),
                        processed_at=at("18:33", DAY), sha256="ef" * 32, result="parsed", rows=1)
        data["jobs"][0].update(attempted_at=at("18:28", DAY), status=200,
                                response=response, indexed_at=at("18:39", DAY))
        replay(selected(panel([e], [], health=[data]), True))
        for field, when in (("observed_at", at("18:29", PREV)), ("fetched_at", at("18:31", DAY))):
            original = response[field]
            response[field] = when
            with self.assertRaisesRegex(ValueError, OUTSIDE):
                replay(selected(panel([e], [], health=[data]), True))
            response[field] = original

    def test_worker_and_alerts_can_cross_midnight(self):
        e = event(date=DAY)
        e["probes"] = [dict(result="transition", reference="Signal", at=at("18:25", DAY))]
        worker = log(e, at("18:33", DAY), fetched_at=at("18:31", DAY), indexed_at=at("18:32", DAY))
        dispatch = intent(e, at("18:34", DAY), at("18:35", DAY), at("18:40", DAY))
        for reserved in (True, False):
            report = replay(selected(panel([e], [worker], dispatch=[dispatch]), reserved))
            row = report["events"][0]
            self.assertEqual(row["visibility_to_publication"]["maximum_seconds"], 480)
            self.assertEqual(row["channels"]["email"]["acceptance_to_delivery_seconds"], 300)
            self.assertEqual(row["channels"]["email"]["visibility_to_delivery"]["minimum_seconds"], 900)
