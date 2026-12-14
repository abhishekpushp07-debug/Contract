"""B02 group 2 (observation record): A, B and A-prime runs on synthetic notices, responses and evidence."""
from v3.b02 import fixtures as F
from v3.b02 import observe as O
from v3.b02.common import canon, digest
from v3.b02.tests.base import B02Case

D06 = "f2217fbc4655d2f96ba0661930069467915dd8d30b4e8101e800f99d6207a805"
D07 = "250ae91bd15a05d86310c1f4e9c2bf97f13a7922438b6d827b2550d9fe5add1c"
D08 = "58ec1fd56838261b50c0a319dee17eb009f0432df0ccde6d16dffbe78116517e"
D09 = "9aea7c1b2d31611450be97f2ef328b7a5ba7b60eacbf6f1b914305057616150c"
D10 = "6dd96cf2031f243e0391efe84d8aebb18e0dfb729c58e29628ae767c173f1161"
DG2 = "93793b9bff7f2b0007830b838703edda5cda5027451292953f4b67321e42d1ac"


def log_06():
    log = O.ObservationLog()
    log.observe(F.NOTICE_STATE, F.SEEN_STATE)
    log.observe(F.NOTICE_CENTRAL, F.SEEN_CENTRAL)
    return log


def run_06():
    log = log_06()
    return {"records": log.records, "lags": {uid: log.lag_minutes(uid) for uid in sorted(log.records)}}


def reps_07():
    reps = O.Representations()
    outcomes = [reps.stage(F.complete_attempt()), reps.stage(F.not_modified_attempt())]
    return reps, outcomes


def run_07():
    reps, outcomes = reps_07()
    return {"outcomes": outcomes, "current": reps.current, "attempts": reps.attempts, "conditional": reps.conditional()}


def run_08():
    first, second = O.capture(F.DETAIL_BYTES, F.PARSERS), O.capture(F.DETAIL_BYTES, F.PARSERS)
    index = O.CaptureIndex()
    return {"capture": first, "index": [index.add(first), index.add(second)], "digests": sorted(index.by_digest)}


def run_09(with_error=False):
    terms = F.evidence_terms()
    return {rid: O.keep_permitted(terms, rid, F.AT, F.evidence_artifacts(rid, with_error)) for rid in ("L1", "F1")}


def chain_10():
    chain = O.ObservationChain()
    adds = [chain.add(route, run, at, "Road Board", F.STATE_REF) for route, run, at in F.CHAIN_ORIGINAL]
    return chain, adds


def run_10():
    chain, adds = chain_10()
    return {"adds": adds, "rows": chain.rows, "by_publication": chain.by_publication()}


class TestB02_06(B02Case):
    """B02.06 A delayed observation keeps the issuer's publication time apart from our discovery time."""

    def test_a_original(self):
        out = run_06()
        state = out["records"]["pub-state-045"]
        self.assertEqual((state["published_raw"], state["published_zone"], state["published_utc"]),
                         ("04-12-2026 10:30 AM", "IST", "2026-12-04T05:00:00Z"))
        self.assertEqual(state["first_seen"], F.SEEN_STATE)
        central = out["records"]["pub-central-295749"]
        self.assertEqual((central["published_utc"], central["first_seen"]), ("2026-12-01T12:30:00Z", F.SEEN_CENTRAL))
        self.assertEqual(out["lags"], {"pub-central-295749": 3950, "pub-state-045": 75})
        self.assertEqual(digest(out), D06)

    def test_b_changed(self):
        log = log_06()
        central_before = canon(log.records["pub-central-295749"])
        self.assertEqual(log.observe({"upstream_id": "pub-state-045"}, F.REPLAY_NEXT_DAY), "recorded")
        state = log.records["pub-state-045"]
        self.assertEqual((state["published_raw"], state["published_utc"]), ("04-12-2026 10:30 AM", "2026-12-04T05:00:00Z"))
        self.assertEqual((state["first_seen"], state["last_seen"]), (F.SEEN_STATE, F.REPLAY_NEXT_DAY))
        self.assertEqual([o["published_raw"] for o in state["observations"]], ["04-12-2026 10:30 AM", None])
        self.assertEqual(log.lag_minutes("pub-state-045"), 75)
        self.assertEqual(canon(log.records["pub-central-295749"]), central_before)

    def test_a_replay(self):
        again = self.assert_replay("times-0412", run_06, D06)
        log = log_06()
        self.assertEqual(log.observe(F.NOTICE_STATE, F.SEEN_STATE), "duplicate")
        self.assertEqual(len(log.records["pub-state-045"]["observations"]), 1)
        self.assertEqual(again["lags"]["pub-state-045"], 75)


