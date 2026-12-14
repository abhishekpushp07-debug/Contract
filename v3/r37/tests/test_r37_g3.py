"""R37 group 3 (file replacement): A, B and A-prime runs on synthetic BOQ workbooks and file references."""
import tempfile
import unittest

from v3.r37 import files as X
from v3.r37 import fixtures as F
from v3.r37.core import PrivateRecord, Rejected, digest

V1 = "1c33cf3c8a02a230cac899e508d01f9d223d6685e0153d18f00c9056292ffc7e"
V2 = "26f79f473728d0cd251e8c1f0698bb3fb3348b6412422fe4331805637b0f7fba"
NIT = "nit-digest-synthetic"


class TestR37_11(unittest.TestCase):
    """R37.11 A price change under the same schedule filename yields a distinct digest and re-extraction."""

    def test_a_original(self):
        got = X.content_identity(F.upload(F.boq()), F.upload(F.boq()))
        self.assertEqual(got, {"filename": "BOQ_Package3.xlsx", "same_name": True, "previous": V1, "replacement": V1,
                               "same_content": True, "decision": "reuse_fields"})
        with self.assertRaises(Rejected) as forged:
            X.content_identity(F.upload(F.boq()), F.upload(F.boq(rate2="425.00"), digest_override=V1))
        self.assertEqual(forged.exception.reason, "digest_unverified")

    def test_b_changed(self):
        drawings = {"filename": "DRG-7.pdf", "sha256": "drg-synthetic"}
        got = X.content_identity(F.upload(F.boq()), F.upload(F.boq(rate2="425.00")))
        self.assertEqual((got["same_name"], got["previous"], got["replacement"], got["decision"]),
                         (True, V1, V2, "re_extract"))
        self.assertEqual(X.content_identity(drawings, dict(drawings, bytes=b"", sha256=X.sha(b"")))["decision"],
                         "re_extract")
        self.assertEqual(F.upload(F.boq())["sha256"], V1)

    def test_a_replay(self):
        first = X.content_identity(F.upload(F.boq()), F.upload(F.boq()))
        X.content_identity(F.upload(F.boq()), F.upload(F.boq(rate2="425.00")))
        self.assertEqual(digest(X.content_identity(F.upload(F.boq()), F.upload(F.boq()))), digest(first))


class TestR37_12(unittest.TestCase):
    """R37.12 A single-rate edit on the second worksheet keeps other pages and sheets out of review."""

    def test_a_original(self):
        self.assertEqual(sorted(X.section_hashes(F.boq())), ["page:1", "sheet:Rates-1", "sheet:Rates-2", "sheet:Summary"])
        self.assertEqual(X.review_set(F.boq(), F.boq()), {"changed": [], "added": [], "removed": [], "cells": {}})

    def test_b_changed(self):
        old, new = F.boq(), F.boq(rate2="425.00")
        got = X.review_set(old, new)
        self.assertEqual(got, {"changed": ["sheet:Rates-2"], "added": [], "removed": [], "cells": {"sheet:Rates-2": ["D2"]}})
        a, b = X.section_hashes(old), X.section_hashes(new)
        for name in ("page:1", "sheet:Rates-1", "sheet:Summary"):
            self.assertEqual(a[name], b[name])
        self.assertEqual(X.changed_locators(old, new), ["Rates-2!D2"])

    def test_a_replay(self):
        first = X.section_hashes(F.boq())
        X.review_set(F.boq(), F.boq(rate2="425.00"))
        self.assertEqual(digest(X.section_hashes(F.boq())), digest(first))


