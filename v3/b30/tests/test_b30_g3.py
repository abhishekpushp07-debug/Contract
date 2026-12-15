"""B30 group 3 (drift alarms): A, B and A-prime runs on field loss, page drops, snapshots, corrections and shells."""
from v3.b30 import alarms as A
from v3.b30 import fixtures as F
from v3.b30.common import digest, review_record
from v3.b30.tests.base import B30Case

D11 = "e83b20a5be2df975c7c11fd801b475eaec6ec13708a3d62fa156edf40848e29b"
D12 = "7225373b29d0e9ec0108349c2707452ea57def225e22b176d0ae08f265ca61e6"
D13 = "a3f3650892dee5e29d45bf913008dd2dda60a2439fc6d8261d20a2b81c13cc9f"
D14 = "d0c93ecd186f7ab8ca555b0b491fa5d782a76269414a13e5805820571648038a"
D15 = "920ae3de5df34e05561a7350f2c3e9e9a3045936084d437e1ec6f108a8da743a"
DG3 = "74b4c7010f6f93b596f65890606a33f3fa7af5526e72accdcfbe30251aec11a6"


def run_11(renamed=False):
    return [A.field_loss(F.accepted_scan(), F.candidate_scan(renamed), F.BR_COLUMNS),
            A.field_loss(*F.sibling_loss_inputs(), F.BR_COLUMNS)]


def run_12(collapsed=False):
    return [A.page_drop(F.paging(collapsed), F.PAGE_HISTORY), A.page_drop(*F.sibling_paging())]


def run_13(newer=False):
    return [A.stale_snapshots(F.snapshots(), F.issuer_board(newer)),
            A.stale_snapshots(F.snapshots(changing=True), F.sibling_board())]


def run_14(zero=False):
    return [A.correction_volume(F.MP_ROUTE, F.MP_HISTORY, F.corrections(zero)),
            A.correction_volume("SYN-MP-DISTRICT-BOARD", [0, 0, 1, 0], [])]


def run_15(kind="zero"):
    return A.interpret_register(F.register_pages(kind), F.GJ_PREVIOUS, F.REGISTER_HEADER)


def run_g3(redesign=False):
    return A.group_check(F.g3_fixture(redesign))


class TestB30_11(B30Case):
    """B30.11 A renamed deadline column with widespread blanks goes to review before any prior cutoff disappears."""

    def test_a_original(self):
        out = run_11()
        self.assertEqual((out[0]["decision"], out[0]["replaced"]), ("accept", ["SYN/BR/RCD/2026/0103"]))
        self.assertEqual(out[0]["deadlines"]["SYN/BR/RCD/2026/0103"], "2026-12-25 15:00")
        self.assertEqual(out[1]["decision"], "accept")
        self.assertEqual(digest(out), D11)

    def test_b_changed(self):
        original = run_11()
        out = run_11(renamed=True)
        self.assertEqual(out[0]["decision"], "review")
        self.assertEqual(out[0]["reasons"], [
            {"field": "deadline", "reason": "column-missing", "column": "Bid Submission End Date"},
            {"field": "deadline", "reason": "nonblank-drop", "accepted": 1.0, "candidate": 0.0}])
        self.assertEqual(out[0]["deadlines"], {r["ref"]: r["deadline"] for r in F.accepted_scan()["rows"]})
        self.assertEqual(out[0]["replaced"], [])
        self.assertEqual(out[0]["rates"]["title"], original[0]["rates"]["title"])
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b30-11", run_11, D11)
        self.assertEqual(len(again[0]["deadlines"]), 5)


class TestB30_12(B30Case):
    """B30.12 An unexplained drop from five pages to one with unchanged hits holds the scan."""

    def test_a_original(self):
        out = run_12()
        self.assertEqual((out[0]["decision"], out[0]["pages"]), ("accept", {"observed": 5, "expected": 5,
                                                                            "history_median": 5}))
        self.assertEqual(out[1]["decision"], "accept")
        self.assertEqual(digest(out), D12)

    def test_b_changed(self):
        original = run_12()
        out = run_12(collapsed=True)
        self.assertEqual(out[0]["decision"], "hold")
        self.assertEqual(out[0]["reasons"], ["pages-below-declared-total", "rows-below-total-hits",
                                             "drop-to-one-page-vs-history"])
        self.assertEqual(out[0]["rows"], {"observed": 10, "declared": 47})
        self.assertEqual(out[1], original[1])

    def test_a_replay(self):
        again = self.assert_replay("b30-12", run_12, D12)
        self.assertEqual(again[0]["rows"]["observed"], 47)


