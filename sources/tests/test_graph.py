"""Exercise graph semantics with inputs independent of the case fixtures."""

from copy import deepcopy
import json
import unittest

from sources import evaluate


def edge(key, role="notice", *, kind="official", page=None, **values):
    citation = dict(kind=kind, observed_at="2026-08-06T04:30:00Z", source="Order 03")
    if page is not None:
        citation["page"] = page
    row = dict(id=key, role=role, buyer="water", publisher="city",
               url="https://city.example/" + key, evidence=citation)
    row.update(values)
    return row


def panel(*edges):
    return dict(buyers=["water", "power"], editions=[dict(id="one", edges=list(edges))])


def request():
    data = panel(edge("board", invitation="N1"),
                 edge("bids", "submission", publisher="state", page=5,
                      relation="instructions_for", related_to="board"),
                 edge("updates", "amendment"), edge("result", "award"))
    data["notices"] = [dict(id="N1", buyer="water", notice="board",
                            submission="bids", amendment="updates")]
    return data


class TraceTests(unittest.TestCase):
    def test_ordered_steps_are_cited_independent_of_storage_order(self):
        data = request()
        data["editions"][0]["edges"].reverse()
        saved = deepcopy(data)
        report = evaluate(data)
        self.assertEqual(data, saved)
        self.assertEqual(json.loads(json.dumps(report)), evaluate(saved))
        trace, = report["traces"]
        self.assertTrue(report["complete"] and trace["complete"])
        self.assertEqual([step["channel"] for step in trace["steps"]], ["board", "bids", "updates"])
        self.assertEqual(trace["steps"][1]["publisher"], "state")
        self.assertEqual(trace["steps"][1]["evidence"]["page"], 5)
        report["edges"][0]["evidence"].clear()
        report["history"][0]["added"].clear()
        report["traces"][0]["steps"][1]["evidence"].clear()
        self.assertEqual(data, saved)

    def test_missing_amendment_has_no_fallback_to_awards_or_another_buyer(self):
        for replacement in (None, edge("updates", "award"),
                            edge("updates", "amendment", buyer="power"),
                            edge("updates", "amendment", kind="third_party"),
                            edge("updates", "amendment", invitation="N2")):
            data = request()
            edges = data["editions"][0]["edges"]
            edges.pop(2)
            if replacement:
                edges.append(replacement)
            with self.subTest(replacement=replacement):
                report = evaluate(data)
                self.assertFalse(report["complete"])
                trace, = report["traces"]
                self.assertFalse(trace["complete"])
                self.assertEqual(trace["missing"], ["amendment"])
                self.assertEqual([s["channel"] for s in trace["steps"]], ["board", "bids"])

    def test_submission_needs_instructions_for_this_notice(self):
        for route in (edge("bids", "submission"),
                      edge("bids", "submission", page=1, relation="instructions_for",
                           related_to="other")):
            data = request()
            edges = data["editions"][0]["edges"]
            edges[1] = route
            edges.append(edge("other"))
            self.assertEqual(evaluate(data)["traces"][0]["missing"], ["submission"])

    def test_demotion_preserves_both_evidence_and_the_previous_read(self):
        data = request()
        previous = evaluate(data)
        data["editions"].append(dict(id="two", previous="one", demote=["updates"]))
        current = evaluate(data)
        self.assertEqual(evaluate(data, revision="one"), previous)
        self.assertEqual(current["history"][-1]["demoted"], ["updates"])
        self.assertEqual(current["traces"][0]["missing"], ["amendment"])
        self.assertEqual(current["candidates"][0]["reason"], "returned_to_discovery")
        self.assertEqual(current["edges"][2]["status"], "discovery")
        self.assertEqual(current["edges"][2]["evidence"], previous["edges"][2]["evidence"])


