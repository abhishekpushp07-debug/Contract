"""B21 group 5 (regional): A, B and A-prime runs on synthetic names, packages, directories, samples and scans."""
from v3.b21 import checks as C
from v3.b21 import fixtures as F
from v3.b21 import regional as X
from v3.b21.common import digest
from v3.b21.tests.base import B21Case

D21 = "03a769b045b33f94ce81b7b25f39891d98c68786714c18087f8649f67adb012b"
D22 = "4ea58892530ad7816551ed7cfe57c592566e92868c6306c51c39fd54de617fff"
D23 = "0a23d5892e6da15ef0c738b601ba51a8319498db1521e1649619633c14ad226f"
D24 = "b75272e5114432af8f632a9ee0ea85fc66db38ba51ea19bbe423fca2b3f20129"
D25 = "cb99ba4f54decbae19ea59602b7da0031a11f7d6922b05603f8ab6f4d1db8118"
DG5 = "e55814e1c18e642eb7931a00fa3f09e5688b6ee1aab520fc1b1af6fc3ae7b21c"


def run_21(collide=False):
    return X.script_names(F.name_records(collide), F.NAME_ORDERS)


def run_22(second=False):
    return X.road_packages(F.road_segments(second))


def run_23(namesake=False):
    return X.directory_reconcile(F.EXPECTED_OFFICES, F.observed_offices(namesake))


def run_24(cement_only=False):
    return X.non_works_sample(F.nonworks_invitations(cement_only), F.STATES_AVAILABLE)


def run_25(timeout=False):
    return X.utility_exceptions(F.UTIL_ROUTES, F.util_attempts(timeout=timeout))


def run_g5():
    return C.group5()


class TestB21_21(B21Case):
    """B21.21 Punjabi, Hindi and English spellings join one buyer only through a common issuing office."""

    def test_a_original(self):
        out = run_21()
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["buyers"]["PB-MB-HQ"]["names"], {"DEVANAGARI": ["पंजाब मंडी बोर्ड"],
                                                             "GURMUKHI": ["ਪੰਜਾਬ ਮੰਡੀ ਬੋਰਡ"],
                                                             "LATIN": ["Punjab Mandi Board"]})
        self.assertEqual(out["buyers"]["PB-MKC-KHN"]["records"], ["SYN-NM-05", "SYN-NM-06"])
        self.assertEqual(([h["record"] for h in out["held"]], out["transliteration_collisions"]), (["SYN-NM-07"], []))
        self.assertEqual(digest(out), D21)

    def test_b_changed(self):
        original = run_21()
        out = run_21(collide=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["transliteration_collisions"], [{"text": "Khanna Committee",
                                                              "buyers": ["PB-MKC-KHN", "PB-NC-KHN"]}])
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["held"], original["held"])
        # The shared transliteration alone, with no office code or order, joins nothing.
        bare = [{"rec": "SYN-NM-09", "name": "ਮਾਰਕੀਟ ਕਮੇਟੀ ਖੰਨਾ", "transliteration": "Khanna Committee"},
                {"rec": "SYN-NM-10", "name": "ਨਗਰ ਕੌਂਸਲ ਖੰਨਾ", "transliteration": "Khanna Committee"}]
        loose = X.script_names(F.name_records(True) + bare, F.NAME_ORDERS)
        self.assertEqual((loose["count"], loose["buyers"]), (3, out["buyers"]))
        unjoined = [{"record": b["rec"], "name": b["name"], "script": "GURMUKHI", "reason": "no-common-office-evidence"}
                    for b in bare]
        self.assertEqual(loose["held"], original["held"] + unjoined)
        mixed = F.name_records() + [{"rec": "SYN-NM-08", "name": "Punjab ਮੰਡੀ", "office_code": "PB-MB-HQ"}]
        self.assertEqual(self.rejected(X.script_names, mixed, F.NAME_ORDERS).reason, "mixed-or-empty-script")

    def test_a_replay(self):
        run_21(collide=True)
        again = self.assert_replay("b21-21", run_21, D21)
        self.assertEqual(again["transliteration_collisions"], [])


