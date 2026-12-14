"""B02 group 1 (fetch safeguards): A, B and A-prime runs on synthetic terms, routes and streams."""
from v3.b02 import fetch as G
from v3.b02 import fixtures as F
from v3.b02.common import Rejected, digest
from v3.b02.tests.base import B02Case

D01 = "650ea8c09ee7b0aec9e58babb7351d5353acb01662cab33f3b8dfa2829fc2ee9"
D02 = "8b0c1810bbe93b70b789f1e7e3f5daa4ab8951d19d8f5d4eba2aec8d44b5a476"
D03 = "020de6e583c779c639aada92089d19c87eb55018749d9e9e676f9f0715cb1852"
D04 = "f30522851d43d3b7b14a4fabf3dd93ce92c1f01aeceed94dc320a7c3a111bf65"
D05 = "069eac602bc0cadd909aa7adb238d307d9ff7c26af1e744bc0a97aad00309416"
DG1 = "a9df44519c647afb077f3ebba141294824a5cdaa219de2a89a6f616f50d7b784"
THIRD_DOC = F.THIRD + "/nit/2026_NHAI_295749_1.pdf"


def run_01(scopes=None, fields=("reference", "title", "closing")):
    scopes = scopes or F.FIELD_SCOPES
    return {"notice": G.policy_gate(F.gate_terms(), scopes, F.gate_request(fields=fields)),
            "register": G.policy_gate(F.gate_terms(), F.FIELD_SCOPES, F.gate_request("n2", attachments=()))}


def worker(table=None):
    transport = F.FakeTransport(table or F.responses())
    return G.Worker(F.worker_routes(), F.worker_grants(), transport), transport


def run_02():
    w, transport = worker()
    statuses = [w.fetch("central-listing")["status"],
                w.fetch_link("central-listing", "/docs/2026_NHAI_295749_1/nit.pdf")["status"]]
    try:
        w.fetch_link("central-listing", THIRD_DOC)
        blocked = None
    except Rejected as exc:
        blocked = {"reason": exc.reason, "host": exc.detail["host"]}
    return {"statuses": statuses, "blocked": blocked, "wire": list(transport.seen), "requests": w.wire}


def run_03(table=None):
    w, transport = worker(table)
    return {"result": w.follow("state-listing"), "wire": list(transport.seen)}


def run_04():
    slots = G.HostSlots("eproc.state.invalid", total=3, reserved=1)
    grants = [slots.acquire("listing-1", "routine")]
    listing = G.meter(F.listing_stream(), declared_length=12288, **F.CAPS)
    slots.release("listing-1")
    grants.append(slots.acquire("corr-RCD-045", "correction"))
    return {"listing": listing, "grants": grants, "held": dict(slots.held)}


def run_05(shared=False):
    return G.check_route(F.route_board(), "state-direct", F.AT, F.route_terms(shared))


class TestB02_01(B02Case):
    """B02.01 Every stage is decided against dated terms; unknown processing leaves material unprocessed."""

    def test_a_original(self):
        out = run_01()
        notice, register = out["notice"], out["register"]
        self.assertEqual(notice["material"], "processed")
        self.assertEqual(notice["processed_fields"], ["reference", "title", "closing"])
        self.assertEqual(notice["stopped"], [])
        self.assertEqual(notice["decisions"]["attachment-a1"]["rules"], ["r-att"])
        self.assertEqual(register["decisions"]["access"]["status"], "allow")
        self.assertEqual((register["decisions"]["processing"]["status"], register["decisions"]["processing"]["reason"]),
                         ("pending", "no_grant"))
        self.assertEqual(register["material"], "unprocessed")
        self.assertEqual(register["processed_fields"], [])
        self.assertEqual(register["held_fields"], ["reference", "title", "closing"])
        self.assertEqual(register["stopped"], ["processing", "redistribution", "retention"])
        self.assertEqual(digest(out), D01)

    def test_b_changed(self):
        ledger = self.ledger()
        original = run_01()
        self.assertEqual(ledger.put("gate-n1", original), "written")
        receipt = ledger.bytes()
        changed = run_01(F.TITLE_ONLY_SCOPES, fields=("title", "price"))
        notice = changed["notice"]
        self.assertEqual(notice["material"], "partly-processed")
        self.assertEqual(notice["processed_fields"], ["title"])
        self.assertEqual(notice["held_fields"], ["price"])
        self.assertEqual(notice["stopped"], ["field:price"])
        self.assertEqual(notice["decisions"]["access"]["status"], "allow")
        self.assertEqual(digest(changed["register"]), digest(original["register"]))
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        again = self.assert_replay("gate-n1", run_01, D01)
        self.assertEqual(again["register"]["material"], "unprocessed")


