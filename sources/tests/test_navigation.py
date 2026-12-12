"""Independent synthetic observations for offline source navigation."""

from copy import deepcopy
import json
import unittest

from sources import onboarding
from sources.navigation import evaluate


def panel(tenant="east"):
    scope = dict(buyer="parks", source_id="district", tenant=tenant, selector="tab-" + tenant)
    entry = "https://parks.example/entry"
    listing = "https://parks.example/notices"
    nit = "https://parks.example/bid/20"

    def cite(label):
        return dict(kind="official", observed_at="2024-03-01T10:00:00Z", source=tenant + " " + label)

    def route(role, parent, url, **extra):
        return dict(scope, entry_url=entry, role=role, from_url=parent, url=url,
                    evidence=cite(role), **extra)

    identity = dict(candidates=[dict(scope, url=entry, display_name="Contracts")],
                    links=[dict(scope, url=entry, evidence=cite("directory"))])
    return dict(identity=identity, navigation=[
        route("listing", entry, listing, public=True),
        route("filter", listing, listing, parameter="category", default="landscaping"),
        route("detail", listing, nit, row_reference="T/20", reference="T/20"),
        route("amendment", nit, nit + "/changes", reference="T/20", amendment_reference="T/20-A"),
        route("award", entry, "https://parks.example/results"),
        route("archive", entry, "https://parks.example/history", earliest="2023-03-01"),
        route("document", nit, "https://FILES.example/bill.pdf", reference="T/20"),
    ])


class NavigationTests(unittest.TestCase):
    def test_projection_is_replayable_and_preserves_agency_identity(self):
        data = panel()
        ordered = deepcopy(data["navigation"])
        data["navigation"].reverse()
        saved = deepcopy(data)
        expected = onboarding.evaluate(data["identity"])
        expected["profiles"][0]["navigation"] = dict(
            public_path=["https://parks.example/entry", "https://parks.example/notices"],
            routes=ordered, archive_limit_years=1, document_hosts=["files.example"],
            downloader_active=False)
        result = evaluate(data)
        self.assertEqual(result, expected)
        self.assertEqual(evaluate(json.loads(json.dumps(saved))), expected)
        result["profiles"][0]["navigation"]["routes"][0]["evidence"].clear()
        self.assertEqual(data, saved)

    def test_listing_only_makes_no_other_claim(self):
        data = panel()
        data["navigation"] = data["navigation"][:1]
        result = evaluate(data)
        profile, = result["profiles"]
        self.assertEqual(profile["mode"], "shadow")
        self.assertFalse(profile["active"] or result["fetch_allowed"] or result["onboarded"])
        self.assertEqual(profile["navigation"], dict(
            public_path=["https://parks.example/entry", "https://parks.example/notices"],
            routes=data["navigation"], archive_limit_years=None,
            document_hosts=[], downloader_active=False))

    def test_each_observation_needs_its_own_scoped_official_citation(self):
        for index in range(7):
            for key in ("buyer", "source_id", "tenant", "selector", "entry_url", "from_url"):
                data = panel()
                data["navigation"][index][key] += "-other"
                with self.subTest(index=index, key=key), self.assertRaises(ValueError):
                    evaluate(data)
            for change in (dict(kind="third_party"), dict(kind="licensed"), dict(source=""),
                           dict(observed_at="2023-02-29T10:00:00Z"), dict(page=0)):
                data = panel()
                data["navigation"][index]["evidence"].update(change)
                with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                    evaluate(data)
            data = panel()
            del data["navigation"][index]["evidence"]
            with self.subTest(index=index), self.assertRaises(ValueError):
                evaluate(data)

    def test_shared_homepage_isolates_tenants_and_rechecks_the_identity(self):
        data, other = panel(), panel("west")
        for key, values in other["identity"].items():
            data["identity"][key].extend(values)
        with self.assertRaises(ValueError):
            evaluate(data)
        data["navigation"].extend(other["navigation"][:1])
        east, west = evaluate(data)["profiles"]
        self.assertNotEqual(east["source_key"], west["source_key"])
        self.assertEqual(west["navigation"]["document_hosts"], [])
        self.assertEqual(east["navigation"]["document_hosts"], ["files.example"])
        data["navigation"].append(other["navigation"][-1])
        with self.assertRaises(ValueError):
            evaluate(data)
        data["navigation"].pop()
        data["identity"]["links"].pop()
        with self.assertRaises(ValueError):
            evaluate(data)
        data["navigation"].pop()
        result = evaluate(data)
        self.assertEqual(result["profiles"], [east])
        self.assertEqual(result["rejected"][0]["tenant"], "west")

    def test_orphans_and_duplicate_rows_fail_closed(self):
        for index in (0, 2):
            data = panel()
            data["navigation"].pop(index)
            with self.subTest(missing=index), self.assertRaises(ValueError):
                evaluate(data)
        for index in range(7):
            data = panel()
            data["navigation"].append(deepcopy(data["navigation"][index]))
            with self.subTest(duplicate=index), self.assertRaises(ValueError):
                evaluate(data)
        data = panel()
        data["identity"]["links"].clear()
        with self.assertRaises(ValueError):
            evaluate(data)

    def test_invalid_roles_or_unsafe_routes_fail_closed(self):
        for index, change in (
            (0, dict(public=False)), (0, dict(public=1)), (0, dict(role=[])),
            (0, dict(role="private")), (1, dict(default=" ")), (1, dict(parameter=None)),
            (1, dict(url="https://other.example/")), (2, dict(row_reference="T/21")),
            (3, dict(reference="T/21")), (3, dict(amendment_reference="")),
            (4, dict(url="https://PARKS.example/%6Eotices/")),
            (5, dict(earliest="2023-02-29")), (5, dict(earliest="2024-03-01")),
            (5, dict(earliest="2024-03-02")), (5, dict(earliest="20230301")),
            (6, dict(reference="T/21")), (6, dict(url="https://files.example/bill?token=a")),
            (6, dict(url="https://a:b@files.example/")), (6, dict(url="http://files.example/")),
            (6, dict(downloader_active=True)), (6, dict(fetch_allowed=True)),
        ):
            data = panel()
            data["navigation"][index].update(change)
            with self.subTest(index=index, change=change), self.assertRaises(ValueError):
                evaluate(data)
        with self.assertRaises(ValueError):
            evaluate(dict(panel(), onboarded=True))

    def test_archive_uses_observation_date_and_never_rounds_up(self):
        data = panel()
        archive = data["navigation"][5]
        archive["evidence"]["observed_at"] = "2024-02-29T10:00:00Z"
        for earliest, years in (("2023-02-28", 1), ("2022-02-28", 2), ("2023-03-01", None)):
            archive["earliest"] = earliest
            nav = evaluate(data)["profiles"][0]["navigation"]
            self.assertEqual(nav["archive_limit_years"], years)
            self.assertEqual(nav["routes"][5], archive)

    def test_multiple_files_preserve_links_and_register_each_host_once(self):
        data = panel()
        routes = data["navigation"]
        for url in ("https://files.example/map.pdf", "https://assets.example/schedule.pdf"):
            routes.append(dict(routes[-1], url=url))
        nav = evaluate(data)["profiles"][0]["navigation"]
        self.assertEqual(nav["document_hosts"], ["assets.example", "files.example"])
        self.assertFalse(nav["downloader_active"])
        self.assertCountEqual(nav["routes"], routes)