class TestB30_13(B30Case):
    """B30.13 Three identical snapshots go to review once the issuer board shows a newer reference."""

    def test_a_original(self):
        out = run_13()
        self.assertEqual((out[0]["decision"], out[0]["identical_run"], out[0]["newer_on_board"]),
                         ("unchanged-confirmed", 3, []))
        self.assertEqual(out[1]["decision"], "changing")
        self.assertEqual(digest(out), D13)

    def test_b_changed(self):
        original = run_13()
        out = run_13(newer=True)
        self.assertEqual((out[0]["decision"], out[0]["newer_on_board"]), ("review", ["SYN/WB/PWD/2026/0019"]))
        self.assertEqual(out[0]["snapshot"], original[0]["snapshot"])
        self.assertEqual(out[1], original[1])
        # A board reference dated before the identical run (from 2026-12-08) and absent from the portal is not newer.
        older = {"ref": "SYN/WB/PWD/2026/0007", "dated": "2026-11-20"}
        quiet = F.issuer_board()
        quiet["refs"].append(older)
        self.assertEqual(A.stale_snapshots(F.snapshots(), quiet), original[0])
        both = F.issuer_board(newer=True)
        both["refs"].append(older)
        mixed = A.stale_snapshots(F.snapshots(), both)
        self.assertEqual((mixed["decision"], mixed["newer_on_board"]), ("review", ["SYN/WB/PWD/2026/0019"]))

    def test_a_replay(self):
        again = self.assert_replay("b30-13", run_13, D13)
        self.assertEqual(again[0]["decision"], "unchanged-confirmed")


class TestB30_14(B30Case):
    """B30.14 Zero corrections on a normally active route hold clearance for an independent board check."""

    def test_a_original(self):
        out = run_14()
        self.assertEqual((out[0]["decision"], out[0]["unique"], out[0]["history_median"]), ("clear", 5, 6.0))
        self.assertEqual((out[1]["decision"], out[1]["active"]), ("clear", False))
        self.assertEqual(digest(out), D14)

    def test_b_changed(self):
        original = run_14()
        out = run_14(zero=True)
        self.assertEqual((out[0]["decision"], out[0]["unique"]), ("hold", 0))
        self.assertEqual(out[0]["check"], {"board": "second-official-board", "status": "required"})
        self.assertEqual(out[1], original[1])
        board = {"id": "SYN-MP-PWD-BOARD", "corrections": ["SYN/MP/CORR/2026/0006"]}
        checked = A.correction_volume(F.MP_ROUTE, F.MP_HISTORY, [], board)
        self.assertEqual((checked["decision"], checked["check"]["missed"]), ("hold", ["SYN/MP/CORR/2026/0006"]))
        quiet = A.correction_volume(F.MP_ROUTE, F.MP_HISTORY, [], {"id": "SYN-MP-PWD-BOARD", "corrections": []})
        self.assertEqual(quiet["decision"], "clear-after-independent-check")

    def test_a_replay(self):
        again = self.assert_replay("b30-14", run_14, D14)
        self.assertEqual(again[0]["check"], None)


class TestB30_15(B30Case):
    """B30.15 A sign-in page or a scan missing pages is held by reason and never empties the stored register."""

    def test_a_original(self):
        out = run_15()
        self.assertEqual((out["decision"], out["register"], out["replaced"]), ("accept", [], True))
        self.assertEqual(digest(out), D15)

    def test_b_changed(self):
        out = run_15("login")
        self.assertEqual(out["decision"], "quarantine")
        self.assertEqual(out["quarantine"], [{"reason": "session-shell", "pages": ["R1:p1"]}])
        self.assertEqual((out["register"], out["count"], out["replaced"]), (F.GJ_PREVIOUS, 3, False))
        partial = run_15("partial")
        self.assertEqual(partial["quarantine"], [{"reason": "partial-scan", "pages": ["R2:p1", "R2:p2"]}])
        self.assertEqual(partial["register"], F.GJ_PREVIOUS)
        self.assertEqual(run_15("full")["register"], F.GJ_PREVIOUS + ["SYN/GJ/RB/2026/0204"])

    def test_a_replay(self):
        again = self.assert_replay("b30-15", run_15, D15)
        self.assertEqual(again["count"], 0)


class TestGroupB30_3(B30Case):
    """B30-3 A redesigned portal that trips the drift alarms keeps every stored tender in place."""

    def test_group_check(self):
        normal = run_g3()
        self.assertEqual((normal["alarms"], normal["decision"]), ([], "accept"))
        out = run_g3(redesign=True)
        self.assertEqual(out["alarms"], ["correction-gap", "field-loss", "page-drop", "register-quarantine",
                                         "stale-snapshot"])
        self.assertEqual((out["decision"], out["register"]), ("review", F.GJ_PREVIOUS))
        self.assertEqual(out["deadlines"], {r["ref"]: r["deadline"] for r in F.accepted_scan()["rows"]})
        only_layout = F.g3_fixture()
        only_layout["register_pages"] = F.register_pages("redesign")
        alone = A.group_check(only_layout)
        self.assertEqual((alone["alarms"], alone["register"]), (["register-quarantine"], F.GJ_PREVIOUS))
        zero_page = F.g3_fixture(redesign=True)
        zero_page["register_pages"] = F.register_pages("zero")
        hidden = A.group_check(zero_page)
        self.assertEqual((hidden["alarms"], hidden["register"]),
                         (["correction-gap", "field-loss", "page-drop", "stale-snapshot"], F.GJ_PREVIOUS))
        record = review_record("B30-3", normal, out)
        self.assertEqual(record["changed"], ["alarms", "deadlines", "decision", "details", "register"])
        again = self.assert_replay("b30-g3", run_g3, DG3)
        self.assertEqual(len(again["register"]), 4)
