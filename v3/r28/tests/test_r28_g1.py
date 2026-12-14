"""R28 group 1 (authority selection): A, B and A-prime runs on synthetic authorities and notices."""
import unittest

from v3.r28 import authority as A
from v3.r28 import engine as E
from v3.r28 import fixtures as F
from v3.r28.core import Rejected, digest
from v3.r28.decision import Filters

ZONE = "East Central Railway, Danapur Division, Engineering Department"


class TestR28_01(unittest.TestCase):
    """R28.01 National is rendered above State whatever order the authority data arrives in."""

    def run_original(self):
        groups = A.authority_groups(F.authorities())
        return groups, A.phone_lines(groups)

    def test_a_original(self):
        groups, lines = self.run_original()
        self.assertEqual([g["heading"] for g in groups], ["National", "State"])
        self.assertEqual(lines[0], "National")
        self.assertEqual(lines.index("State"), 4)
        self.assertEqual([name for name, _ in groups[0]["items"]],
                         ["Central Public Works Department", ZONE, "Indian Railways"])
        self.assertEqual(lines[2], "  East Central Railway, Danapur…")
        self.assertTrue(all(len(line) <= A.PHONE_COLUMNS for line in lines))

    def test_b_changed(self):
        base, base_lines = self.run_original()
        reversed_input = list(reversed(F.authorities()))
        self.assertEqual(reversed_input[0]["level"], "state")
        groups = A.authority_groups(reversed_input)
        lines = A.phone_lines(groups)
        self.assertEqual([g["heading"] for g in groups][:2], ["National", "State"])
        self.assertEqual(lines[0], "National")
        self.assertEqual(lines, base_lines)
        # Sibling: the State group's members are untouched by the reversal.
        self.assertEqual(groups[1], base[1])
        self.assertEqual(len(groups[1]["items"]), 4)
        with self.assertRaises(Rejected) as refused:
            A.authority_groups(F.authorities() + [{"id": "x", "name": "Ward office", "level": "municipal"}])
        self.assertEqual(refused.exception.reason, "unknown_authority_level")

    def test_a_replay(self):
        first = self.run_original()
        A.authority_groups(list(reversed(F.authorities())))
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again[1]), 9)


class TestR28_02(unittest.TestCase):
    """R28.02 The picker reads Department; a selected railway zone fills only the value element."""

    def run_original(self):
        return A.picker_view("auth-cpwd", F.registry())

    def test_a_original(self):
        view = self.run_original()
        self.assertEqual((view["label"], view["accessible_name"]), ("Department", "Department"))
        self.assertEqual(view["value"], "Central Public Works Department")
        self.assertEqual(view["shown"], view["value"])

    def test_b_changed(self):
        base = self.run_original()
        view = A.picker_view("auth-ir-zone", F.registry())
        self.assertEqual((view["label"], view["accessible_name"]), ("Department", "Department"))
        self.assertEqual(view["value"], ZONE)
        self.assertEqual(view["title"], ZONE)
        self.assertEqual(view["shown"], "East Central Railway, Danapur D…")
        self.assertEqual(len(view["shown"]), 32)
        self.assertNotIn(ZONE, (view["label"], view["accessible_name"]))
        # Siblings: the empty picker and the earlier CPWD view are unchanged.
        self.assertEqual(A.picker_view(None, F.registry())["value"], "All departments")
        self.assertEqual(digest(self.run_original()), digest(base))
        with self.assertRaises(Rejected) as refused:
            A.picker_view("auth-missing", F.registry())
        self.assertEqual(refused.exception.reason, "unknown_authority")

    def test_a_replay(self):
        first = self.run_original()
        A.picker_view("auth-ir-zone", F.registry())
        self.assertEqual(digest(self.run_original()), digest(first))


class TestR28_03(unittest.TestCase):
    """R28.03 CPWD and Indian Railways aliases retrieve the same notices as the full names."""

    def run_original(self):
        return A.run_saved({"department": "Central Public Works Department"}, F.g1_notices(), F.registry())

    def test_a_original(self):
        self.assertEqual(self.run_original(), ["CPWD-BR-03", "CPWD-DL-04"])
        self.assertEqual(A.run_saved({"department": "Indian Railways"}, F.g1_notices(), F.registry()),
                         ["RLY-BR-01", "RLY-UP-02"])

    def test_b_changed(self):
        base = self.run_original()
        railway = A.run_saved({"department": "Indian Railways"}, F.g1_notices(), F.registry())
        self.assertEqual(A.run_saved({"department": "CPWD"}, F.g1_notices(), F.registry()), base)
        self.assertEqual(A.run_saved({"department": " cpwd "}, F.g1_notices(), F.registry()), base)
        for alias in ("IR", "Railways", "indian railways"):
            self.assertEqual(A.run_saved({"department": alias}, F.g1_notices(), F.registry()), railway)
        # Sibling: railway results are unchanged by the CPWD substitution and the unverified notice stays out.
        self.assertEqual(railway, ["RLY-BR-01", "RLY-UP-02"])
        self.assertNotIn("CPWD-UNV-06", base)
        for guess in ("CPW", "Central", "Railway"):
            with self.assertRaises(Rejected) as refused:
                A.resolve_department(guess, F.registry())
            self.assertEqual(refused.exception.reason, "unknown_department")

    def test_a_replay(self):
        first = self.run_original()
        A.run_saved({"department": "CPWD"}, F.g1_notices(), F.registry())
        again = self.run_original()
        self.assertEqual(again, first)
        self.assertEqual(len(again), len(set(again)))


