"""B03 group 3 (tender identity): A, B and A-prime runs on synthetic references, lots, rail and VSSC files."""
from v3.b03 import fixtures as F
from v3.b03 import tender_ids as T
from v3.b03.common import Rejected, digest
from v3.b03.tests.base import B03Case

D11 = "dbf60bbcf3872f26ce3cfbbfee324e2c0cea08ad078ab47ee4a0cffd9be4e714"
D12 = "5be05fea4a9796cd4e8fe023dc8a489686afd0094ce95ff96536478139671c49"
D13 = "969dc8fb9141e4f9ed654c7f6785edcffb5e22ff7716af275f30dcc2083afa5a"
D14 = "d5d933c98423a7079ded25722379f144aedf150967d5edce74c75f88037762f9"
D15 = "094556b49bb63ed6bc7c1b9c2544deb5b9a649dcddd64385b2a20caf9f995298"
DG3 = "c3519c6879bbeba9b221fbfcdc80b5a2e7379a1a742169a0375b66f38c3fea17"


def run_11():
    return T.group_invitations(F.serial_notices(), F.FISCAL)


def run_12():
    return T.index_references(F.printed_refs())


def run_13():
    return T.lot_keys("SYN-INV-1", F.lots())


def run_14():
    return T.link_rail_documents([F.byculla_meeting()])


def run_15():
    return T.merge_links([T.link_extension(F.vssc_extension(), F.VSSC_PARENTS)])


class TestB03_11(B03Case):
    """B03.11 The same printed serial from another issuer or fiscal year never collapses."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual(out["invitations"], 3)
        members = {g["issuer"] + "|" + g["fiscal_period"] + "|" + g["token"]: g["members"] for g in out["groups"]}
        self.assertEqual(members, {"SYN-ISS-A|2025-26|NIT-07": ["N1", "N3"], "SYN-ISS-B|2025-26|NIT-07": ["N2"],
                                   "SYN-ISS-B|2025-26|NIT-09/2025-26": ["N4"]})
        self.assertEqual(out["groups"][2]["source_year"], "2025-26")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        notices = F.serial_notices()
        notices[2]["published"] = "2026-04-02"
        out = T.group_invitations(notices, F.FISCAL)
        self.assertEqual(out["invitations"], 4)
        a = [g for g in out["groups"] if g["issuer"] == "SYN-ISS-A"]
        self.assertEqual([(g["fiscal_period"], g["members"]) for g in a], [("2025-26", ["N1"]), ("2026-27", ["N3"])])
        self.assertEqual(a[0]["key"], original["groups"][0]["key"])
        self.assertEqual([g for g in out["groups"] if g["issuer"] == "SYN-ISS-B"],
                         [g for g in original["groups"] if g["issuer"] == "SYN-ISS-B"])
        with self.assertRaises(Rejected) as caught:
            T.group_invitations(notices + [{"id": "N9", "issuer": "SYN-ISS-Z", "ref": "NIT-07", "published": "2026-04-02"}],
                                F.FISCAL)
        self.assertEqual((caught.exception.reason, caught.exception.detail["issuer"]),
                         ("fiscal-calendar-undocumented", "SYN-ISS-Z"))

    def test_a_replay(self):
        self.assert_replay("b03-11", run_11, D11)


class TestB03_12(B03Case):
    """B03.12 Folded keys find candidates while the printed reference stays intact for source comparison."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual(out["collisions"], [])
        self.assertEqual([e["printed"] for e in out["entries"]], ["AB-12/3", "CD-45/6", "AB-12/3"])
        self.assertEqual(T.lookup(out, "AB-12/3"), {"query": "AB-12/3", "exact": ["P1", "P3"], "candidates": []})
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = T.index_references(F.printed_refs() + [{"id": "P4", "printed": "AB1-23"}])
        self.assertEqual(out["collisions"], [{"folded": "ab123", "printed": ["AB-12/3", "AB1-23"], "ids": ["P1", "P3", "P4"]}])
        self.assertEqual(T.lookup(out, "AB1-23"), {"query": "AB1-23", "exact": ["P4"], "candidates": ["P1", "P3"]})
        self.assertEqual(out["entries"][0], {"id": "P1", "printed": "AB-12/3", "folded": "ab123"})
        self.assertEqual(out["entries"][1], original["entries"][1])
        self.assertEqual(T.lookup(out, "CD-45/6")["candidates"], [])

    def test_a_replay(self):
        self.assert_replay("b03-12", run_12, D12)


