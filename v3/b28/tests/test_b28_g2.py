"""B28 group 2 (Mizoram): A, B and A-prime runs on the invitation filter, supply lines, suppliers, copies and labels."""
from v3.b28 import fixtures as F
from v3.b28 import mizoram as Z
from v3.b28.common import diff, digest
from v3.b28.tests.base import B28Case

D06 = "8b99eda96967db1190f820867f1decce0e541647d5482c423419751193e9e4a8"
D07 = "afa4e5e763d074d62f1ff4947b449af23d3d8d419fd474fd5082258292939d4e"
D08 = "8f3e76da813a85cc9595bf43020a01912a64e946d4040c8dca10bed091332fe1"
D09 = "e6a2b2faea9397419e24ee7a177573e919eb2d7480f55d30eaf40daefdd488cb"
D10 = "d35348cdc971d0d43a6a29d6cbcaf926da4a003d99f0c7b49898f162f0d0c5db"
DG2 = "52ad9d443dbd8461a4a94b02442fbb2093d5f5060979c85ff0a98218cb387620"
T19 = "SYN-EE/AWD/T-19/2026-27"
PWD1 = "SYN-MZ-PWD-AWD|SYN-EE/AWD/T-19/2026-27|1"
PWD2 = "SYN-MZ-PWD-AWD|SYN-EE/AWD/T-19/2026-27|2"
DHS1 = "SYN-MZ-DHS|SYN-DHS/MZ/SUP-04/2026-27|1"


def run_06(circular=False):
    return Z.admit_to_sample(F.mz_notices(circular))


def run_07(line2=("150", "boxes")):
    return Z.read_supply(F.mz_supply(line2))


def run_08(shared=False):
    return Z.read_orders(F.mz_orders(shared), F.MZ_DIRECTORY, F.MZ_UTILITIES)


def run_09(short_name=False):
    return Z.merge_council_copies(F.mz_council_originals(), F.mz_district_copies(short_name),
                                  F.MZ_COUNCIL_ALIASES, F.MZ_COUNCILS)


def run_10(english=False):
    return Z.amendment_changes(F.mz_labels(english))


def run_g2(circular=False):
    return Z.group_check(F.mz_group(circular))


class TestB28_06(B28Case):
    """B28.06 A departmental circular without an invitation to bid stays outside the tender sample."""

    def test_a_original(self):
        out = run_06()
        self.assertEqual([(s["id"], s["ref"]) for s in out["sample"]],
                         [("MZ-1", T19), ("MZ-2", "SYN-DHS/MZ/SUP-04/2026-27")])
        self.assertEqual(out["excluded"], [{"id": "MZ-3", "reason": "no-filing-terms",
                                            "mentions": ["SYN-ICT/MZ/EOI-02/2026-27"]}])
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        original = run_06()
        out = run_06(circular=True)
        self.assertTrue(Z.FILING.search(F.mz_notices(True)[3]["text"]))
        self.assertEqual(out["excluded"][-1], {"id": "MZ-CIRC-1", "reason": "no-invitation-to-bid", "mentions": [T19]})
        self.assertEqual((out["sample"], out["count"]), (original["sample"], 2))
        self.assertEqual(out["excluded"][0], original["excluded"][0])

    def test_a_replay(self):
        again = self.assert_replay("b28-06", run_06, D06, between=lambda: run_06(circular=True))
        self.assertEqual(again["count"], 2)


