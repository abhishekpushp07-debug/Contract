"""Independent observations for the offline source profile evaluator."""

from copy import deepcopy
import json
import unittest

from sources.onboarding import evaluate


def route(**changes):
    base = dict(buyer="transport", source_id="main", tenant="division",
                selector="section-a", url="https://agency.example/bids")
    return dict(base, **changes)


def panel(*entries):
    candidates, links = [], []
    for page, entry in enumerate(entries, 1):
        candidates.append(dict(entry, display_name="Tenders"))
        citation = dict(kind="official", observed_at="2025-09-02T10:00:00Z",
                        source="Transport directory", page=page)
        links.append(dict(entry, evidence=citation))
    return dict(candidates=candidates, links=links)


class OnboardingTests(unittest.TestCase):
    def test_identity_survives_rename_and_relocation(self):
        data = panel(route())
        first, = evaluate(data)["profiles"]
        self.assertEqual(first["source_key"],
                         "src-e268a0c538e2a9ae570e6c4df25a11375c4336ab0d72dbc7527a0db8df83f0a3")
        data["candidates"][0]["display_name"] = "निविदाएँ"
        renamed, = evaluate(data)["profiles"]
        self.assertEqual(renamed, dict(first, display_name="निविदाएँ"))
        moved = panel(route(url="https://other.example/", selector="other-board"))
        self.assertEqual(evaluate(moved)["profiles"][0]["source_key"], first["source_key"])

    def test_distinct_register_ids_have_distinct_keys(self):
        entries = [route(), route(buyer="other"), route(source_id="other"), route(tenant="other"),
                   route(buyer="a:b", source_id="c"), route(buyer="a", source_id="b:c")]
        keys = {evaluate(panel(entry))["profiles"][0]["source_key"] for entry in entries}
        self.assertEqual(len(keys), len(entries))

    def test_shared_page_keeps_each_tenant_and_its_citation_separate(self):
        data = panel(route(), route(selector="section-b", tenant="works"))
        data["links"].reverse()
        saved = deepcopy(data)
        result = evaluate(data)
        self.assertEqual(result, evaluate(json.loads(json.dumps(saved))))
        self.assertEqual(result["rejected"], [])
        self.assertFalse(result["fetch_allowed"] or result["onboarded"])
        a, b = result["profiles"]
        self.assertNotEqual(a["source_key"], b["source_key"])
        for profile, page in ((a, 1), (b, 2)):
            self.assertEqual(profile, dict(data["candidates"][page - 1], active=False, mode="shadow",
                                           evidence=data["links"][2 - page]["evidence"],
                                           source_key=profile["source_key"]))
        a["evidence"].clear()
        self.assertEqual(data, saved)
        self.assertEqual(b["evidence"]["page"], 2)
        data["links"].pop()
        self.assertEqual(evaluate(data)["profiles"], [b])

    def test_identical_names_and_selectors_cannot_verify_a_clone(self):
        data = panel(route(url="https://agency.example.other.example/bids"), route())
        for kind in ("third_party", "licensed"):
            data["links"][0]["evidence"]["kind"] = kind
            result = evaluate(data)
            selected, = result["profiles"]
            self.assertEqual(selected["url"], route()["url"])
            self.assertEqual(selected["evidence"], data["links"][1]["evidence"])
            self.assertEqual(result["rejected"], [
                dict(data["candidates"][0], reason="official_link_required")])
            data["candidates"].reverse()
            self.assertEqual(evaluate(data), result)
            data["candidates"].reverse()

    def test_an_official_link_must_match_every_scope_field(self):
        data = panel(route())
        for field in route():
            with self.subTest(field=field):
                changed = deepcopy(data)
                changed["links"][0][field] += "-other"
                self.assertEqual(evaluate(changed)["profiles"], [])
        data["links"].clear()
        self.assertEqual(evaluate(data)["profiles"], [])

    def test_ambiguous_entries_are_never_resolved_by_order(self):
        for other in (route(), route(tenant="other"),
                      route(tenant="other", url="https://AGENCY.example/%62ids"),
                      route(url="https://new.example/"), route(selector="another")):
            with self.subTest(other=other), self.assertRaises(ValueError):
                evaluate(panel(route(), other))

    def test_reject_invalid_observations_and_self_approval(self):
        for section, changes in (
            ("candidates", dict(active=True)), ("candidates", dict(source_key="forged")),
            ("candidates", dict(verified=True)), ("candidates", dict(selector=" ")),
            ("candidates", dict(url="https://agency.example/bids?token=secret")),
            ("links", dict(url="https://user:pass@agency.example/")),
            ("links", dict(tenant=None)), ("links", dict(evidence={})),
            ("evidence", dict(kind="self")), ("evidence", dict(source="")),
            ("evidence", dict(observed_at="2026-02-30T00:00:00Z")),
            ("evidence", dict(observed_at="2026-05-01")),
        ):
            data = panel(route())
            target = data["links"][0]["evidence"] if section == "evidence" else data[section][0]
            target.update(changes)
            with self.subTest(section=section, changes=changes), self.assertRaises(ValueError):
                evaluate(data)
        with self.assertRaises(ValueError):
            evaluate(dict(panel(route()), fetch_allowed=True))
