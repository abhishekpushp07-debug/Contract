"""B01 group 3 (source graph): A, B and A-prime runs on synthetic copies, upstream roots, rights panels and clippings."""
from pathlib import Path

from registry.inventory import repository_version
from v3.b01 import fixtures as F
from v3.b01 import graph as G
from v3.b01.common import digest
from v3.b01.tests.base import B01Case

ROOT = Path(__file__).resolve().parents[3]
D11 = "c902e8de391c43eff0edce6ce5e9dfa576da3bb10bce28ad0fc6aa8330c60828"
D12 = "629696b6f4673b2dfd979d0296ffc0b68f87c5ef97760208c8faca3ceb505443"
D13 = "b57bdd67ecbc712fa9ab0c63a1818d352dc48c9ea688dfb45529af25a4496c2c"
D14 = "c97763b1454f70ceb71758657d845391c50df57af01ecbe25f8cd70dd727d71c"
D15 = "bec3749b9b32d3970329c400e1c9332555c8950ec9d08cc4cd1e6704c2221b51"
DG3 = "3024e4cd539e30eca92416aa7af55d1a63509a876e04145e1e3a84a9ae4b787c"
ASSAM = "AS-PWD-ROADS|EE-Division-3|2026|2026/118|PKG-2|L1|invitation"
ODISHA = "OD-WRD|EE-Cuttack|2026|2026/118|PKG-2|L1|invitation"
BSPGCL = "BSPGCL|Corporate office|2026|06/PR/BSPGCL/2026|-|-|invitation"


def run_11(copies=None):
    return G.register_copies(copies or F.source_copies())


def run_12(buyers=None):
    sources = F.upstream_sources()
    return {b["buyer"]: G.independent_check(sources, b) for b in (buyers or F.check_buyers())}


def run_13(one_time=False):
    raw = (ROOT / "public/portals.json").read_bytes()
    directory = G.reconcile_directory(raw, repository_version()["directory_sha256"])
    panel = F.ap_rights_panel(one_time_export=one_time)
    return {"directory": {k: directory[k] for k in ("entries", "hosts", "shared_hosts", "eligible_recurring")},
            "directory_digest": digest(directory["rows"]),
            "candidates": G.add_candidates(directory, F.gap_candidates()),
            "plan": G.collection_plan(panel, "export-sample", F.AP_RUNS),
            "deposit": G.deposit_conditions(F.AP_LISTING, G.operation_status(panel, "listing", "extract", F.AP_RUNS[0]))}


def run_14(routes=None):
    return G.amendment_matrix(F.amendment_buyers(), routes or F.amendment_routes())


def run_15(clips=None):
    return G.group_clippings(clips or F.clippings())


