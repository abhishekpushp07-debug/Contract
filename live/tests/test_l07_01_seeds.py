"""L07.01 Seeded organisations: a pinned seed only chooses which tender detail is read. It joins
the registry through record_org from that one detail, when the detail's orgChain[0] is the seed
exactly; any other end is counted as unconfirmed and not tried again for a day. Seed requests
come out of the run's own budget and spacing and always leave one for the known organisations."""
from hashlib import sha256
import json
import shutil
import socket
from unittest.mock import patch

import _l03_support as s
import _l07_support as t
from live import gepnic_run as run
from live import gepnic_seeds as sd
from live import gepnic_store as st

ONE = {"demo": (t.SEED,)}
T = s.NOW + 3600  # a later run on the same day as the base state


def stamp(epoch):
    return st.utc(epoch)


def details(fabric):
    return [w for kind, w in fabric.asked() if kind == "tender-details"]


class Seeded(t.Offline):
    def base(self, name="base"):
        """A state dir after one run with no seeds: ORG known and listed, SEED unknown."""
        root = self.dir / name
        root.mkdir()
        code, doc, _ = t.execute(root, seeds={})
        self.assertEqual((code, list(t.load(root, "registry")["demo"])), (0, [t.ORG]))
        return root

    def copy(self, root, name):
        shutil.copytree(root / "state", self.dir / name / "state")
        return self.dir / name