class TestB21_22(B21Case):
    """B21.22 A package spanning two districts is one count with a cited link per district."""

    def test_a_original(self):
        out = run_22()
        self.assertEqual([(p["package"], p["segments"], p["districts"]) for p in out["packages"]],
                         [("SYN-HP-PMGSY-PKG-11", 1, ["HP-D-MANDI"]), ("SYN-HP-PMGSY-PKG-12", 1, ["HP-D-MANDI"])])
        self.assertEqual((out["count"], out["per_district"]),
                         (2, {"HP-D-MANDI": ["SYN-HP-PMGSY-PKG-11", "SYN-HP-PMGSY-PKG-12"]}))
        self.assertEqual(digest(out), D22)

    def test_b_changed(self):
        original = run_22()
        out = run_22(second=True)
        self.assertEqual(out["count"], 2)
        self.assertEqual((out["packages"][0]["segments"], out["packages"][0]["districts"]),
                         (2, ["HP-D-KULLU", "HP-D-MANDI"]))
        self.assertEqual(out["packages"][1], original["packages"][1])
        self.assertEqual(sum(len(v) for v in out["per_district"].values()), 3)
        self.assertEqual([l["citation"] for l in out["links"] if l["package"] == "SYN-HP-PMGSY-PKG-11"],
                         ["package schedule p.4 line 2 (synthetic)", "package schedule p.4 line 3 (synthetic)"])
        uncited = F.road_segments() + [dict(F.road_segments(True)[2], citation="")]
        self.assertEqual(self.rejected(X.road_packages, uncited).reason, "uncited-segment")
        overlap = F.road_segments() + [dict(F.road_segments(True)[2], from_km="9.000")]
        self.assertEqual(self.rejected(X.road_packages, overlap).reason, "segment-overlap")

    def test_a_replay(self):
        run_22(second=True)
        again = self.assert_replay("b21-22", run_22, D22)
        self.assertEqual(again["packages"][0]["districts"], ["HP-D-MANDI"])


class TestB21_23(B21Case):
    """B21.23 Directory matching stays inside each state, so another state's namesake hides nothing."""

    def test_a_original(self):
        out = run_23()
        self.assertEqual(out["PB"], {"expected": 2, "matched": ["PB-WRD-DIV-SIRHIND"], "alias_matched": [],
                                     "missing": ["PB-WRD-DIV-BIST"], "unexpected": []})
        self.assertEqual((out["UK"]["alias_matched"], out["UK"]["missing"]), (["UK-PWD-EE-DDN"], []))
        self.assertEqual(digest(out), D23)

    def test_b_changed(self):
        original = run_23()
        out = run_23(namesake=True)
        self.assertEqual(out["PB"], original["PB"])
        self.assertEqual(out["HR"]["unexpected"], ["Bist Doab Canal Division"])
        self.assertEqual((out["HR"]["matched"], out["HR"]["missing"]), (original["HR"]["matched"], []))
        self.assertEqual((out["HP"], out["UK"]), (original["HP"], original["UK"]))
        same_state = F.observed_offices()
        same_state["PB"].append({"office_id": None, "parent": "PB-WRD", "name": "Bist Doab Canal Division"})
        local = X.directory_reconcile(F.EXPECTED_OFFICES, same_state)
        self.assertEqual((local["PB"]["alias_matched"], local["PB"]["missing"]), (["PB-WRD-DIV-BIST"], []))
        other_parent = F.observed_offices()
        other_parent["PB"].append({"office_id": None, "parent": "PB-PWD", "name": "Bist Doab Canal Division"})
        foreign = X.directory_reconcile(F.EXPECTED_OFFICES, other_parent)
        self.assertEqual((foreign["PB"]["alias_matched"], foreign["PB"]["missing"]), ([], ["PB-WRD-DIV-BIST"]))

    def test_a_replay(self):
        run_23(namesake=True)
        again = self.assert_replay("b21-23", run_23, D23)
        self.assertEqual(again["HR"]["unexpected"], [])