class TestB02_02(B02Case):
    """B02.02 The worker takes route IDs only; an unapproved document host linked from a listing gets no request."""

    def test_a_original(self):
        out = run_02()
        self.assertEqual(out["statuses"], [200, 200])
        self.assertEqual(out["blocked"], {"reason": "destination_review", "host": "files.thirdparty.invalid"})
        self.assertEqual(out["wire"], [F.CENTRAL + "/tenders/active",
                                       F.CENTRAL + "/docs/2026_NHAI_295749_1/nit.pdf"])
        self.assertTrue(all(r["method"] == "GET" for r in out["requests"]))
        self.assertNotIn(THIRD_DOC, out["wire"])
        self.assertEqual(digest(out), D02)

    def test_b_changed(self):
        w, transport = worker()
        w.fetch("central-listing")
        before = list(transport.seen)
        with self.assertRaises(Rejected) as caught:
            w.fetch("central-listing", caller_url=THIRD_DOC)
        self.assertEqual((caught.exception.reason, caught.exception.detail), ("caller-url-conflict",
                                                                              {"route": "central-listing"}))
        self.assertEqual(transport.seen, before)
        with self.assertRaises(Rejected) as unknown:
            w.fetch("third-party-docs")
        self.assertEqual(unknown.exception.reason, "unknown-route")
        self.assertEqual(w.fetch("state-listing")["status"], 302)
        self.assertEqual(transport.seen, before + [F.STATE + "/tenders/active"])
        self.assertFalse(any(url.startswith(F.THIRD) for url in transport.seen))

    def test_a_replay(self):
        again = self.assert_replay("worker-central", run_02, D02)
        self.assertEqual(len(again["wire"]), 2)


class TestB02_03(B02Case):
    """B02.03 Each redirect is checked anew; a permitted first hop cannot authorise a later disallowed one."""

    def test_a_original(self):
        out = run_03()
        result = out["result"]
        self.assertEqual(result["status"], "complete")
        self.assertEqual([h["status"] for h in result["hops"]], [302, 200])
        self.assertEqual(out["wire"], [F.STATE + "/tenders/active", F.STATE + "/tenders/list?page=1"])
        self.assertEqual(digest(out), D03)

    def test_b_changed(self):
        original = run_03()
        same_host = run_03(F.responses({"status": 302, "location": "/sso/login?next=list"}))
        result = same_host["result"]
        self.assertEqual((result["status"], result["reason"], result["hop"]), ("blocked", "path", 2))
        self.assertNotIn(F.STATE + "/sso/login?next=list", same_host["wire"])
        self.assertEqual(len(same_host["wire"]), 2)
        other_host = run_03(F.responses({"status": 302, "location": THIRD_DOC}))
        self.assertEqual((other_host["result"]["reason"], other_host["result"]["hop"]), ("destination_review", 2))
        self.assertNotIn(THIRD_DOC, other_host["wire"])
        w, _ = worker()
        sibling = w.follow("central-listing")
        self.assertEqual((sibling["status"], len(sibling["hops"])), ("complete", 1))
        self.assertEqual(digest(run_03()), digest(original))

    def test_a_replay(self):
        again = self.assert_replay("redirect-state", run_03, D03)
        self.assertEqual(again["result"]["hops"][1]["url"], F.STATE + "/tenders/list?page=1")