class TestB02_07(B02Case):
    """B02.07 A truncated response with new validators cannot supersede the last complete representation."""

    def test_a_original(self):
        out = run_07()
        self.assertEqual(out["outcomes"], ["promoted", "not-modified"])
        self.assertEqual(out["current"]["validators"], {"etag": '"v1-045"',
                                                        "last_modified": "Thu, 04 Dec 2026 05:00:00 GMT"})
        self.assertNotIn("set_cookie", canon(out["current"]).decode())
        self.assertEqual(out["conditional"]["if_none_match"], '"v1-045"')
        self.assertEqual(digest(out), D07)

    def test_b_changed(self):
        reps, _ = reps_07()
        current = canon(reps.current)
        first_row = canon(reps.attempts[0])
        self.assertEqual(reps.stage(F.truncated_attempt()), "staged-only")
        last = reps.attempts[-1]
        self.assertEqual((last["received"], last["declared"], last["complete"]), (1024, 2048, False))
        self.assertEqual(last["validators"]["etag"], '"v2-045"')
        self.assertEqual(canon(reps.current), current)
        self.assertEqual(reps.conditional()["if_none_match"], '"v1-045"')
        self.assertEqual(canon(reps.attempts[0]), first_row)
        self.assertEqual(len(reps.attempts), 3)

    def test_a_replay(self):
        self.assert_replay("rep-045", run_07, D07)
        reps, _ = reps_07()
        self.assertEqual(reps.stage(F.complete_attempt()), "unchanged")


class TestB02_08(B02Case):
    """B02.08 The digest is taken over raw bytes first; identical bytes share it across parsers."""

    def test_a_original(self):
        out = run_08()
        cap = out["capture"]
        self.assertEqual({r["sha256"] for r in cap["results"]}, {cap["sha256"]})
        self.assertEqual([r["parser"] for r in cap["results"]], ["table-v1", "text-v2", "ascii-legacy"])
        self.assertEqual(cap["results"][2]["error"], "UnicodeDecodeError")
        self.assertEqual(cap["results"][0]["fields"]["title"], cap["results"][1]["fields"]["title"])
        self.assertEqual(out["index"], ["added", "duplicate"])
        self.assertEqual(digest(out), D08)

    def test_b_changed(self):
        original = run_08()
        index = O.CaptureIndex()
        index.add(original["capture"])
        changed = O.capture(F.DETAIL_BYTES_WS, F.PARSERS)
        self.assertEqual(len(F.DETAIL_BYTES_WS), len(F.DETAIL_BYTES))
        self.assertNotEqual(changed["sha256"], original["capture"]["sha256"])
        for before, after in zip(original["capture"]["results"][:2], changed["results"][:2]):
            self.assertEqual(before["fields"], after["fields"])
        self.assertEqual(index.add(changed), "added")
        self.assertEqual(len(index.by_digest), 2)
        self.assertEqual(index.by_digest[original["capture"]["sha256"]], original["capture"])

    def test_a_replay(self):
        again = self.assert_replay("capture-045", run_08, D08)
        self.assertEqual(len(again["digests"]), 1)