class TestR37_13(unittest.TestCase):
    """R37.13 Only fields depending on the changed cell are extracted again."""

    def test_a_original(self):
        ex = X.Extractor(F.dependencies(), F.formulas())
        values, todo = ex.run(F.boq())
        self.assertEqual(values, {"item_1_amount": "30000.00", "item_2_amount": "18450.00", "item_2_freight": "20.50",
                                  "total": "48470.50", "work_name": "Package 3 bill of quantities (synthetic)"})
        self.assertEqual(len(ex.calls), 5)
        again, todo2 = ex.run(F.boq(), values, F.boq())
        self.assertEqual((again, todo2, len(ex.calls)), (values, [], 5))

    def test_b_changed(self):
        ex = X.Extractor(F.dependencies(), F.formulas())
        base, _ = ex.run(F.boq())
        values, todo = ex.run(F.boq(rate2="425.00"), base, F.boq())
        self.assertEqual(todo, ["item_2_amount", "item_2_freight", "total"])
        self.assertEqual(ex.calls[5:], ["item_2_amount", "item_2_freight", "total"])
        self.assertEqual((values["item_2_amount"], values["item_2_freight"], values["total"]),
                         ("19125.00", "21.25", "49146.25"))
        self.assertEqual((values["item_1_amount"], values["work_name"]), (base["item_1_amount"], base["work_name"]))
        self.assertEqual(X.affected(["Rates-1!C2"], F.dependencies()), ["item_1_amount", "total"])

    def test_a_replay(self):
        first, _ = X.Extractor(F.dependencies(), F.formulas()).run(F.boq())
        ex = X.Extractor(F.dependencies(), F.formulas())
        ex.run(F.boq(rate2="425.00"), first, F.boq())
        again_ex = X.Extractor(F.dependencies(), F.formulas())
        again, _ = again_ex.run(F.boq())
        self.assertEqual(digest(again), digest(first))
        self.assertEqual(len(again_ex.calls), 5)


def refs():
    files = X.FileRefs()
    files.add("BOQ", V1, "2026-12-01", "2026-12-01")
    files.add("NIT", NIT, "2026-12-01", "2026-12-01")
    files.add("DRG", "drg-synthetic", "2026-12-01", "2026-12-01")
    return files


def links():
    files = refs()
    ev = X.EvidenceLinks(files)
    ev.link("item_2_amount", "18450.00", V1, "2026-12-01")
    ev.link("emd_amount", "464000", NIT, "2026-12-01")
    return files, ev


class TestR37_14(unittest.TestCase):
    """R37.14 The current amount cites the replacement schedule; the superseded link stays as history."""

    def test_a_original(self):
        files, ev = links()
        files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08")
        ev.link("item_2_amount", "19125.00", V2, "2026-12-08")
        self.assertEqual(ev.current("item_2_amount"), {"field": "item_2_amount", "value": "19125.00", "file": V2,
                                                       "valid_from": "2026-12-08", "valid_to": None})
        self.assertEqual([(r["value"], r["file"], r["valid_to"]) for r in ev.history("item_2_amount")],
                         [("18450.00", V1, "2026-12-08"), ("19125.00", V2, None)])
        self.assertEqual(ev.audit(), [])

    def test_b_changed(self):
        files, ev = links()
        emd = dict(ev.current("emd_amount"))
        files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08")
        with self.assertRaises(Rejected) as stale:
            ev.link("item_2_amount", "19125.00", V1, "2026-12-08")
        self.assertEqual(stale.exception.reason, "cites_superseded_schedule")
        self.assertEqual(ev.audit(), [{"field": "item_2_amount", "file": V1, "reason": "cites_superseded_schedule"}])
        self.assertEqual(len(ev.history("item_2_amount")), 1)
        self.assertEqual(ev.current("emd_amount"), emd)

    def test_a_replay(self):
        files, ev = links()
        first = digest(ev.links)
        self.assertIsNone(ev.link("item_2_amount", "18450.00", V1, "2026-12-01"))
        self.assertEqual(digest(ev.links), first)
        self.assertEqual(digest(links()[1].links), first)