class TestB03_13(B03Case):
    """B03.13 Lot identity follows the issuer's lot code, so reordering keeps each deadline attached."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual({k: v["deadline"] for k, v in out["lots"].items()},
                         {"SYN-INV-1#lot:L01": "2026-05-12T15:00+05:30", "SYN-INV-1#lot:L02": "2026-05-18T15:00+05:30"})
        self.assertEqual(out["ambiguous"], [])
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        lots = [{"code": "L03", "title": "Fence", "deadline": "2026-05-09T11:00+05:30"}] + F.lots()
        out = T.lot_keys("SYN-INV-1", lots)
        for k in ("SYN-INV-1#lot:L01", "SYN-INV-1#lot:L02"):
            self.assertEqual(out["lots"][k]["deadline"], original["lots"][k]["deadline"])
            self.assertEqual(out["lots"][k]["position"], original["lots"][k]["position"] + 1)
        self.assertEqual(out["lots"]["SYN-INV-1#lot:L03"]["deadline"], "2026-05-09T11:00+05:30")
        sibling = T.lot_keys("SYN-INV-2", F.unnumbered_lots())
        self.assertEqual(sibling["ambiguous"], [{"position": 2, "title": "Spare parts", "reason": "unnumbered-lot"}])
        self.assertEqual(list(sibling["lots"]), ["SYN-INV-2#lot:01"])

    def test_a_replay(self):
        self.assert_replay("b03-13", run_13, D13)


class TestB03_14(B03Case):
    """B03.14 Two different files for Byculla 71265093 attach to one meeting event, not two invitations."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out["event_count"], out["document_count"]), (1, 1))
        self.assertEqual(out["invitations"], [["SYN-CR-BYCULLA", "71265093"]])
        self.assertEqual((out["events"][0]["event"], out["events"][0]["event_date"]), ("pre-bid-meeting", "2026-05-12"))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = T.link_rail_documents([F.byculla_meeting(), F.byculla_meeting("recompressed")])
        self.assertEqual((out["event_count"], out["document_count"]), (1, 2))
        self.assertEqual(out["events"][0]["key"], original["events"][0]["key"])
        self.assertEqual(len({d["sha256"] for d in out["events"][0]["documents"]}), 2)
        self.assertEqual(out["invitations"], original["invitations"])
        both = T.link_rail_documents([F.byculla_meeting(), F.byculla_meeting("recompressed"), F.byculla_meeting("corrigendum")])
        self.assertEqual((both["event_count"], len(both["invitations"])), (2, 1))
        self.assertEqual(both["events"][0], out["events"][0])

    def test_a_replay(self):
        self.assert_replay("b03-14", run_14, D14)


class TestB03_15(B03Case):
    """B03.15 One shared VSSC extension keeps both E02/41 and E03/49 links whatever the order or bytes."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual(out["parents"], ["SYN-VSSC-INV-E02-41", "SYN-VSSC-INV-E03-49"])
        self.assertEqual([link["ref"] for link in out["links"]], ["E02/41", "E03/49"])
        self.assertEqual(len(out["files"]), 1)
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        original = run_15()
        flipped = F.vssc_extension(("E03/49", "E02/41"))
        one = T.link_extension(flipped, F.VSSC_PARENTS)
        self.assertEqual(one["refs"], ["E02/41", "E03/49"])
        shared = T.merge_links([T.link_extension(flipped, F.VSSC_PARENTS, listed_under=p)
                                for p in ("SYN-VSSC-INV-E02-41", "SYN-VSSC-INV-E03-49")])
        self.assertEqual(shared["parents"], original["parents"])
        self.assertEqual((len(shared["links"]), len(shared["files"])), (2, 1))
        self.assertNotIn("SYN-VSSC-INV-E01-12", shared["parents"])
        orphan = T.link_extension({"text": "Tender No. E09/77 extended", "bytes": b"synthetic"}, F.VSSC_PARENTS)
        self.assertEqual((orphan["links"], orphan["unconfirmed"]), ([], ["E09/77"]))

    def test_a_replay(self):
        self.assert_replay("b03-15", run_15, D15)


def run_g3():
    vssc = T.merge_links([T.link_extension(F.vssc_extension(), F.VSSC_PARENTS, listed_under=p)
                          for p in ("SYN-VSSC-INV-E02-41", "SYN-VSSC-INV-E03-49")])
    rail = T.link_rail_documents([F.byculla_meeting(), F.byculla_meeting("recompressed")])
    return {"vssc": vssc, "rail": rail}


class TestGroupB03_3(B03Case):
    """B03-3 One VSSC file keeps two tender links; two rail files make one event and one invitation."""

    def test_group_check(self):
        out = run_g3()
        self.assertEqual((len(out["vssc"]["files"]), len(out["vssc"]["links"])), (1, 2))
        self.assertEqual((out["rail"]["event_count"], out["rail"]["document_count"], len(out["rail"]["invitations"])),
                         (1, 2, 1))
        self.assert_replay("b03-g3", run_g3, DG3)
