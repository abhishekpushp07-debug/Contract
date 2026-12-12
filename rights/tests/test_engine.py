"""Exercise the public evaluator with new panels, independent of case fixtures."""

from copy import deepcopy
import json
import unittest

from rights import evaluate


SITE = "https://district.test"
START = "2028-02-01T00:00:00Z"
CAPTURE = "2028-02-28T12:00:00Z"
NOW = "2028-03-02T12:00:00Z"
END = "2028-04-01T00:00:00Z"


def panel(action="link", **limits):
    rule = {"id": "a", "action": action, "owner": "District", "class": "map", "path": "/bids/",
            "effect": "allow", "start": START, "end": END, **limits}
    item = {"id": "map", "owner": "District", "url": SITE + "/bids/42", "class": "map"}
    query = dict(id="check", resource="map", action=action, at=NOW)
    snapshot = dict(id="initial", origin=SITE, url=SITE + "/terms", observed_at=START,
                    evidence="Bulletin 83", rules=[rule])
    return dict(snapshots=[snapshot], resources=[item], requests=[query])


def copy_panel():
    p = panel("mirror")
    p["resources"][0]["copy"] = dict(id="file_1", snapshot="initial", rule="a", captured_at=CAPTURE)
    return p


def revision(p, key, at):
    previous = p["snapshots"][-1]
    new = dict(deepcopy(previous), id=key, previous=previous["id"], observed_at=at)
    p["snapshots"].append(new)
    return new


def decision(p):
    return evaluate(p)["decisions"][0]