class TestR37_15(unittest.TestCase):
    """R37.15 The previous file reference keeps its effective dates even when discovery is late."""

    def test_a_original(self):
        files = refs()
        self.assertEqual(files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08"), "2026-12-08")
        self.assertEqual([(r["digest"], r["valid_from"], r["valid_to"]) for r in files.refs["BOQ"]],
                         [(V1, "2026-12-01", "2026-12-08"), (V2, "2026-12-08", None)])

    def test_b_changed(self):
        files = refs()
        drg = [dict(r) for r in files.refs["DRG"]]
        files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-12")
        self.assertEqual(files.refs["BOQ"][0], {"digest": V1, "valid_from": "2026-12-01", "valid_to": "2026-12-08",
                                                "discovered": "2026-12-01", "effective_known": True})
        self.assertEqual((files.refs["BOQ"][1]["valid_from"], files.refs["BOQ"][1]["discovered"]),
                         ("2026-12-08", "2026-12-12"))
        self.assertEqual((files.at("BOQ", "2026-12-07"), files.at("BOQ", "2026-12-10")), (V1, V2))
        self.assertEqual(files.refs["DRG"], drg)
        unknown = refs()
        unknown.replace("BOQ", V2, effective=None, discovered="2026-12-12")
        self.assertEqual((unknown.refs["BOQ"][0]["valid_to"], unknown.refs["BOQ"][1]["effective_known"]),
                         ("2026-12-12", False))

    def test_a_replay(self):
        files = refs()
        files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08")
        first = digest(files.refs)
        self.assertIsNone(files.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08"))
        self.assertEqual(digest(files.refs), first)
        again = refs()
        again.replace("BOQ", V2, effective="2026-12-08", discovered="2026-12-08")
        self.assertEqual(digest(again.refs), first)


def revise(skip_relink=()):
    """R37-3 Apply a same-name BOQ replacement through all five controls."""
    old, new = F.boq(), F.boq(rate2="425.00")
    ident = X.content_identity(F.upload(old), F.upload(new))
    review = X.review_set(old, new)
    ex = X.Extractor(F.dependencies(), F.formulas())
    before, _ = ex.run(old)
    files = refs()
    ev = X.EvidenceLinks(files)
    for field, value in before.items():
        ev.link(field, value, V1, "2026-12-01")
    after, todo = ex.run(new, before, old) if ident["decision"] == "re_extract" else (before, [])
    boundary = files.replace("BOQ", ident["replacement"], effective="2026-12-08", discovered="2026-12-12")
    for field, value in after.items():
        if field not in skip_relink:
            ev.link(field, value, ident["replacement"], boundary)
    current = {f: (ev.current(f)["value"], ev.current(f)["file"]) for f in after}
    return {"identity": ident, "review": review, "todo": todo, "current": current, "audit": ev.audit(),
            "history": len(ev.links)}


class TestGroupR37_3(unittest.TestCase):
    """R37-3 A revised BOQ cannot silently keep the obsolete price schedule; replay is unchanged."""

    def test_group(self):
        with tempfile.TemporaryDirectory() as root:
            got = revise()
            self.assertEqual((got["identity"]["decision"], got["review"]["changed"], got["todo"]),
                             ("re_extract", ["sheet:Rates-2"], ["item_2_amount", "item_2_freight", "total"]))
            self.assertEqual(got["current"]["item_2_amount"], ("19125.00", V2))
            self.assertEqual(got["current"]["total"], ("49146.25", V2))
            self.assertEqual({f for f, (_, file) in got["current"].items() if file != V2}, set())
            self.assertEqual(got["audit"], [])
            silent = revise(skip_relink=("item_2_amount",))
            self.assertEqual(silent["audit"], [{"field": "item_2_amount", "file": V1,
                                                "reason": "cites_superseded_schedule"}])
            diff = {"item_2_amount": ["18450.00", "19125.00"], "file": [V1, V2], "review": got["review"]["changed"]}
            record = PrivateRecord(root)
            self.assertEqual([record.write("r37-3-diff", diff),
                              record.write("r37-3-review", {"check": "R37-3", "reviewer": "builder-only",
                                                            "diff": digest(diff), "silent_variant": silent["audit"]})],
                             [True, True])
            again = revise()
            self.assertEqual(digest(again), digest(got))
            self.assertEqual(record.write("r37-3-diff", diff), False)
            self.assertEqual(record.names(), ["r37-3-diff", "r37-3-review"])


if __name__ == "__main__":
    unittest.main()
