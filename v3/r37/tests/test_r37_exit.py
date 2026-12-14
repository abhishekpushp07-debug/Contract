"""R37 exit (offline stand-in): trace the archive's NIT-04 lot 02 deadline change from pinned issuer
revisions through store, search card, detail and API; recompute only lot 02; roll back on demand."""
import os
import tempfile
import unittest

from indexing import archive_revision, index_projection

from v3.r37 import fixtures as F
from v3.r37 import publication as P
from v3.r37 import requirements as R
from v3.r37 import schedule as S
from v3.r37.core import digest
from v3.r37.reuse import milestone_lots

TENDER = "bsbccl-nit04-2026"
PINS = [("01", 1), ("02", 1), ("02", 2), ("02", 3)]  # founding notice, 26 May and 13 June corrigenda


def pin(lot, version):
    row = archive_revision(TENDER, lot, version)
    return {"id": f"{TENDER}/{lot}/v{version}", "tender": TENDER, "lot": lot, "seq": version,
            "deadline": row["deadline"], "citation": row["evidence"]["citation"]}


def surfaces(store, index, lot):
    api = store.effective(TENDER, lot)
    out = P.render(TENDER, lot, api["deadline"])
    out["card"] = P.render(TENDER, lot, index.rows[(TENDER, lot)]["deadline"])["card"]
    return out


def requirements_and_dates(recomputed):
    """R37-exit Calendar and experience terms per lot; record every recomputed item."""
    cal = S.Calendar()
    groups = {}
    for lot in ("01", "02"):
        first = pin(lot, 1)
        cal.found(TENDER, lot, "submission", first["deadline"], "NIT", F.cite("NIT", first["citation"], "BSBCCL"))
        groups[lot] = {"clause": "experience", "op": "AND", "branches": {
            "pcc_rcc": {"quantity": None, "unit": "m3", "citation": "NIT (not transcribed, synthetic)"},
            "flooring": {"quantity": None, "unit": "m2", "citation": "NIT (not transcribed, synthetic)"}}}
    untouched = digest([{k: v for k, v in cal.view().items() if "/01/" in k}, groups["01"]])
    for version in (2, 3):
        p = pin("02", version)
        S.apply_extension(cal, {"id": f"C{version - 1}", "tender": TENDER, "lot": "02", "value": p["deadline"],
                                "verified": True, "predecessor": cal.current(TENDER, "02", "submission")["id"],
                                "citation": F.cite(f"C{version - 1}", p["citation"], "BSBCCL")})
        recomputed.append(("02", "submission", p["deadline"]))
    c2 = pin("02", 3)["citation"]
    cal.found(TENDER, "02", "technical_opening", "2026-06-23T15:00", "C2", F.cite("C2", c2 + " item 2", "BSBCCL"))
    recomputed.append(("02", "technical_opening", "2026-06-23T15:00"))
    for branch, qty in (("pcc_rcc", "1462.40"), ("flooring", "2399.91")):
        groups["02"] = R.patch_branch(groups["02"], {"clause": "experience", "branch": branch, "field": "quantity",
                                                     "value": qty, "order": "C2", "citation": c2})
        recomputed.append(("02", "experience:" + branch, qty))
    after = digest([{k: v for k, v in cal.view().items() if "/01/" in k}, groups["01"]])
    return cal, groups, untouched == after


def run(root, name):
    store, index, cache = P.Store(), P.SearchIndex(), P.TaggedCache()
    for lot, title in (("01", "Madrasa"), ("02", "Museum")):
        index.seed(TENDER, lot, f"{TENDER}#{lot}", title)
    commits = [store.commit(pin(lot, v)) for lot, v in PINS[:3]]
    for e in store.events(pending_only=True):
        index.consume(store, e)
    keys = [(TENDER, "01"), (TENDER, "02")]
    prime = cache.get("detail:02", lambda: (store.effective(TENDER, "02")["deadline"],
                                            ["rev:" + store.effective(TENDER, "02")["id"]]))
    commits.append(store.commit(pin("02", 3)))
    ev = store.events(pending_only=True)[0]
    expired = P.on_committed(cache, store, ev)
    consumed = index.consume(store, ev)
    detail = cache.get("detail:02", lambda: (store.effective(TENDER, "02")["deadline"],
                                             ["rev:" + store.effective(TENDER, "02")["id"]]))
    eff = store.effective(TENDER, "02")
    pair = P.deadline_pair(eff, store.revision(eff["predecessor"]))
    checks = {lot: P.compare_surfaces({"lot": lot, "deadline": pin(lot, v)["deadline"]}, surfaces(store, index, lot))
              for lot, v in (("01", 1), ("02", 3))}
    recomputed = []
    cal, groups, lot01_untouched = requirements_and_dates(recomputed)
    archive = index_projection(dict(revisions=[archive_revision(TENDER, lot, v) for lot, v in PINS]),
                               database=os.path.join(root, name + ".sqlite"))
    replayed = [index.consume(store, e) for e in store.events()]
    # Rollback: revert the affected projection and flag the deadline for confirmation.
    reverted = store.rollback(TENDER, "02", "issuer_unconfirmed")
    back = index.consume(store, store.events(pending_only=True)[0])
    after_rollback = {"api": store.effective(TENDER, "02"), "card": index.rows[(TENDER, "02")],
                      "state": P.surface_state(store, index, TENDER, "02"), "lot01": store.effective(TENDER, "01")}
    return {"commits": commits, "prime": prime, "expired": expired, "consumed": consumed, "detail": detail,
            "pair": [(r["label"], r["text"]) for r in pair], "checks": checks, "recomputed": recomputed,
            "lot01_untouched": lot01_untouched, "calendar": cal.view(), "groups": groups,
            "archive": {d["lot"]: (d["revision"], d["deadline"]) for d in archive["documents"]},
            "archive_writes": [w["status"] for w in archive["writes"]], "replayed": replayed,
            "reverted": reverted, "back": back, "after_rollback": after_rollback,
            "events": [e["event"] for e in store.events()], "milestones": milestone_lots()}