class TestB01_11(B01Case):
    """B01.11 (Assam and Odisha, Wave 14) Hosts change publication records only; the BSPGCL time conflict stays open."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(sorted(out["events"]), sorted([ASSAM, ODISHA, BSPGCL]))
        self.assertEqual(sorted(p["host"] for p in out["publications"] if p["event"] == ASSAM),
                         ["assam-portal.invalid", "second-portal.invalid"])
        assam = out["events"][ASSAM]
        self.assertEqual((assam["language"], assam["territory"]), ("en", "Assam: Kamrup district"))
        self.assertEqual(out["events"][ODISHA]["territory"], "Odisha: Cuttack district")
        closing = out["events"][BSPGCL]["closing"]
        self.assertEqual((closing["verdict"], closing["value"], closing["countdown"]), ("unresolved", None, False))
        self.assertEqual([o["value"] for o in closing["observations"]],
                         ["2026-12-22 16:00 IST", "2026-12-22 17:00 IST"])
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(F.source_copies() + [F.hindi_mirror()])
        self.assertEqual(len(out["events"]), 3)
        self.assertEqual(out["events"][ASSAM], original["events"][ASSAM])
        mirror = [p for p in out["publications"] if p["copy_id"] == "C-AS-HI"][0]
        self.assertEqual((mirror["event"], mirror["host"], mirror["copy_language"]),
                         (ASSAM, "national-portal.invalid", "hi"))
        self.assertEqual(sum(p["event"] == ASSAM for p in out["publications"]), 3)
        self.assertEqual(out["events"][ODISHA], original["events"][ODISHA])
        self.assertEqual(out["events"][BSPGCL]["closing"]["verdict"], "unresolved")

    def test_a_replay(self):
        again = self.assert_replay("source-copies", run_11, D11)
        self.assertEqual(again["events"][BSPGCL]["closing"]["countdown"], False)


class TestB01_12(B01Case):
    """B01.12 Two mirrors of one upstream list fail the independent check; roots, not domains, decide."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual({k: (v["independent"], v["reason"]) for k, v in out.items()},
                         {"B-1": (True, None), "B-2": (False, "same-root"), "B-3": (True, None)})
        self.assertEqual(out["B-2"]["roots"], {"primary": "REG-STATE", "correction": None, "check": "REG-STATE"})
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        buyers = F.check_buyers()
        buyers[0]["check"] = "CDN-X"
        out = run_12(buyers)
        self.assertEqual((out["B-1"]["independent"], out["B-1"]["reason"], out["B-1"]["roots"]["check"]),
                         (False, "same-root", "REG-STATE"))
        self.assertNotEqual(F.upstream_sources()["CDN-X"]["domain"], F.upstream_sources()["FEED-P"]["domain"])
        self.assertEqual(out["B-3"], original["B-3"])
        self.assertEqual(out["B-2"], original["B-2"])

    def test_a_replay(self):
        self.assert_replay("independent-checks", run_12, D12)


class TestB01_13(B01Case):
    """B01.13 (Andhra Pradesh, Wave 14) 127 listed addresses stay candidates; a sample grants no reuse or schedule."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out["directory"]["entries"], out["directory"]["hosts"]), (127, 125))
        self.assertEqual(sorted(out["directory"]["shared_hosts"]), ["darbhanga.nic.in", "eprocure.gov.in"])
        self.assertEqual(out["directory"]["eligible_recurring"], [])
        self.assertEqual([c["id"] for c in out["candidates"]],
                         ["nhai-direct", "local-gap-district", "local-gap-municipal"])
        self.assertTrue(all(c["eligible"] == [] and c["terms"]["observed_on"] is None for c in out["candidates"]))
        self.assertEqual(out["plan"]["recurring"], "ineligible")
        self.assertEqual(out["plan"]["redistribution"], {"mirror": "pending", "derivative": "pending"})
        self.assertEqual(out["deposit"]["status"], "extracted")
        self.assertEqual(len(out["deposit"]["conditions"]), 2)
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(one_time=True)
        self.assertEqual(out["plan"]["runs"], [["allow", "granted"], ["deny", "expired"], ["deny", "expired"]])
        self.assertEqual((out["plan"]["recurring"], out["plan"]["first_blocked_run"]), ("ineligible", 1))
        self.assertFalse(out["plan"]["redistribution_eligible"])
        self.assertEqual(out["deposit"], original["deposit"])
        self.assertEqual(out["directory_digest"], original["directory_digest"])
        self.assertEqual(out["candidates"], original["candidates"])

    def test_a_replay(self):
        self.assert_replay("ap-directory-rights", run_13, D13)


class TestB01_14(B01Case):
    """B01.14 A verified invitation without an established correction route leaves amendment coverage unknown."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual(out["matrix"]["B-NONE"], {"invitation": "verified", "amendment": "unknown", "reason": "no-route"})
        self.assertEqual(out["matrix"]["B-OBS"]["amendment"], "established")
        self.assertEqual(out["summary"], {"established": 2, "unknown": 1})
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        routes = F.amendment_routes()
        routes[("B-OBS", "amendment")]["resolves_to"] = routes[("B-OBS", "invitation")]["url"]
        out = run_14(routes)
        self.assertEqual(out["matrix"]["B-OBS"], {"invitation": "verified", "amendment": "unknown",
                                                  "reason": "redirects-to-invitation-list"})
        self.assertEqual(out["matrix"]["B-CLAUSE"], original["matrix"]["B-CLAUSE"])
        self.assertEqual(out["summary"], {"established": 1, "unknown": 2})
        # A cited route whose support is only a portal menu label is not a clause or observed correction.
        routes = F.amendment_routes()
        routes[("B-NONE", "amendment")] = {"support": "portal-menu-label", "cite": "Corrigendum menu (synthetic)",
                                           "url": "https://p3.invalid/corr", "resolves_to": "https://p3.invalid/corr"}
        out = run_14(routes)
        self.assertEqual(out["matrix"]["B-NONE"], {"invitation": "verified", "amendment": "unknown",
                                                  "reason": "no-supporting-citation"})
        self.assertEqual(out["matrix"]["B-OBS"], original["matrix"]["B-OBS"])
        self.assertEqual(out["summary"], {"established": 2, "unknown": 1})

    def test_a_replay(self):
        self.assert_replay("amendment-matrix", run_14, D14)