class TestB02_09(B02Case):
    """B02.09 Link-only permission keeps a citation without document bytes or extracted text."""

    def test_a_original(self):
        out = run_09()
        self.assertEqual(out["L1"]["allowed"], ["citation"])
        self.assertEqual([k["id"] for k in out["L1"]["kept"]], ["L1-cite"])
        self.assertEqual([p["id"] for p in out["L1"]["purged"]], ["L1-tmp", "L1-text"])
        self.assertEqual(out["F1"]["allowed"], ["citation", "extracted-text", "raw-bytes"])
        self.assertEqual(len(out["F1"]["kept"]), 3)
        self.assertEqual(digest(out), D09)

    def test_b_changed(self):
        original = run_09()
        out = run_09(with_error=True)
        link_only = out["L1"]
        self.assertEqual([k["id"] for k in link_only["kept"]], ["L1-cite", "L1-log"])
        self.assertEqual(link_only["kept"][1], {"kind": "log", "code": "parse-error", "id": "L1-log"})
        self.assertNotIn(F.BODY_TEXT, canon(link_only["kept"]).decode())
        self.assertEqual([p["kind"] for p in link_only["purged"]], ["raw-bytes", "extracted-text", "log-message"])
        self.assertEqual(out["F1"]["kept"][:3], original["F1"]["kept"])
        self.assertIn("message", out["F1"]["kept"][3])

    def test_a_replay(self):
        again = self.assert_replay("evidence-L1", run_09, D09)
        self.assertEqual(again["L1"]["purged"][0]["bytes"], 79)


class TestB02_10(B02Case):
    """B02.10 Observations keep distinct dated keys and share one upstream publication key."""

    def test_a_original(self):
        out = run_10()
        self.assertEqual(out["adds"], ["added", "added"])
        self.assertEqual(len(out["rows"]), 2)
        pub = O.publication_id("Road Board", F.STATE_REF)
        self.assertEqual(list(out["by_publication"]), [pub])
        self.assertEqual(len(out["by_publication"][pub]), 2)
        self.assertEqual(digest(out), D10)

    def test_b_changed(self):
        chain, _ = chain_10()
        before = canon(chain.rows)
        ids_before = set(chain.rows)
        adds = [chain.add(route, run, at, "Road Board", F.STATE_REF) for route, run, at in F.CHAIN_SAME_MINUTE]
        self.assertEqual(adds, ["added", "added"])
        new_ids = set(chain.rows) - ids_before
        self.assertEqual(len(new_ids), 2)
        self.assertEqual({chain.rows[k]["publication"] for k in chain.rows},
                         {O.publication_id("Road Board", F.STATE_REF)})
        self.assertEqual(canon({k: chain.rows[k] for k in ids_before}), before)

    def test_a_replay(self):
        self.assert_replay("chain-045", run_10, D10)
        chain, _ = chain_10()
        route, run, at = F.CHAIN_ORIGINAL[0]
        self.assertEqual(chain.add(route, run, at, "Road Board", F.STATE_REF), "duplicate")
        self.assertEqual(len(chain.rows), 2)


def run_g2(partial=False):
    log, reps, chain, index = O.ObservationLog(), O.Representations(), O.ObservationChain(), O.CaptureIndex()
    log.observe(F.NOTICE_STATE, F.SEEN_STATE)
    attempt = F.complete_attempt()
    reps.stage(attempt)
    index.add(O.capture(attempt["body"], F.PARSERS[:1]))
    chain.add("state-direct", "run-20261204", F.SEEN_STATE, "Road Board", F.STATE_REF)
    if partial:
        log.observe({"upstream_id": "pub-state-045"}, F.REPLAY_NEXT_DAY)
        reps.stage(F.truncated_attempt())
        chain.add("state-direct", "run-20261205", F.REPLAY_NEXT_DAY, "Road Board", F.STATE_REF)
    return {"record": log.records["pub-state-045"], "current": reps.current, "outcomes": [a["outcome"] for a in reps.attempts],
            "captures": sorted(index.by_digest), "chain": chain.by_publication()}


class TestGroupB02_2(B02Case):
    """B02-2 A partial response cannot replace a complete earlier observation."""

    def test_group(self):
        original = run_g2()
        self.assertEqual(digest(original), DG2)
        partial = run_g2(partial=True)
        self.assertEqual(partial["outcomes"], ["promoted", "staged-only"])
        self.assertEqual(partial["current"], original["current"])
        self.assertEqual(partial["captures"], original["captures"])
        self.assertEqual(partial["record"]["published_utc"], "2026-12-04T05:00:00Z")
        self.assertEqual(partial["record"]["first_seen"], F.SEEN_STATE)
        self.assertEqual([len(v) for v in partial["chain"].values()], [2])
        self.assert_replay("group-b02-2", run_g2, DG2)