class TestB02_04(B02Case):
    """B02.04 Oversized or stalled streams stop within caps while a correction keeps its reserved slot."""

    def test_a_original(self):
        out = run_04()
        self.assertEqual(out["listing"]["status"], "complete")
        self.assertEqual((out["listing"]["bytes"], out["listing"]["elapsed_ms"]), (12288, 300))
        self.assertEqual(out["grants"], ["granted", "granted"])
        self.assertEqual(out["held"], {"corr-RCD-045": "correction"})
        self.assertEqual(digest(out), D04)

    def test_b_changed(self):
        original = run_04()
        slots = G.HostSlots("eproc.state.invalid", total=3, reserved=1)
        self.assertEqual([slots.acquire("big", "routine"), slots.acquire("slow", "routine")], ["granted", "granted"])
        self.assertEqual(slots.acquire("extra", "routine"), "reserved-for-correction")
        self.assertEqual(slots.acquire("corr-RCD-045", "correction"), "granted")
        big = G.meter(F.oversize_stream(), **F.CAPS)
        slow = G.meter(F.stalled_stream(), **F.CAPS)
        self.assertEqual((big["status"], big["reason"], big["bytes"], big["sha256"]), ("stopped", "oversize", 65536, None))
        self.assertLessEqual(big["bytes"], F.CAPS["max_bytes"])
        self.assertEqual((slow["reason"], slow["bytes"], slow["elapsed_ms"]), ("stalled", 4096, 10200))
        self.assertLessEqual(slow["elapsed_ms"], F.CAPS["max_ms"])
        slots.release("big")
        slots.release("slow")
        self.assertEqual(slots.held, {"corr-RCD-045": "correction"})
        again = G.meter(F.listing_stream(), declared_length=12288, **F.CAPS)
        self.assertEqual(again, original["listing"])
        short = G.meter(F.listing_stream()[:2], declared_length=12288, **F.CAPS)
        self.assertEqual((short["reason"], short["sha256"]), ("short", None))

    def test_a_replay(self):
        again = self.assert_replay("caps-state", run_04, D04)
        self.assertEqual(again["listing"]["bytes"], 12288)


class TestB02_05(B02Case):
    """B02.05 A blocked listing keeps its last good time and queues a permitted alternative immediately."""

    def test_a_original(self):
        board = run_05()
        state = board["routes"]["state-direct"]
        self.assertEqual((state["state"], state["blocked_reason"], state["last_good"]),
                         ("blocked", "expired", "2026-12-10T09:00:00Z"))
        self.assertEqual(board["queue"], [{"route": "cppp-mirror", "target": "state-listing", "due": F.AT,
                                           "immediate": True, "replaces": "state-direct"}])
        self.assertEqual(board["reviews"], [])
        self.assertEqual(board["routes"]["central-direct"], F.route_board()["routes"]["central-direct"])
        self.assertEqual(digest(board), D05)

    def test_b_changed(self):
        ledger = self.ledger()
        self.assertEqual(ledger.put("board-state", run_05()), "written")
        receipt = ledger.bytes()
        board = run_05(shared=True)
        self.assertEqual(board["queue"], [])
        self.assertEqual(board["reviews"], [{"route": "cppp-mirror", "target": "state-listing", "status": "deny",
                                             "reason": "expired"}])
        self.assertEqual(board["routes"]["state-direct"]["last_good"], "2026-12-10T09:00:00Z")
        self.assertEqual(board["routes"]["cppp-mirror"]["state"], "open")
        self.assertEqual(board["routes"]["central-direct"], F.route_board()["routes"]["central-direct"])
        self.assertEqual(ledger.bytes(), receipt)

    def test_a_replay(self):
        again = self.assert_replay("board-state", run_05, D05)
        self.assertEqual(len(again["queue"]), 1)


def run_g1(terms=None, interval=60, table=None):
    w, transport = worker(table)
    out = G.guarded_retrieve(terms or F.retrieve_terms(), F.retrieve_plan(interval), w)
    return dict(out, wire=list(transport.seen))


class TestGroupB02_1(B02Case):
    """B02-1 An unapproved interval, a missing rights decision or an unexpected redirect stops retrieval."""

    def test_group(self):
        original = run_g1()
        self.assertEqual((original["status"], original["requests"]), ("retrieved", 2))
        self.assertEqual(digest(original), DG1)
        interval = run_g1(interval=15)
        self.assertEqual((interval["status"], interval["stage"], interval["reason"], interval["wire"]),
                         ("stopped", "cadence", "rate_limit", []))
        rights = run_g1(terms=F.retrieve_terms(with_access=False))
        self.assertEqual((rights["stage"], rights["reason"], rights["wire"]), ("access", "no_grant", []))
        bounce = F.responses(overrides={F.STATE + "/tenders/active": {"status": 302, "location": THIRD_DOC}})
        redirect = run_g1(table=bounce)
        self.assertEqual((redirect["stage"], redirect["reason"], redirect["wire"]),
                         ("redirect", "destination_review", [F.STATE + "/tenders/active"]))
        self.assert_replay("group-b02-1", run_g1, DG1)