class TestB01_15(B01Case):
    """B01.15 Two district editions with the same PR, issuer and bid give one lead; a reused PR stays separate."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["count"], 2)
        lead = out["leads"]["PR 4512/2026|BR-RWD-PATNA|RWD/PAT/2026/77"]
        self.assertEqual([(c["edition"], c["clip_id"]) for c in lead["citations"]], [("Gaya", "CL-2"), ("Patna", "CL-1")])
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        out = run_15(F.clippings() + [F.SECOND_DISTRICT_CLIP])
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["leads"]["PR 4512/2026|BR-RWD-GAYA|RWD/GAY/2026/31"]["citations"][0]["clip_id"], "CL-4")
        key = "PR 4512/2026|BR-RWD-PATNA|RWD/PAT/2026/77"
        self.assertEqual(out["leads"][key], original["leads"][key])
        self.assertEqual(out["leads"]["PR 4513/2026|BR-UDD|UDD/2026/12"],
                         original["leads"]["PR 4513/2026|BR-UDD|UDD/2026/12"])

    def test_a_replay(self):
        self.assert_replay("print-leads", run_15, D15)


class TestGroupB01_3(B01Case):
    """B01-3 A newspaper, two mirrors and a buyer page reproducing one notice remain one opportunity."""

    def scenario(self):
        item = {"issuer": "BR-RWD-PATNA", "office": "EE-Patna", "year": 2026, "ref": "RWD/PAT/2026/77",
                "package": "-", "lot": "-", "event": "invitation"}
        copies = [dict(item, copy_id="BUYER-PAGE", url="https://buyer.invalid/nit/77", copy_language="hi",
                       cited={"language": {"value": "hi", "cite": "NIT header"},
                              "territory": {"value": "Bihar: Patna district", "cite": "NIT clause 2"}}),
                  dict(item, copy_id="MIRROR-1", url="https://mirror-one.invalid/77", copy_language="en", cited={}),
                  dict(item, copy_id="MIRROR-2", url="https://mirror-two.invalid/77", copy_language="en", cited={})]
        registered = G.register_copies(copies)
        clip = [c for c in F.clippings() if c["pr"] == "PR 4512/2026"][:1]
        sources = {"BUYER-PAGE": {"upstream": None}, "MIRROR-1": {"upstream": "BUYER-PAGE"},
                   "MIRROR-2": {"upstream": "BUYER-PAGE"}}
        mirrors = G.independent_check(sources, {"buyer": "BR-RWD-PATNA", "primary": "MIRROR-1", "check": "MIRROR-2"})
        return dict(G.count_opportunities(registered, G.group_clippings(clip)), mirror_check=mirrors["independent"])

    def test_group_check(self):
        out = self.scenario()
        self.assertEqual((out["opportunities"], out["citations"], out["unmatched_leads"]), (1, 4, []))
        self.assertFalse(out["mirror_check"])
        self.assert_replay("group-b01-3", self.scenario, DG3)
