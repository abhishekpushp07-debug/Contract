from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import patch

from sector import inspect
from sector.fixtures import fixture, page


def railway(description, **extra):
    return page("railway", "zonal", "works", "west", ("K/९/0003", description, extra))


def body(entry, content):
    entry["capture"]["body_b64"] = b64encode(content).decode()
    return entry


class BindingTests(TestCase):
    def test_explicit_public_access_required_before_reading(self):
        item = railway("station QQ")
        item["capture"] = None
        with patch("adapter.contract._body", side_effect=AssertionError):
            for access in (None, "unknown", "bidder_only", "private", True):
                item["access"] = access
                result = inspect(dict(pages=[item]))
                self.assertEqual(result["status"], "held")
                self.assertEqual(result["registry"][0]["reason"], "public_access_required")
                self.assertFalse(result["records"])
                self.assertNotIn("discovery", json.dumps(result))
            del item["access"]
            self.assertFalse(inspect(dict(pages=[item]))["records"])

    def test_tenant_body_binding_capture_and_evidence(self):
        item = railway("station QA")
        original = b64decode(item["capture"]["body_b64"])
        for key, value in (("sha256", "1" * 64), ("url", "https://railway.example/wrong"),
                           ("source_key", "other"), ("processed_at", "2024-01-01T00:00:00Z")):
            with self.subTest(key), self.assertRaises(ValueError):
                inspect(dict(pages=[dict(item, capture=dict(item["capture"], **{key: value}))]))
        for changes in [{"tenant": "east"}, {"selector": "east"}, {"buyer": "other"}]:
            with self.assertRaises(ValueError):
                inspect(dict(pages=[dict(item, request=dict(item["request"], **changes))]))
        item["identity"]["links"][0]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            inspect(dict(pages=[item]))
        wrong = body(railway("x"), original.replace(b"west", b"east"))
        self.assertEqual(inspect(dict(pages=[wrong]))["registry"][0]["status"], "unparseable")

    def test_cannot_assign_two_roles_to_one_source(self):
        item = railway("station AA")
        with self.assertRaises(ValueError):
            inspect(dict(pages=[item, dict(item, channel="ireps")]))
        with self.assertRaises(ValueError):
            inspect(dict(pages=[dict(item, family="psu")]))
        with self.assertRaises(ValueError):
            inspect(dict(pages=[item] * 17))

    def test_whole_page_rejected_on_bad_csv_or_ambiguous_content(self):
        header = b"Tender No,Work Description,Tenant\n"
        good = b"007,Pumps,west\n"
        for content in (b"\xff", header, header + good * 257, header + good + b"8,title\n",
                        header + b'1,"unclosed,west', header + good + b"1,Login required,west\n",
                        header + good + b"8,CAPTCHA,west\n", header + b"1,Bidder-only,west\n",
                        header + good + b"8," + b"station AA " * 33 + b",west\n",
                        b"Tender No,Tenant,Tenant,Work Description\n1,west,west,Shed\n"):
            result = inspect(dict(pages=[body(railway("x"), content)]))
            self.assertEqual(result["status"], "held")
            self.assertFalse(result["records"])
            self.assertTrue(result["warnings"])

    def test_wrong_family_or_row_access_rejects_page(self):
        for column in ({"Channel": "ireps"}, {"Family": "roads"}, {"Access": "bidder_only"},
                       {"access": "restricted"}):
            result = inspect(dict(pages=[railway("x", **column)]))
            self.assertEqual(result["status"], "held")
            self.assertFalse(result["records"])

    def test_missing_provenance_wrong_mime_and_byte_limit(self):
        item = railway("station XY")
        size = len(b64decode(item["capture"]["body_b64"]))
        item["max_bytes"] = size
        self.assertEqual(inspect(dict(pages=[item]))["status"], "parsed")
        for changes, reason in (({"max_bytes": size-1}, "input_limit"),
                                ({"capture": dict(item["capture"], fetched_at=None)}, "missing_provenance"),
                                ({"capture": dict(item["capture"], mime="text/html")}, "unexpected_content")):
            result = inspect(dict(pages=[dict(item, **changes)]))
            self.assertEqual(result["registry"][0]["status"], reason)
            self.assertFalse(result["records"])

    def test_reject_dynamic_and_credential_links_without_leaking_text(self):
        for url in ("https://files.example/x?private=value", "https://private@files.example/x",
                    "https://files.example/private/../x", "//private.example/x", "file:///private"):
            result = inspect(dict(pages=[railway("x", **{"Drawing List": url})]))
            self.assertNotIn("private", json.dumps(result))
            self.assertEqual(result["status"], "held")

    def test_discovery_never_grants_access(self):
        panel = fixture(25)
        panel["pages"].append(dict(railway("unavailable"), access="paywall"))
        with patch("socket.socket", side_effect=AssertionError), patch("socket.getaddrinfo", side_effect=AssertionError):
            result = inspect(panel)
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["fetch_allowed"] or result["publish_allowed"])
        self.assertIsNone(result["coverage"])
        self.assertEqual(len(result["records"]), 1)
        self.assertIsNone(result["registry"][0]["capabilities"]["documents"])
        self.assertFalse(result["records"][0]["manifest"][0]["fetch_allowed"])