class FixedInput(Seeded):
    def test_a_seed_is_confirmed_by_one_detail_and_then_listed_like_any_organisation(self):
        with patch.object(st, "record_org", wraps=st.record_org) as spy:
            code, doc, fabric = t.execute(self.dir, seeds=ONE)
        self.assertEqual(fabric.asked(), [
            ("robots.txt", None), ("home", None), ("get-home-page-content-by-portal-url", None),
            ("get-home-page-active-tenders", None), ("tender-details", "DemoWorkItem0000000001"),
            ("front-end-latest-active-tenders-orgwise", t.SEED),  # the seed's page 1
            ("tender-details", "DemoWorkItem0000000201"),  # ONE detail of its rows
            ("front-end-latest-active-tenders-orgwise", t.ORG),  # then the round-robin, both alike
            ("front-end-latest-active-tenders-orgwise", t.SEED)])
        self.assertEqual(fabric.times, [s.NOW + 8 * n for n in range(9)])
        self.assertEqual((code, doc), (0, {"status": "done", "stopped": None, "requests": 9, "portals": {"demo": {
            "status": "ok", "code": "demo", "reasons": [], "backfilled": 0, "details": 1, "pages": 2, "orgs_known": 2,
            "orgs_complete": 2, "seeds": {"tried": 1, "confirmed": 1, "unconfirmed": 0}, "tenders": 5,
            "not_listed": 0, "coverage": "2 organisations known so far for demo; the portal's own organisation "
                                         "list is captcha-gated and not used"}}}))
        for text in (t.SEED, "Desilting", "Resurfacing", "DemoWorkItem"):
            self.assertNotIn(text, json.dumps(doc))  # counts and reasons only
        at = lambda n: stamp(s.NOW + 8 * n)  # noqa: E731  the instant of the n-th request (from 0)
        self.assertEqual(t.load(self.dir, "registry"), {"demo": {
            t.ORG: {"first_seen": at(4), "last_seen": at(7)}, t.SEED: {"first_seen": at(6), "last_seen": at(8)}}})
        self.assertEqual(t.load(self.dir, "seeds"), {"demo": {t.SEED: at(6)}})
        expected = {}
        for outcome, n in ((s.detail_outcome(1), 4), (s.detail_outcome(201, org=t.SEED), 6),
                           (s.page_outcome([1, 2]), 7), (s.page_outcome([201, 202, 203], org=t.SEED), 8)):
            expected = st.put(expected, outcome, at(n))
        self.assertEqual(t.load(self.dir, "store"), expected)
        self.assertEqual(sorted(expected["demo"]["2026_DEMO_100201_1"]["fields"]), ["detail", "page"])
        # the seed entered the registry through record_org, from the verified detail and nothing else
        calls = [(c.args[1].scope, c.args[1].rows[0].org_chain[0] if c.args[1].scope == "detail"
                  else dict(c.args[1].params)["org"]) for c in spy.call_args_list]
        self.assertEqual(calls, [("detail", t.ORG), ("detail", t.SEED), ("page", t.ORG), ("page", t.SEED)])
        self.assertTrue(spy.call_args_list[1].args[1].route.endswith("/home/tender-details"))
        self.assertNotIn(t.SEED, spy.call_args_list[1].args[0]["demo"])  # not there before that call

    def test_a_detail_one_character_off_is_refused_and_only_the_try_is_kept(self):
        self.assertEqual((len(t.NEAR), sum(a != b for a, b in zip(t.SEED, t.NEAR))), (len(t.SEED), 1))
        base = self.base()
        a, b = self.copy(base, "a"), self.copy(base, "b")
        clock = s.Clock(T)
        fabric = t.Fabric({s.ORIGIN: t.portal()}, clock, chains={201: t.chain(t.NEAR)})
        code, doc, fabric = t.execute(a, seeds=ONE, clock=clock, fabric=fabric)
        self.assertEqual(fabric.asked()[4:], [("front-end-latest-active-tenders-orgwise", t.SEED),
                                              ("tender-details", "DemoWorkItem0000000201"),  # one only, not 202
                                              ("front-end-latest-active-tenders-orgwise", t.ORG)])
        self.assertEqual((code, doc["requests"], doc["portals"]["demo"]["reasons"], doc["portals"]["demo"]["seeds"]),
                         (0, 7, ["seed-unconfirmed"], {"tried": 1, "confirmed": 0, "unconfirmed": 1}))
        self.assertEqual(t.load(a, "registry")["demo"].keys(), {t.ORG})  # neither SEED nor NEAR
        self.assertEqual(t.load(a, "seeds"), {"demo": {t.SEED: stamp(T + 40)}})
        # A control run with no seed, started 16 s later so its round-robin sends at the same instants:
        # every state file is byte for byte the same; the seeded run only adds seeds.json.
        code, control, fabric = t.execute(b, seeds={}, clock=s.Clock(T + 16))
        self.assertEqual((code, control["requests"], fabric.times[-1]), (0, 5, T + 48))
        mine, theirs = t.files(a), t.files(b)
        self.assertNotIn("seeds.json", theirs)  # a dir that never tried a seed has no seed file
        self.assertEqual(mine.pop("seeds.json"), st._seal("seeds", {"demo": {t.SEED: stamp(T + 40)}}))
        self.assertEqual(mine, theirs)
        self.assertEqual(sorted(mine), ["cursor.json", "hosts.json", "portals.json", "registry.json", "store.json"])

    def test_other_near_names_are_refused_the_same_way(self):
        for near in (t.SEED + ".", t.SEED[:-1], " ".join(t.SEED.split()[:-1]) + " Authorities", t.SEED.upper()):
            with self.subTest(near):
                root = self.copy(self.base(f"base-{len(near)}-{near[-1]}"), f"a-{len(near)}-{near[-1]}")
                clock = s.Clock(T)
                fabric = t.Fabric({s.ORIGIN: t.portal()}, clock, chains={201: t.chain(near)})
                code, doc, _ = t.execute(root, seeds=ONE, clock=clock, fabric=fabric)
                self.assertEqual(doc["portals"]["demo"]["seeds"], {"tried": 1, "confirmed": 0, "unconfirmed": 1})
                self.assertEqual(t.load(root, "registry")["demo"].keys(), {t.ORG})
                self.assertFalse(any(k.startswith("2026_DEMO_1002") for k in t.load(root, "store")["demo"]))

    def test_a_replay_within_a_day_sends_no_seed_request_and_writes_nothing_new(self):
        root = self.copy(self.base(), "a")
        clock = s.Clock(T)
        t.execute(root, seeds=ONE, clock=clock, fabric=t.Fabric({s.ORIGIN: t.portal()}, clock,
                                                                 chains={201: t.chain(t.NEAR)}))
        before, tries = s.data(root / "state"), t.files(root)["seeds.json"]
        clock = s.Clock(T + 3600)
        code, doc, fabric = t.execute(root, seeds=ONE, clock=clock, fabric=t.Fabric(
            {s.ORIGIN: t.portal()}, clock, chains={201: t.chain(t.NEAR)}))
        self.assertEqual((code, fabric.seed_calls(t.SEED), details(fabric)), (0, [], []))
        self.assertEqual((doc["portals"]["demo"]["seeds"], doc["portals"]["demo"]["reasons"]),
                         ({"tried": 0, "confirmed": 0, "unconfirmed": 0}, []))
        self.assertEqual((s.data(root / "state"), t.files(root)["seeds.json"]), (before, tries))

    def test_a_confirmed_seed_is_never_tried_again(self):
        t.execute(self.dir, seeds=ONE)
        before, tries = s.data(self.dir / "state"), t.files(self.dir)["seeds.json"]
        for later in (3600, 3 * t.DAY):
            code, doc, fabric = t.execute(self.dir, seeds=ONE, clock=s.Clock(s.NOW + later))
            self.assertEqual((fabric.seed_calls(t.SEED), details(fabric)), ([t.SEED], []))  # the round-robin's
            self.assertEqual(doc["portals"]["demo"]["seeds"], {"tried": 0, "confirmed": 0, "unconfirmed": 0})
            self.assertEqual((s.data(self.dir / "state"), t.files(self.dir)["seeds.json"]), (before, tries))