class TestB21_24(B21Case):
    """B21.24 Each available state gives a distinct supply or service invitation; works materials never count."""

    def test_a_original(self):
        out = run_24()
        self.assertEqual({s: (p["id"], p["type"]) for s, p in out["sample"].items()},
                         {"PB": ("SYN-PB-SUP-0004", "supply"), "HR": ("SYN-HR-SVC-0011", "service"),
                          "HP": ("SYN-HP-SUP-0007", "supply"), "UK": ("SYN-UK-SVC-0003", "service")})
        self.assertEqual([(e["id"], e["reason"]) for e in out["excluded"]],
                         [("SYN-HR-WRK-0002", "works-contract"), ("SYN-HR-WRK-0002/BOQ-4", "incidental-material-in-works")])
        self.assertEqual((out["complete"], out["distinct"], out["sample"]["PB"]["category"]), (True, True, ["goods"]))
        self.assertEqual(digest(out), D24)

    def test_b_changed(self):
        original = run_24()
        out = run_24(cement_only=True)
        self.assertIsNone(out["sample"]["HR"])
        self.assertEqual((out["gaps"], out["complete"]), (["HR"], False))
        self.assertEqual(out["excluded"], original["excluded"])
        self.assertEqual({s: out["sample"][s] for s in ("PB", "HP", "UK")},
                         {s: original["sample"][s] for s in ("PB", "HP", "UK")})
        orphan = F.nonworks_invitations() + [{"id": "SYN-HR-X/BOQ-1", "state": "HR", "scope": "Supply of sand",
                                              "part_of": "SYN-HR-X"}]
        self.assertEqual(self.rejected(X.non_works_sample, orphan, F.STATES_AVAILABLE).reason, "unknown-parent-contract")

    def test_a_replay(self):
        run_24(cement_only=True)
        again = self.assert_replay("b21-24", run_24, D24)
        self.assertTrue(again["complete"])


class TestB21_25(B21Case):
    """B21.25 A failed scan after a verified one is an exception carrying district and last good date."""

    def test_a_original(self):
        out = run_25()
        self.assertEqual(out["SYN-HP-JSV-SML"], {"utility": "HP-JSV", "district": "HP-D-SHIMLA", "status": "verified-empty",
                                                 "last_verified": F.t("11-25"), "failures": [], "reported_empty": True})
        self.assertEqual(out["SYN-UK-JS-NTL"]["status"], "listing")
        self.assertEqual(digest(out), D25)

    def test_b_changed(self):
        original = run_25()
        out = run_25(timeout=True)
        hp = out["SYN-HP-JSV-SML"]
        self.assertEqual((hp["status"], hp["district"], hp["last_verified"], hp["reported_empty"]),
                         ("access-exception", "HP-D-SHIMLA", F.t("11-25"), False))
        self.assertEqual(hp["failures"], [{"at": F.t("12-02"), "outcome": "timeout"}])
        self.assertEqual(out["SYN-UK-JS-NTL"], original["SYN-UK-JS-NTL"])
        odd = F.util_attempts() + [{"route": "SYN-HP-JSV-SML", "at": F.t("12-04"), "outcome": "maybe"}]
        self.assertEqual(self.rejected(X.utility_exceptions, F.UTIL_ROUTES, odd).reason, "unknown-outcome")

    def test_a_replay(self):
        run_25(timeout=True)
        again = self.assert_replay("b21-25", run_25, D25)
        self.assertEqual(again["SYN-HP-JSV-SML"]["status"], "verified-empty")


class TestGroupB21_5(B21Case):
    """B21-5 A paused hill utility is an access exception, never a verified-empty source."""

    def test_group_check(self):
        out = run_g5()
        self.assertEqual((out["status"], out["reported_empty"], out["district"], out["last_verified"]),
                         ("access-exception", False, "HP-D-SHIMLA", F.t("11-25")))
        self.assertEqual((out["failures"], out["hp_missing"], out["uk_status"]),
                         (["paused-notice"], ["HP-JSV-SHIMLA"], "listing"))
        self.assertEqual((out["sample_complete"], out["packages"], out["buyers"]), (True, 2, 3))
        live = C.group5(paused=False)
        self.assertEqual((live["status"], live["reported_empty"], live["hp_missing"]), ("verified-empty", True, []))
        self.assert_group_replay("B21-5", run_g5, DG5)