class Boundaries(unittest.TestCase):
    def test_bad_paths_rejected_in_all_positions(self):
        for path in ("/bids/../plans", "/bids/.", "/bids/%2E%2e/plans", "/bids/foo%2fbar",
                     "/bids/%255c", "/bids//x", "/bids/;id", "//bids/", "/bids/\\file",
                     "/bids/\t", "/bids/?key=abc", "/bids/#title", "/bids/é", "/bids/*"):
            for field in ("url", "rule", "robots"):
                with self.subTest(path=path, field=field):
                    p = panel()
                    snapshot = p["snapshots"][0]
                    if field == "url":
                        p["resources"][0]["url"] = SITE + path
                    elif field == "rule":
                        snapshot["rules"][0]["path"] = path
                    else:
                        snapshot["robots"] = dict(url=SITE + "/robots.txt", disallow=[path])
                    with self.assertRaises(ValueError):
                        evaluate(p)

    def test_unsupported_urls_rejected(self):
        for url in ("http://district.test", "https://district.test@host.test",
                    SITE + ":443/bids/42", "https://localhost", "https://127.0.0.1",
                    "https://District.test", SITE + ".", "https://a..test"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                p = panel()
                p["resources"][0]["url"] = url
                evaluate(p)

    def test_all_scope_dimensions_are_required(self):
        for field, value in (("url", SITE + "/bids-more/42"), ("url", SITE + "/Bids/42"),
                             ("url", SITE + ".other.test/bids/42"),
                             ("class", "drawing"), ("owner", "Partner")):
            with self.subTest(field=field, value=value):
                p = panel()
                p["resources"][0][field] = value
                result = decision(p)
                self.assertEqual(result["status"], "pending")
                self.assertIsNone(result["manifest"]["official_url"])
        p = panel(path="/bids/42")
        self.assertEqual(decision(p)["status"], "allow")
        p["resources"][0]["url"] += "/copy"
        self.assertEqual(decision(p)["reason"], "no_grant")

    def test_no_public_defaults_or_replay_of_unrelated_grants(self):
        p = panel("metadata")
        p["resources"][0].update(public=True, text="Confidential draft")
        actions = ["retrieve", "link", "mirror", "extract", "display_text", "derivative", "new_use"]
        p["requests"] = [dict(p["requests"][0], action=a, id=a) for a in actions]
        result = evaluate(p)
        self.assertEqual(result["reviews"], actions)
        self.assertEqual(result["decisions"][-1]["reason"], "unsupported")
        self.assertNotIn("Confidential draft", json.dumps(result))
        for d in result["decisions"]:
            self.assertFalse(d["schedule"])
            self.assertIsNone(d["manifest"]["local_url"])
            self.assertIsNone(d["manifest"]["official_url"])

    def test_invalid_or_missing_evidence_fails_entire_panel(self):
        for change in ({"evidence": " "}, {"url": "https://elsewhere.test/terms"},
                       {"observed_at": "2028-01-01"}, {"observed_at": "2028-02-30T00:00:00Z"},
                       {"robots": {"url": "https://elsewhere.test/robots.txt", "disallow": []}},
                       {"allow": True}, {"previous": None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p = panel()
                p["snapshots"][0].update(change)
                evaluate(p)

    def test_broken_links_or_duplicates_fail(self):
        for name in ("snapshots", "resources", "requests"):
            p = panel()
            p[name].append(deepcopy(p[name][0]))
            with self.subTest(name=name), self.assertRaises(ValueError):
                evaluate(p)
        p = panel()
        revision(p, "v2", CAPTURE)["previous"] = "lost"
        with self.assertRaises(ValueError):
            evaluate(p)
        p = panel()
        p["resources"].append(dict(p["resources"][0], id="alias", owner="Other"))
        with self.assertRaises(ValueError):
            evaluate(p)

    def test_conflicting_specific_terms_force_review_in_either_order(self):
        p = panel()
        rules = p["snapshots"][0]["rules"]
        rules.append(dict(rules[0], id="b", path="/bids/42", effect="deny"))
        for _ in range(2):
            d = decision(p)
            self.assertEqual(d["reason"], "conflict")
            self.assertTrue(d["review"])
            self.assertIsNone(d["manifest"]["official_url"])
            rules.reverse()

    def test_future_snapshot_cannot_authorize_past_request(self):
        p = panel()
        p["requests"][0]["at"] = "2028-01-31T23:59:59Z"
        p["snapshots"][0]["rules"][0]["start"] = "2027-01-01T00:00:00Z"
        self.assertEqual(decision(p)["reason"], "no_snapshot")
        p["requests"][0]["at"] = START
        self.assertEqual(decision(p)["status"], "allow")
        new = revision(p, "revision", NOW)
        new["rules"] = []
        p["requests"][0]["at"] = NOW
        self.assertEqual(decision(p)["reason"], "no_grant")

    def test_pure_deterministic_output(self):
        p = copy_panel()
        p["snapshots"][0]["robots"] = dict(url=SITE + "/robots.txt", disallow=["/private"])
        original = deepcopy(p)
        report = evaluate(p)
        self.assertEqual(report, evaluate(json.loads(json.dumps(p))))
        report["snapshots"][0]["robots"]["disallow"].append("/")
        report["resources"][0]["copy"]["id"] = "modified"
        self.assertEqual(p, original)


class Restrictions(unittest.TestCase):
    def test_robots_is_required_and_cannot_supply_a_grant(self):
        for action in ("listing", "detail", "retrieve"):
            p = panel(action)
            snapshot = p["snapshots"][0]
            if action == "listing":
                snapshot["rules"][0]["min_minutes"] = 60
                p["requests"][0]["interval_minutes"] = 60
            self.assertEqual(decision(p)["reason"], "robots_unknown")
            snapshot["robots"] = dict(url=SITE + "/robots.txt", disallow=["/bids/4"])
            self.assertEqual(decision(p)["reason"], "robots_disallow")
            self.assertFalse(decision(p)["schedule"])
            snapshot["robots"]["disallow"] = []
            self.assertTrue(decision(p)["schedule"])
            snapshot["rules"] = []
            self.assertFalse(decision(p)["schedule"])

    def test_overlapping_grants_only_narrow_limits(self):
        p = panel("listing", min_minutes=15)
        snapshot = p["snapshots"][0]
        snapshot["robots"] = dict(url=SITE + "/robots.txt", disallow=[])
        snapshot["rules"].append(dict(snapshot["rules"][0], id="b", path="/", min_minutes=45))
        p["requests"][0]["interval_minutes"] = 44
        self.assertEqual(decision(p)["reason"], "rate_limit")
        p["requests"][0]["interval_minutes"] = 45
        self.assertTrue(decision(p)["schedule"])

    def test_no_missing_or_invalid_limits(self):
        for action, key in (("quote", "max_chars"), ("listing", "min_minutes"), ("retain", "days")):
            for limit in (None, False, True, 1.2, 0, -1, "1"):
                with self.subTest(action=action, limit=limit), self.assertRaises(ValueError):
                    p = panel(action)
                    if limit is not None:
                        p["snapshots"][0]["rules"][0][key] = limit
                    if action == "listing":
                        p["requests"][0]["interval_minutes"] = 50
                    elif action == "retain":
                        p["resources"][0]["captured_at"] = CAPTURE
                    else:
                        p["resources"][0]["text"] = "test"
                    evaluate(p)

    def test_quote_is_exact_attributed_prefix_only(self):
        p = panel("quote", max_chars=20)
        p["resources"][0].update(title="Unapproved title", text="नगर  सभा draft")
        rules = p["snapshots"][0]["rules"]
        rules.append(dict(rules[0], id="b", max_chars=3))
        d = decision(p)
        self.assertEqual(d["display"], dict(text="नगर", attribution=dict(
            url=SITE + "/bids/42", owner="District")))
        self.assertNotIn("draft", json.dumps(evaluate(p)))
        self.assertNotIn("Unapproved title", json.dumps(evaluate(p)))
        self.assertIsNone(d["manifest"]["official_url"])

    def test_renewal_does_not_restart_retention_clock(self):
        p = panel("retain", days=3)
        p["resources"][0]["captured_at"] = CAPTURE
        revision(p, "extended", "2028-02-29T00:00:00Z")["rules"][0]["days"] = 30
        d = decision(p)
        self.assertEqual(d["retain_until"], NOW)
        self.assertEqual(d["reason"], "retention_elapsed")
        p["requests"][0]["at"] = "2028-03-02T11:59:59Z"
        self.assertEqual(decision(p)["status"], "allow")

    def test_retention_clipped_to_grant_and_withdrawal(self):
        p = panel("retain", days=60)
        p["resources"][0]["captured_at"] = CAPTURE
        self.assertEqual(decision(p)["retain_until"], END)
        cutoff = "2028-03-03T08:00:00Z"
        p["snapshots"][0]["rules"][0]["withdrawn_at"] = cutoff
        self.assertEqual(decision(p)["retain_until"], cutoff)
        p["requests"][0]["at"] = cutoff
        self.assertEqual(decision(p)["reason"], "withdrawn")

    def test_receipt_is_bound_to_evidence_and_resource(self):
        for change in ({"snapshot": "missing"}, {"rule": "link"}, {"captured_at": END},
                       {"id": "../path"}, {"captured_at": "2027-01-01T00:00:00Z"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p = copy_panel()
                p["resources"][0]["copy"].update(change)
                evaluate(p)
        p = copy_panel()
        p["resources"][0]["owner"] = "Another owner"
        with self.assertRaises(ValueError):
            evaluate(p)
        self.assertIsNone(decision(panel("mirror"))["manifest"]["local_url"])

    def test_old_copy_cannot_return_after_lapse_with_fresh_terms(self):
        p = copy_panel()
        self.assertEqual(decision(p)["manifest"]["local_url"], "/copies/file_1")
        first = p["snapshots"][0]
        first["rules"][0]["end"] = "2028-03-01T00:00:00Z"
        revision(p, "new", "2028-02-29T00:00:00Z")["rules"][0]["end"] = END
        d = decision(p)
        self.assertEqual(d["reason"], "copy_expired")
        self.assertIsNone(d["manifest"]["local_url"])
        self.assertEqual(d["purge"]["status"], "required")

    def test_explicit_retention_prohibition_or_deadline_vetoes_delivery(self):
        for restriction in (dict(effect="deny"), dict(days=3), dict(days=10, withdrawn_at=NOW)):
            with self.subTest(restriction=restriction):
                p = copy_panel()
                rules = p["snapshots"][0]["rules"]
                rules.append(dict(rules[0], id="store", action="retain", **restriction))
                d = decision(p)
                self.assertEqual(d["reason"], "retention_blocked")
                self.assertEqual(d["status"], "deny")
                self.assertIsNone(d["manifest"]["local_url"])
                self.assertEqual(d["purge"]["status"], "required")

    def test_copy_cannot_resume_after_gap_in_retention_terms(self):
        p = copy_panel()
        rules = p["snapshots"][0]["rules"]
        rules.append(dict(rules[0], id="store", action="retain", days=5))
        self.assertEqual(decision(p)["status"], "allow")
        revision(p, "gap", "2028-02-29T00:00:00Z")["rules"].pop()
        revision(p, "restored", NOW)["rules"].append(rules[1])
        d = decision(p)
        self.assertEqual(d["reason"], "retention_blocked")
        self.assertIsNone(d["manifest"]["local_url"])
        self.assertEqual(d["purge"]["status"], "required")

    def test_mirror_receipt_does_not_grant_storage_or_retrieval(self):
        p = copy_panel()
        p["resources"][0]["captured_at"] = CAPTURE
        for action in ("retain", "retrieve"):
            p["requests"].append(dict(p["requests"][0], action=action, id=action))
        results = evaluate(p)["decisions"]
        self.assertEqual([d["status"] for d in results], ["allow", "pending", "pending"])
        self.assertFalse(any(d["schedule"] for d in results))
        self.assertTrue(all(d["retain_until"] is None for d in results))

    def test_temporary_block_disables_old_copy_even_between_requests(self):
        p = copy_panel()
        rules = p["snapshots"][0]["rules"]
        rules.append(dict(rules[0], id="veto", effect="deny", start="2028-02-29T00:00:00Z",
                          end="2028-03-01T00:00:00Z"))
        self.assertEqual(decision(p)["reason"], "copy_expired")
        self.assertIsNone(decision(p)["manifest"]["local_url"])

    def test_revocation_does_not_fall_back_to_broader_grant(self):
        p = copy_panel()
        rules = p["snapshots"][0]["rules"]
        rules.append(dict(rules[0], id="broad", path="/"))
        rules[0]["withdrawn_at"] = NOW
        d = decision(p)
        self.assertEqual(d["reason"], "withdrawn")
        self.assertIsNone(d["manifest"]["local_url"])
        self.assertEqual(d["purge"]["copy"], "file_1")