class SectorTests(TestCase):
    def test_two_stations_one_issuing_division_and_unicode_reference(self):
        work = "  Repairs, from Station K01 to station RX under HQ  "
        item = railway(work, **{"Buyer Division": "Canal", "Zone": "Western",
                                "Zone Code": "W", "Unit Code": "0002"})
        data = dict(pages=[item], worksite=dict(kind="station", value="RX"))
        pristine = deepcopy(data)
        result = inspect(data)
        self.assertEqual(pristine, data)
        self.assertEqual(result, inspect(json.loads(json.dumps(pristine))))
        self.assertEqual(len(result["records"]), 1)
        row = result["records"][0]
        self.assertEqual(row["raw_id"], "K/९/0003")
        self.assertEqual([w["code"] for w in row["worksites"]], ["K01", "RX"])
        self.assertEqual(row["buyer"]["division"], "Canal")
        self.assertEqual(row["buyer"]["unit_code"], "0002")
        self.assertIsNone(row["city"])
        self.assertEqual(row["sections"][0]["endpoints"], ["K01", "RX"])
        self.assertEqual(result["matches"][0]["reference"], row["reference"])
        self.assertEqual(result["registry"][0]["sha256"],
                         sha256(b64decode(item["capture"]["body_b64"])).hexdigest())
        for site in row["worksites"]:
            pos = site["evidence"]
            self.assertEqual(work[pos["start"]:pos["end"]], pos["text"])
            self.assertEqual(pos["cell"], row["evidence"]["Work Description"]["cell"])

    def test_two_coordinated_station_codes_match_without_creating_a_section(self):
        text = "Ratlam Division invites a purchase tender for work at NAD and RTM stations."
        item = railway(text, **{"Buyer Division": "Ratlam", "Zone": "Western Railway"})
        for code in ("NAD", "RTM"):
            result = inspect(dict(pages=[item], worksite=dict(kind="station", value=code)))
            self.assertEqual(result["warnings"], [])
            row, = result["records"]
            self.assertEqual([site["code"] for site in row["worksites"]], ["NAD", "RTM"])
            self.assertEqual(row["sections"], [])
            self.assertEqual(row["buyer"]["division"], "Ratlam")
            hit, = result["matches"]
            self.assertEqual(hit["reference"], row["reference"])
            evidence = hit["worksite"]["evidence"]
            self.assertEqual(evidence["cell"], row["evidence"]["Work Description"]["cell"])
            self.assertEqual(evidence["text"], code)
            self.assertEqual(text[evidence["start"]:evidence["end"]], code)

    def test_three_codes_and_mixed_mentions_preserve_first_spans(self):
        for group in ("AA, B01 and XY", "AA, B01, and XY", "AA, B01 & XY", "AA,B01,XY",
                      "AA and B01 and XY", "AA AND B01 AND XY"):
            text = f"  कार्य at {group} stations. Also at station QR and station AA."
            result = inspect(dict(pages=[railway(text)]))
            self.assertEqual(result["warnings"], [], text)
            sites = result["records"][0]["worksites"]
            self.assertEqual([site["code"] for site in sites], ["AA", "B01", "XY", "QR"])
            for site in sites[:3]:
                code = site["code"]
                evidence = site["evidence"]
                self.assertEqual((evidence["start"], evidence["end"]),
                                 (text.index(code), text.index(code) + len(code)))

    def test_uncertain_station_lists_do_not_resolve_a_partial_tail(self):
        for phrase in ("POWER and FIRE stations", "HQ and PSU stations", "new and old stations",
                       "NAD and rtm stations", "Q/AA & XY stations", "K-01, ZQ and OP stations",
                       "AA, BB, CC and DD stations", "NAD RTM stations", "at AAA and USER_NAME stations"):
            result = inspect(dict(pages=[railway(phrase)]))
            self.assertEqual(result["records"][0]["worksites"], [], phrase)
            self.assertIn("station_unresolved", [w["code"] for w in result["warnings"]])
        limited = inspect(dict(pages=[railway("AA and BB stations. " * 17)]))
        self.assertEqual(limited["status"], "held")
        self.assertFalse(limited["records"])

    def test_ordinary_phrases_and_unlabelled_acronyms_are_not_stations(self):
        for words in ("station building at West", "paint the Station Road office", "STATION AT MAIN GATE",
                      "roof at power station PSU", "sub-station HVAC", "IREPS ECR HQ", "station PQR-2"):
            result = inspect(dict(pages=[railway(words, **{"Buyer Division": "ECR"})]))
            self.assertEqual(result["records"][0]["worksites"], [], words)
            self.assertIsNone(result["records"][0]["city"])
        item = page("psu", "hq", "works", "north", ("1", "station XY", {"Buyer Division": "ECR"}))
        result = inspect(dict(pages=[item]))
        self.assertEqual(result["records"][0]["worksites"], [])
        self.assertNotIn("division", result["records"][0]["buyer"])
        self.assertEqual(result["warnings"][0]["code"], "unknown_column")

    def test_repeated_site_is_one_worksite_and_never_a_linear_section(self):
        row = inspect(dict(pages=[railway("from station RX to station RX")]))
        self.assertEqual(len(row["records"][0]["worksites"]), 1)
        self.assertEqual(row["records"][0]["sections"], [])
        self.assertEqual(row["warnings"][0]["code"], "identical_endpoints")

    def test_missing_context_and_unknown_terms_remain_unresolved(self):
        item = railway("station works", **{"Buyer Division": "Canal", "Status": "Awaiting review",
                                         "Transaction": "Exchange", "Notice Type": "Letter"})
        result = inspect(dict(pages=[item]))
        row = result["records"][0]
        self.assertEqual(row["native_status"], "Awaiting review")
        self.assertIsNone(row["buyer"]["division_parent"])
        self.assertTrue(all(row[key] is None for key in ("opportunity", "stage", "form", "city")))
        self.assertEqual({w["code"] for w in result["warnings"]},
                         {"unknown_term", "missing_parent_zone", "station_unresolved"})

    def test_detail_scope_required_before_parsing_and_compared_literally(self):
        rail = railway("station XY", **{"Zone Code": "W0"})
        road = page("roads", "scheme", "water", "west", ("P", "Paving", {"Package": "003"}))
        for item, key, number, value in ((rail, "zone_code", "K/९/0003", "W0"),
                                          (road, "package", "P", "003")):
            item["request"].update(operation="detail", official_id=number)
            with patch("adapter.contract._body", side_effect=AssertionError):
                self.assertEqual(inspect(dict(pages=[item]))["registry"][0]["reason"], "missing_" + key)
            for check, status in ((value, "parsed"), ("3", "held")):
                item[key] = check
                self.assertEqual(inspect(dict(pages=[item]))["status"], status)
            item[key] = value
            item["request"]["official_id"] = "wrong"
            self.assertEqual(inspect(dict(pages=[item]))["status"], "held")

    def test_lookup_never_borrows_other_context(self):
        panel = fixture(21)
        original = panel["lookup"]
        for change, status in (({}, "held"), ({"zone_code": "ECR"}, "matched"),
                               ({"zone_code": "ecr"}, "unresolved"), ({"source_key": "none"}, "held")):
            result = inspect(dict(panel, lookup=dict(original, **change)))
            self.assertEqual(result["lookup"]["status"], status)
        roads = fixture(15)
        del roads["lookup"]["package"]
        self.assertEqual(inspect(roads)["lookup"]["reason"], "missing_package")

    def test_link_requires_correct_source_role_owner_and_unique_original(self):
        for number in (11, 17):
            panel = fixture(number)
            index = 0 if number == 11 else 1
            linked = inspect(panel)["records"]
            self.assertEqual(linked[index]["original"]["reference"], linked[1-index]["reference"])
            panel["pages"].append(deepcopy(panel["pages"][1-index]))
            ambiguous = inspect(panel)
            self.assertIsNone(ambiguous["records"][index]["original"])
            self.assertEqual(ambiguous["warnings"][0]["code"], "original_unresolved")
        for target in [page("gem", "bids", "other", "stores", ("B/001", "Cable", {})),
                       page("gem", "bids", "works", "stores", ("B/1", "Cable", {})),
                       page("psu", "hq", "works", "stores", ("B/001", "Cable", {}))]:
            post = page("psu", "unit", "works", "inland", ("L/01", "Cable", {
                "GeM Bid": "B/001", "GeM Source Key": target["capture"]["source_key"]}))
            self.assertIsNone(inspect(dict(pages=[post, target]))["records"][0]["original"])