class Rules(Seeded):
    def test_a_seed_for_a_portal_that_is_not_run_is_ignored(self):
        code, doc, fabric = t.execute(self.dir, seeds={"zeta": (t.SEED,)})
        self.assertEqual((code, fabric.seed_calls(t.SEED), (self.dir / "state" / "seeds.json").exists()),
                         (0, [], False))
        self.assertNotIn("seeds", doc["portals"]["demo"])
        code, doc, fabric = t.execute(self.dir, seeds=None, clock=s.Clock(s.NOW + t.DAY))  # the real pinned list
        self.assertEqual({org for kind, org in fabric.asked() if kind.endswith("-orgwise")}, {t.ORG})
        self.assertEqual((t.load(self.dir, "seeds"), "seeds" in doc["portals"]["demo"]), ({}, False))
        # two portals: only the one whose code has seeds tries them
        root = self.dir / "two"
        root.mkdir()
        both = {s.ORIGIN: t.portal(code="alpha"), s.ORIGIN_B: t.portal(code="beta")}
        code, doc, fabric = t.execute(root, both, seeds={"beta": (t.SEED,)},
                                      names={"alpha": s.ORIGIN + "/", "beta": s.ORIGIN_B + "/"})
        seeded = [(u, at) for (_, u, b), at in zip(fabric.log, fabric.times) if b and t.SEED in b]
        self.assertEqual([u.split("/home/")[1] for u, _ in seeded], ["front-end-latest-active-tenders-orgwise"] * 2)
        self.assertTrue(all(u.startswith(s.ORIGIN_B) for u, _ in seeded))  # the seed's page, then the round-robin's
        self.assertEqual(("seeds" in doc["portals"]["alpha"], doc["portals"]["beta"]["seeds"]["confirmed"]),
                         (False, 1))
        self.assertEqual(t.load(root, "seeds"), {"beta": {t.SEED: stamp(seeded[0][1] + 8)}})  # after its one detail

    def test_the_day_boundary_is_exact(self):
        tries = {"demo": {t.SEED: stamp(s.NOW)}}
        self.assertEqual([sd.due(tries, "demo", t.SEED, s.NOW + d)
                          for d in (0, t.DAY - 1, t.DAY - 0.001, t.DAY, t.DAY + 1)], [False, False, False, True, True])
        self.assertTrue(sd.due(tries, "demo", t.SEED_B, s.NOW) and sd.due(tries, "beta", t.SEED, s.NOW))
        unlisted = {"demo": (t.OTHER,)}  # the portal lists nothing for it: one request, unconfirmed
        code, doc, fabric = t.execute(self.dir, seeds=unlisted)
        self.assertEqual((fabric.seed_calls(t.OTHER), doc["portals"]["demo"]["seeds"]["unconfirmed"]), ([t.OTHER], 1))
        tried = s.NOW + 40
        self.assertEqual(t.load(self.dir, "seeds"), {"demo": {t.OTHER: stamp(tried)}})
        # A later run decides at the end of its feed request, 24 s after it starts; each starts from this state.
        before = t.files(self.dir)["seeds.json"]
        for start, sent in ((tried + t.DAY - 24 - 1, []), (tried + t.DAY - 24, [t.OTHER])):
            root = self.copy(self.dir, f"at{start}")
            code, doc, fabric = t.execute(root, seeds=unlisted, clock=s.Clock(start))
            feed = [k for k, _ in fabric.asked()].index("get-home-page-active-tenders")
            self.assertEqual((fabric.times[feed], fabric.seed_calls(t.OTHER)), (start + 24, sent))
            self.assertEqual(t.files(root)["seeds.json"] == before, not sent)
        self.assertEqual(t.load(root, "seeds"), {"demo": {t.OTHER: stamp(tried + t.DAY + 8)}})

    def test_a_budget_too_small_for_a_seed_attempt_leaves_it_untried(self):
        base = self.base()
        root = self.copy(base, "six")
        code, doc, fabric = t.execute(root, seeds=ONE, flags=("--budget", "6"), clock=s.Clock(T))
        self.assertEqual((code, doc["status"], doc["requests"], fabric.seed_calls(t.SEED)), (0, "done", 5, []))
        self.assertEqual((doc["portals"]["demo"]["seeds"]["tried"], t.load(root, "seeds")), (0, {}))
        root = self.copy(base, "seven")  # 3 left at the seed: 2 for it, the last for the known organisation
        code, doc, fabric = t.execute(root, seeds=ONE, flags=("--budget", "7"), clock=s.Clock(T))
        self.assertEqual(fabric.asked()[4:], [("front-end-latest-active-tenders-orgwise", t.SEED),
                                              ("tender-details", "DemoWorkItem0000000201"),
                                              ("front-end-latest-active-tenders-orgwise", t.ORG)])
        self.assertEqual((doc["stopped"], doc["requests"], doc["portals"]["demo"]["seeds"]["confirmed"]),
                         ("budget", 7, 1))
        self.assertEqual(sorted(t.load(root, "registry")["demo"]), [t.ORG, t.SEED])

    def test_at_most_one_seed_attempt_per_portal_per_run(self):
        two = {"demo": (t.OTHER, t.SEED_B)}  # neither listed: each try is one request
        tried = []
        for n in range(3):
            code, doc, fabric = t.execute(self.dir, seeds=two, clock=s.Clock(s.NOW + n * 3600))
            tried.append(fabric.seed_calls(t.OTHER, t.SEED_B))
            self.assertEqual(doc["portals"]["demo"]["seeds"]["tried"], len(tried[-1]))
        self.assertEqual(tried, [[t.OTHER], [t.SEED_B], []])
        self.assertEqual(t.load(self.dir, "seeds")["demo"].keys(), {t.OTHER, t.SEED_B})

    def test_rows_not_listed_under_the_seed_read_no_detail(self):
        root = self.copy(self.base(), "a")
        clock = s.Clock(T)
        fabric = t.Fabric({s.ORIGIN: t.portal()}, clock, listed_as={t.SEED: t.OTHER})
        code, doc, fabric = t.execute(root, seeds=ONE, clock=clock, fabric=fabric)
        self.assertEqual((fabric.seed_calls(t.SEED), details(fabric)), ([t.SEED], []))
        self.assertEqual(doc["portals"]["demo"]["seeds"], {"tried": 1, "confirmed": 0, "unconfirmed": 1})
        self.assertEqual(t.load(root, "registry")["demo"].keys(), {t.ORG})

    def test_the_orgwise_page_of_an_unregistered_organisation_never_adds_it(self):
        page = s.page_outcome([201, 202], org=t.SEED)
        for registry in ({}, {"demo": {t.ORG: {"first_seen": s.STAMP, "last_seen": s.STAMP}}}):
            with self.subTest(registry=registry), self.assertRaises(st.Refused):
                st.record_org(registry, page, s.STAMP)
        seen = {"first_seen": s.STAMP, "last_seen": s.STAMP}
        known = st.record_org({"demo": {t.SEED: seen}}, page, "2027-02-01T00:00:00Z")
        self.assertEqual(known["demo"][t.SEED]["last_seen"], "2027-02-01T00:00:00Z")  # a refresh only
        base = self.base()
        before = s.data(base / "state")
        root = self.copy(base, "a")
        clock = s.Clock(T)
        fabric = t.Fabric({s.ORIGIN: t.portal()}, clock, gone={201: 404})  # the page has rows, the detail fails
        code, doc, fabric = t.execute(root, seeds=ONE, clock=clock, fabric=fabric)
        self.assertEqual((fabric.seed_calls(t.SEED), details(fabric)), ([t.SEED], ["DemoWorkItem0000000201"]))
        rep = doc["portals"]["demo"]
        self.assertEqual((rep["seeds"]["unconfirmed"], rep["status"], rep["reasons"]), (1, "ok", ["seed-unconfirmed"]))
        self.assertEqual(s.data(root / "state"), before)  # the seed's rows were not stored or registered

    def test_a_stop_after_a_seed_request_keeps_the_try_and_one_before_it_does_not(self):
        for at, kept in ((6, True), (5, False)):  # STOP appears with the seed's page, or just before it
            with self.subTest(at=at):
                root = self.dir / f"stop{at}"
                root.mkdir()
                (root / "state").mkdir()
                clock = s.Clock()
                stop = root / "state" / "STOP"
                hook = lambda n, stop=stop, at=at: stop.write_text("") if n == at else None  # noqa: E731
                code, doc, fabric = t.execute(root, seeds=ONE, clock=clock,
                                              fabric=t.Fabric({s.ORIGIN: t.portal()}, clock, hook))
                self.assertEqual((code, doc["stopped"], len(fabric.log)), (0, "kill-switch", at))
                self.assertEqual(doc["portals"]["demo"]["seeds"], {"tried": int(kept), "confirmed": 0,
                                                                    "unconfirmed": int(kept)})
                self.assertEqual(t.load(root, "seeds"), {"demo": {t.SEED: stamp(s.NOW + 40)}} if kept else {})
                self.assertEqual(t.load(root, "registry")["demo"].keys(), {t.ORG})