class TestExitR37(unittest.TestCase):
    """R37-exit Deadline change on lot 02 reaches API, card and detail; only lot 02 recomputes; rollback flags it."""

    def test_exit(self):
        with tempfile.TemporaryDirectory() as root:
            got = run(root, "first")
            self.assertEqual(got["commits"], ["committed"] * 4)
            self.assertEqual((got["prime"], got["expired"], got["consumed"], got["detail"]),
                             ("2026-06-15T15:00", ["detail:02"], [("02", "upserted")], "2026-06-22T15:00"))
            self.assertEqual(got["pair"], [("Previous deadline", "15 Jun 2026, 15:00 IST"),
                                           ("Revised deadline", "22 Jun 2026, 15:00 IST")])
            self.assertEqual({lot: (c["agree"], c["mismatches"]) for lot, c in got["checks"].items()},
                             {"01": (True, []), "02": (True, [])})
            self.assertEqual(got["recomputed"], [("02", "submission", "2026-06-15T15:00"),
                                                 ("02", "submission", "2026-06-22T15:00"),
                                                 ("02", "technical_opening", "2026-06-23T15:00"),
                                                 ("02", "experience:pcc_rcc", "1462.40"),
                                                 ("02", "experience:flooring", "2399.91")])
            self.assertTrue(got["lot01_untouched"])
            self.assertEqual({k: v["value"]["utc"] for k, v in got["calendar"].items()},
                             {f"{TENDER}/01/submission": "2026-06-10T09:30:00Z",
                              f"{TENDER}/02/submission": "2026-06-22T09:30:00Z",
                              f"{TENDER}/02/technical_opening": "2026-06-23T09:30:00Z"})
            self.assertEqual(got["archive"], {"01": (1, "2026-06-10T15:00"), "02": (3, "2026-06-22T15:00")})
            self.assertEqual(got["archive_writes"], ["indexed", "indexed", "indexed", "indexed"])
            self.assertTrue(all(s == "stale" for batch in got["replayed"] for _, s in batch))
            self.assertEqual(got["milestones"]["02"]["technical_opening"], "2026-06-23T15:00")
            self.assertEqual(got["milestones"]["01"]["submission"], ["2026-06-10T15:00"])
            # Rollback reverts only lot 02 and flags it; lot 01 keeps its founding revision.
            self.assertEqual((got["reverted"], got["back"]), (f"{TENDER}/02/v2", [("02", "upserted")]))
            rb = got["after_rollback"]
            self.assertEqual((rb["api"]["deadline"], rb["api"]["flag"], rb["card"]["deadline"], rb["card"]["flag"]),
                             ("2026-06-15T15:00", "needs_confirmation", "2026-06-15T15:00", "needs_confirmation"))
            self.assertEqual((rb["state"]["state"], rb["lot01"]["id"], rb["lot01"]["flag"]),
                             ("consistent", f"{TENDER}/01/v1", None))
            self.assertEqual(len(got["events"]), 5)
            # Replay the untouched original on fresh state: same digest and the same five events.
            again = run(root, "again")
            self.assertEqual(digest(again), digest(got))

    @unittest.skipUnless(os.environ.get("RUN_BROWSER") == "1", "browser observation is opt-in (RUN_BROWSER=1)")
    def test_site(self):
        from v3.r37.site import observe
        seen = observe()
        for lot, version in (("02", 3), ("01", 1)):
            v = seen[lot]
            got = P.compare_surfaces({"lot": lot, "deadline": pin(lot, version)["deadline"]},
                                     {"api": v["api"], "card": v["card"], "detail": v["detail"]})
            self.assertEqual((v["status"], got["agree"], got["mismatches"]), (200, True, []))
        self.assertEqual([[(t["label"], t["datetime"]) for t in row] for row in seen["02"]["history"]],
                         [[("From", "2026-06-10T15:00"), ("To", "2026-06-15T15:00")],
                          [("From", "2026-06-15T15:00"), ("To", "2026-06-22T15:00")]])
        self.assertEqual(seen["01"]["history"], [])


if __name__ == "__main__":
    unittest.main()