class TestR28_04(unittest.TestCase):
    """R28.04 Portal shortcuts never add to the verified notice count."""

    def run_original(self):
        hits = A.select(F.g1_notices(), F.registry(), department="Indian Railways", state="Delhi")
        return A.result_page(hits, [F.portal("Railway procurement portal", "rail-portal")])

    def test_a_original(self):
        page = self.run_original()
        self.assertEqual((page["notices"], page["count"], len(page["shortcuts"])), ([], 0, 1))

    def test_b_changed(self):
        base = self.run_original()
        hits = A.select(F.g1_notices(), F.registry(), department="Indian Railways", state="Delhi")
        page = A.result_page(hits, [F.portal("Railway procurement portal", "rail-portal"),
                                    F.portal("Works procurement portal", "works-portal")])
        self.assertEqual((page["notices"], page["count"]), ([], 0))
        self.assertEqual([s["url"] for s in page["shortcuts"]],
                         ["https://rail-portal.invalid/", "https://works-portal.invalid/"])
        # Sibling: a search with verified results keeps its own count; shortcuts there add nothing either.
        cpwd = A.result_page(A.select(F.g1_notices(), F.registry(), department="CPWD"),
                             [F.portal("Works procurement portal", "works-portal")])
        self.assertEqual((cpwd["notices"], cpwd["count"]), (["CPWD-BR-03", "CPWD-DL-04"], 2))
        self.assertEqual(digest(self.run_original()), digest(base))
        with self.assertRaises(Rejected) as refused:
            A.result_page({}, [{"kind": "notice", "id": "N9", "label": "looks like a result"}])
        self.assertEqual(refused.exception.reason, "shortcut_not_navigation")

    def test_a_replay(self):
        first = self.run_original()
        A.result_page({}, [F.portal("a", "a"), F.portal("b", "b")])
        again = self.run_original()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["shortcuts"]), 1)


class TestR28_05(unittest.TestCase):
    """R28.05 National scope AND lot work state: Bihar keeps national railway works located in Bihar."""

    def run_original(self):
        return A.select(F.g1_notices(), F.registry(), scope="national", department="Indian Railways")

    def test_a_original(self):
        self.assertEqual(self.run_original(), {"RLY-BR-01": ["01"], "RLY-UP-02": ["01"]})

    def test_b_changed(self):
        base = self.run_original()
        both = A.select(F.g1_notices(), F.registry(), scope="national", department="Indian Railways", state="Bihar")
        self.assertEqual(both, {"RLY-BR-01": ["01"]})
        self.assertEqual(sorted(A.select(F.g1_notices(), F.registry(), scope="national", state="Bihar")),
                         ["CPWD-BR-03", "RLY-BR-01"])
        # The same through the filter state and combined query: Bihar is added, National stays selected.
        chosen = Filters({"scope": "national", "department": "Indian Railways"}).set(state="Bihar")
        self.assertEqual(chosen.get("scope"), "national")
        self.assertEqual(E.search(F.g1_notices(), chosen, F.registry(), F.NOW)["ids"], ["RLY-BR-01"])
        # Siblings: the state authority's Bihar work is outside National; National alone is unchanged.
        self.assertNotIn("BCD-BR-05", A.select(F.g1_notices(), F.registry(), scope="national", state="Bihar"))
        self.assertEqual(self.run_original(), base)
        with self.assertRaises(Rejected) as refused:
            A.select(F.g1_notices(), F.registry(), scope="state:Bihar")
        self.assertEqual(refused.exception.reason, "unknown_scope")

    def test_a_replay(self):
        first = self.run_original()
        A.select(F.g1_notices(), F.registry(), scope="national", department="Indian Railways", state="Bihar")
        self.assertEqual(digest(self.run_original()), digest(first))


class TestGroupR28_1(unittest.TestCase):
    """R28-1 A railway tender in Bihar satisfies National and Bihar, separately and together."""

    def scenario(self):
        notices, registry = F.g1_notices(), F.registry()
        national = Filters({"scope": "national"})
        bihar = Filters({"state": "Bihar"})
        joint = Filters({"scope": "national", "state": "Bihar", "department": "Railways"})
        out = {name: E.search(notices, f, registry, F.NOW)["ids"]
               for name, f in (("national", national), ("bihar", bihar), ("joint", joint))}
        out["groups"] = [g["heading"] for g in A.authority_groups(list(reversed(F.authorities())))]
        out["picker"] = A.picker_view("auth-ir-zone", registry)["accessible_name"]
        out["count"] = A.result_page(A.select(notices, registry, scope="national", department="IR", state="Bihar"),
                                     [F.portal("Railway procurement portal", "rail-portal")])["count"]
        return out

    def test_group(self):
        first = self.scenario()
        self.assertIn("RLY-BR-01", first["national"])
        self.assertIn("RLY-BR-01", first["bihar"])
        self.assertEqual(first["joint"], ["RLY-BR-01"])
        self.assertEqual(first["national"], ["CPWD-BR-03", "CPWD-DL-04", "RLY-BR-01", "RLY-UP-02"])
        self.assertEqual(first["bihar"], ["BCD-BR-05", "CPWD-BR-03", "RLY-BR-01"])
        self.assertEqual((first["groups"], first["picker"], first["count"]), (["National", "State"], "Department", 1))
        # Replay the original unchanged: identical digest, no duplicate result.
        again = self.scenario()
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again["joint"]), len(set(again["joint"])))


if __name__ == "__main__":
    unittest.main()