class State(Seeded):
    def test_a_corrupt_seed_state_is_refused_never_reset(self):
        t.execute(self.dir, seeds={"demo": (t.OTHER,)})
        path = self.dir / "state" / "seeds.json"
        good, others = path.read_bytes(), {k: v for k, v in t.files(self.dir).items() if k != "seeds.json"}
        when = stamp(s.NOW)
        damage = {"flipped byte": good.replace(b"Ports", b"Porta"), "truncated": good[:-5], "empty": b"",
                  "other kind": st._seal("registry", {})}
        forged = {"stamp not a stamp": {"demo": {t.OTHER: "yesterday"}}, "epoch number": {"demo": {t.OTHER: 1.8e9}},
                  "short fields": {"demo": {t.OTHER: "2027-1-15T8:00:00Z"}},  # a date, but not our stamp
                  "malformed name": {"demo": {"Demo|Board": when}}, "padded name": {"demo": {" " + t.OTHER: when}},
                  "upper-case code": {"DEMO": {t.OTHER: when}}, "list": {"demo": [t.OTHER]},
                  "nested": {"demo": {t.OTHER: {"tried": when}}}}
        for label, raw in (damage | {k: st._seal("seeds", v) for k, v in forged.items()}).items():
            with self.subTest(label):
                path.write_bytes(raw)
                with self.assertRaises(st.Corrupt):
                    st.load(path, "seeds")
                code, doc, fabric = t.execute(self.dir, seeds={"demo": (t.OTHER,)}, clock=s.Clock(s.NOW + t.DAY))
                self.assertEqual((code, doc, fabric.log),
                                 (3, {"status": "refused", "reasons": ["state-corrupt"]}, []))
                self.assertEqual(path.read_bytes(), raw)  # left exactly as found
                self.assertEqual({k: v for k, v in t.files(self.dir).items() if k != "seeds.json"}, others)

    def test_a_sealed_seed_try_that_is_no_real_date_is_refused_before_any_request(self):
        for bad in ("0000-00-00T00:00:00Z", "2026-02-31T00:00:00Z"):  # the right shape, but no instant
            with self.subTest(bad):
                root = self.dir / bad[:10]
                (root / "state").mkdir(parents=True)
                st.save(root / "state" / "hosts.json", "hosts", {})
                st.save(root / "state" / "seeds.json", "seeds", {"demo": {t.SEED: bad}})
                before = t.files(root)
                with self.assertRaises(st.Corrupt):
                    st.load(root / "state" / "seeds.json", "seeds")
                code, doc, fabric = t.execute(root, seeds=ONE)
                self.assertEqual((code, doc, fabric.log), (3, {"status": "refused", "reasons": ["state-corrupt"]}, []))
                self.assertEqual(t.files(root), before)  # left exactly as found

    def test_an_old_state_dir_without_the_seed_file_loads(self):
        root = self.base()  # a run with no seed leaves exactly what an L03 state dir holds
        self.assertEqual(sorted(t.files(root)),
                         ["cursor.json", "hosts.json", "portals.json", "registry.json", "store.json"])
        code, doc, fabric = t.execute(root, seeds=ONE, clock=s.Clock(T))
        self.assertEqual((code, doc["portals"]["demo"]["seeds"]["confirmed"]), (0, 1))
        self.assertEqual(t.load(root, "seeds"), {"demo": {t.SEED: stamp(T + 40)}})
        for name in ("cursor", "hosts", "portals", "registry", "store"):  # a seed file beside no hosts.json
            (root / "state" / f"{name}.json").unlink()
        before = t.files(root)
        code, doc, fabric = t.execute(root, seeds=ONE, clock=s.Clock(T + t.DAY))
        self.assertEqual((code, doc, fabric.log),
                         (3, {"status": "refused", "reasons": ["state-format-old: reset the state dir"]}, []))
        self.assertEqual(t.files(root), before)

    def test_a_try_saved_by_a_clock_that_ran_ahead_holds_a_seed_back_one_day_at_most(self):
        root = self.base()
        st.save(root / "state" / "seeds.json", "seeds", {"demo": {t.OTHER: "2028-01-15T08:00:00Z"}})
        unlisted = {"demo": (t.OTHER,)}
        code, doc, fabric = t.execute(root, seeds=unlisted, clock=s.Clock(T))
        self.assertEqual((code, fabric.seed_calls(t.OTHER), t.load(root, "seeds")),
                         (0, [], {"demo": {t.OTHER: stamp(T)}}))  # counted as tried now
        code, doc, fabric = t.execute(root, seeds=unlisted, clock=s.Clock(T + t.DAY))
        self.assertEqual(fabric.seed_calls(t.OTHER), [t.OTHER])
        self.assertEqual(sd.clamp({"demo": {t.OTHER: stamp(T - 5)}}, stamp(T)), {"demo": {t.OTHER: stamp(T - 5)}})

    def test_the_seed_state_functions_are_pure(self):
        tries = {"demo": {t.SEED: stamp(s.NOW)}}
        frozen = json.dumps(tries)
        self.assertEqual(sd.tried(tries, "demo", t.SEED_B, stamp(T)),
                         {"demo": {t.SEED: stamp(s.NOW), t.SEED_B: stamp(T)}})
        self.assertEqual(sd.tried(tries, "beta", t.SEED, stamp(T)),
                         {"demo": {t.SEED: stamp(s.NOW)}, "beta": {t.SEED: stamp(T)}})
        self.assertEqual(json.dumps(tries), frozen)

    def test_the_pinned_list_is_exact_and_checked(self):
        pinned = {c: list(n) for c, n in sd.SEEDS.items()}
        self.assertEqual(sha256(st.canon(pinned)).hexdigest(),
                         "3524d10275431b402733677009efc4ba94c25779949bf53011fa6d5e1afe901a")
        self.assertEqual((list(pinned), [len(n) for n in pinned.values()]), (["eps", "epr", "mah", "mph", "uph", "wbl"], [5, 3, 1, 2, 2, 2]))
        self.assertEqual(pinned["eps"][-1], "National High Speed Rail Corporation Limited")  # L10.15
        self.assertEqual(pinned["epr"], ["Central Public Works Department", "Delhi Development Authority", "DG,BSF,MHA"])
        self.assertEqual(pinned["uph"][0], "Varanasi Nagar Nigam  Varanasi")  # two spaces, as the portal prints it
        with self.assertRaises(TypeError):
            sd.SEEDS["demo"] = (t.SEED,)  # read-only
        for bad in ({"EPS": (t.SEED,)}, {"demo": [t.SEED]}, {"demo": ("A|B",)}, {"demo": (" " + t.SEED,)},
                    {"demo": (t.SEED, t.SEED)}, {"demo": ("",)}, [("demo", (t.SEED,))]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sd.check(bad)
        with self.assertRaises(ValueError):
            run.Run(self.dir, run.Executor(t.Fabric({}), s.Clock()), budget=1, wall=1.0, seeds={"demo": "x"})

    def test_network_tripwire_is_active(self):
        with self.assertRaises(AssertionError):
            socket.getaddrinfo("demo-tenders.example", 443)
        with socket.socket() as sock, self.assertRaises(AssertionError):
            sock.connect(("192.0.2.1", 443))