class DiscoveryTests(unittest.TestCase):
    def test_sightings_collapse_only_within_the_same_scope(self):
        def tip(key, tenant, when):
            return edge(key, kind="third_party", tenant=tenant, review_on=when,
                        url="https://service.example/open", adapter="shared")

        data = panel(tip("a", "one", "2026-08-07"), tip("b", "two", "2026-08-07"),
                     tip("c", "one", "2026-08-06"), edge("x", "archive", buyer="power"))
        data["editions"].append(dict(id="two", previous="one", edges=[
            edge("confirmed", url="https://service.example/open", tenant="one")]))
        old, new = evaluate(data, "one"), evaluate(data)
        self.assertEqual(old["orphans"], ["water", "power"])
        self.assertEqual(old["adapters"], [dict(family="shared", channels=["a", "b", "c"])])
        self.assertEqual([(c["channels"], c["due"]) for c in old["candidates"]],
                         [(["a", "c"], True), (["b"], False)])
        self.assertEqual(new["candidates"], [old["candidates"][1]])
        self.assertEqual(new["orphans"], ["power"])
        self.assertEqual(new["edges"][:4], old["edges"])
        self.assertFalse(new["onboarded"] or new["fetch_allowed"])

    def test_roles_and_links_are_not_interchangeable(self):
        origin = edge("board", invitation="N1")
        mirror = edge("copy", "mirror", invitation="N1", relation="mirror_of", related_to="board")
        self.assertEqual(evaluate(panel(origin, mirror))["edges"][1]["related_to"], "board")
        for bad in (dict(mirror, invitation="N2"), dict(mirror, buyer="power"),
                    dict(mirror, related_to="copy"), dict(mirror, related_to="unknown"),
                    dict(mirror, relation="archive_of"), edge("board"), edge("file", "attachment"),
                    edge("route", "submission", relation="instructions_for", related_to="board"),
                    edge("a", "archive", related_to="board"),
                    edge("a", "notice", relation="redirects_from", related_to="board"),
                    edge("b", "syndication", contract_id="1"), edge("c", "export"),
                    edge("d", kind="licensed"), edge("e", "syndication", kind="licensed")):
            with self.subTest(edge=bad), self.assertRaises(ValueError):
                evaluate(panel(origin, bad))

    def test_only_verified_predecessors_can_support_a_move(self):
        new = edge("new", relation="migrates_from", related_to="old")
        for old in (edge("old", kind="third_party"), edge("old", buyer="power"), edge("other")):
            data = panel(old)
            data["editions"].append(dict(id="two", previous="one", edges=[new]))
            with self.subTest(old=old), self.assertRaises(ValueError):
                evaluate(data, "one")

    def test_no_forks_reuse_or_missing_edition(self):
        for edition in (dict(id="two"), dict(id="one", previous="one"),
                        dict(id="two", previous="zero"), dict(id="two", previous="one",
                                                              edges=[edge("board")]),
                        dict(id="two", previous="one", demote=["unknown"])):
            data = request()
            data["editions"].append(edition)
            with self.subTest(edition=edition), self.assertRaises(ValueError):
                evaluate(data, "one")
        with self.assertRaises(ValueError):
            evaluate(request(), revision="absent")

    def test_malformed_and_unsupported_claims_are_rejected(self):
        citation = edge("a")["evidence"]
        for changes in (dict(onboarded=True), dict(publish=True), dict(status="verified"),
                        dict(fetch_allowed=True), dict(buyer="unknown"), dict(adapter=[]),
                        dict(role=" "), dict(evidence=None), dict(evidence={}),
                        dict(evidence=dict(citation, kind="self")),
                        dict(evidence=dict(citation, source=" ")),
                        dict(evidence=dict(citation, page=True)),
                        dict(evidence=dict(citation, observed_at="2026-08-06")),
                        dict(evidence=dict(citation, observed_at="2026-02-30T12:00:00Z"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                evaluate(panel(dict(edge("a"), **changes)))

    def test_reject_credentials_and_unsafe_url_forms_in_all_url_fields(self):
        for url in ("https://name:secret@city.example/t", "https://name@city.example/t",
                    "http://city.example", "https://city.example/?token=secret",
                    "https://city.example/#secret", "https://city.example:443/",
                    "https://city.example/\n", "https://city..example/", "https:///t",
                    "https://city.example/%2e%2e/", "https://city.example/x%3Fsecret",
                    "https://city.example/%zz", "https://city.example/\\other"):
            for field in ("url", "landing"):
                with self.subTest(field=field, url=url), self.assertRaises(ValueError):
                    evaluate(panel(edge("a", **{field: url})))
            with self.assertRaises(ValueError):
                evaluate(panel(edge("a", evidence=dict(edge("a")["evidence"], source=url))))