class TestB28_07(B28Case):
    """B28.07 Supply lines keep quantity and unit apart from the one stated estimate."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual([(l["qty"], l["unit"]) for l in out["lines"]], [(200, "boxes"), (150, "boxes"), (60, "pieces")])
        self.assertEqual(out["estimate"], {"raw": "₹ 18,50,000", "amount": "1850000", "currency": "INR"})
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        original = run_07()
        out = run_07(("3000", "pieces"))
        self.assertEqual(out["lines"][1], {"sl": 2, "item": "Surgical gloves, medium", "qty": 3000, "unit": "pieces"})
        self.assertEqual([out["lines"][0], out["lines"][2]], [original["lines"][0], original["lines"][2]])
        self.assertEqual(out["estimate"], original["estimate"])
        self.assertEqual(list(diff(original, out)), ["lines"])
        err = self.rejected(Z.read_supply, F.mz_supply(("3000", " ")))
        self.assertEqual((err.reason, err.detail), ("unit-missing", {"ref": "SYN-DHS/MZ/SUP-04/2026-27", "line": 2}))
        twice = F.mz_supply()
        twice["summary"] += " Estimated cost: ₹ 20,00,000"
        err = self.rejected(Z.read_supply, twice)
        self.assertEqual(err.reason, "estimate-not-single")

    def test_a_replay(self):
        again = self.assert_replay("b28-07", run_07, D07, between=lambda: run_07(("3000", "pieces")))
        self.assertEqual(again["units"], ["boxes", "pieces"])


class TestB28_08(B28Case):
    """B28.08 A roads division buying electricity keeps its buyer identity apart from the energy supplier."""

    def test_a_original(self):
        out = run_08()
        self.assertEqual(out["rows"][0]["buyer"], {"office": "SYN-MZ-PWD-RD-AIZN", "agency": "SYN-MZ-PWD"})
        self.assertEqual(out["rows"][0]["supplier"], {"name": F.MZ_POWER, "class": "energy-utility", "agency": "SYN-MZ-PED"})
        self.assertEqual(out["suppliers"][F.MZ_POWER], ["MZ-O1"])
        self.assertEqual(sorted(out["buyers"]), ["SYN-MZ-PED-STORES", "SYN-MZ-PWD-RD-AIZN", "SYN-MZ-PWD-RD-LUN"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        out = run_08(shared=True)
        self.assertEqual(out["suppliers"][F.MZ_POWER], ["MZ-O1", "MZ-O2"])
        self.assertEqual(out["rows"][1]["buyer"], {"office": "SYN-MZ-PWD-RD-LUN", "agency": "SYN-MZ-PWD"})
        self.assertEqual(out["buyers"], original["buyers"])
        self.assertEqual(out["buyers"]["SYN-MZ-PED-STORES"], ["MZ-O3"])
        self.assertEqual([out["rows"][0], out["rows"][2]], [original["rows"][0], original["rows"][2]])
        orders = F.mz_orders(True)
        orders[2]["supplier"] = {"name": F.MZ_POWER, "role_on_order": "supplier", "supplies": "electricity"}
        err = self.rejected(Z.read_orders, orders, F.MZ_DIRECTORY, F.MZ_UTILITIES)
        self.assertEqual((err.reason, err.detail), ("buyer-is-supplier", {"order": "MZ-O3"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-08", run_08, D08, between=lambda: run_08(shared=True))
        self.assertEqual(again["buyer_agencies"], ["SYN-MZ-PED", "SYN-MZ-PWD"])


class TestB28_09(B28Case):
    """B28.09 A district copy under a shortened council name counts once under the council's purchasing office."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual((out["count"], out["per_office"]), (2, {"SYN-MZ-LADC-ENGG": 1, "SYN-MZ-MADC-ENGG": 1}))
        self.assertEqual([s["role"] for s in out["opportunities"][0]["sources"]], ["council-original"])
        self.assertEqual([s["role"] for s in out["opportunities"][1]["sources"]], ["council-original", "district-copy"])
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(short_name=True)
        self.assertEqual((out["count"], out["per_office"], out["review"]), (2, original["per_office"], []))
        self.assertEqual(out["opportunities"][0]["sources"],
                         [{"url": F.MZ_COUNCIL + "/ladc/t-08", "role": "council-original",
                           "printed_as": "SYN Lai Autonomous District Council"},
                          {"url": F.MZ_DISTRICT + "/lawngtlai/t-08", "role": "district-copy", "printed_as": "SYN LADC"}])
        self.assertEqual(out["opportunities"][1], original["opportunities"][1])
        late = F.mz_district_copies(True)
        late[1]["issued_on"] = "2026-11-09"
        moved = Z.merge_council_copies(F.mz_council_originals(), late, F.MZ_COUNCIL_ALIASES, F.MZ_COUNCILS)
        self.assertEqual(moved["review"], [{"id": "MZ-DC-1", "reason": "no-council-original"}])
        unknown = Z.merge_council_copies(F.mz_council_originals(), F.mz_district_copies(True), {}, F.MZ_COUNCILS)
        self.assertEqual(unknown["review"], [{"id": "MZ-DC-1", "reason": "signing-office-unknown"}])

    def test_a_replay(self):
        again = self.assert_replay("b28-09", run_09, D09, between=lambda: run_09(short_name=True))
        self.assertEqual(again["count"], 2)


class TestB28_10(B28Case):
    """B28.10 Mizo and English labels citing the same revision resolve to one change."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(sorted(out["changes"]), [DHS1, PWD1, PWD2])
        self.assertEqual(out["changes"][PWD1]["renderings"], {"lus": "Tihdanglamna No. 1"})
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        original = run_10()
        out = run_10(english=True)
        self.assertEqual(out["count"], 3)
        self.assertEqual(out["changes"][PWD1]["renderings"], {"lus": "Tihdanglamna No. 1", "en": "Corrigendum-1"})
        self.assertEqual([s["label"] for s in out["changes"][PWD1]["sources"]], ["MZ-L1", "MZ-L4"])
        self.assertEqual(out["changes"][PWD2], original["changes"][PWD2])
        self.assertEqual(out["changes"][DHS1], original["changes"][DHS1])
        labels = F.mz_labels(True)
        labels.append(dict(labels[3], id="MZ-L5", label="Addendum-1"))
        err = self.rejected(Z.amendment_changes, labels)
        self.assertEqual((err.reason, err.detail), ("rendering-conflict", {"key": PWD1, "lang": "en"}))

    def test_a_replay(self):
        again = self.assert_replay("b28-10", run_10, D10, between=lambda: run_10(english=True))
        self.assertEqual(again["count"], 3)


class TestGroupB28_2(B28Case):
    """B28-2 Notices lacking an invitation never become opportunities, and labels citing them stay orphaned."""

    def test_group_check(self):
        original = run_g2()
        self.assertEqual(original["opportunities"], ["MZ-1", "MZ-2"])
        self.assertEqual(original["changes"], {"MZ-1": [PWD1, PWD2], "MZ-2": [DHS1]})
        changed = run_g2(circular=True)
        self.assertEqual(changed["opportunities"], original["opportunities"])
        self.assertEqual(changed["changes"], original["changes"])
        self.assertEqual(changed["excluded"][-1]["id"], "MZ-CIRC-1")
        self.assertEqual(changed["orphaned_changes"], ["SYN-MZ-PWD-AWD|SYN-PWD/CIRC-41/2026|1"])
        self.assertEqual(sorted(diff(original, changed)), ["excluded", "orphaned_changes"])
        self.assert_replay("b28-g2", run_g2, DG2, between=lambda: run_g2(circular=True))
