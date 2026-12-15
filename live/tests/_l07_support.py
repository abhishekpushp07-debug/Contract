"""Shared offline fixtures for the L07 tests: the L03 fake portal plus seeds. Every origin, id and
organisation name here is invented; the real seed names live only in live/gepnic_seeds.py. The
tripwires of support.py and of _l03_support are both armed."""
from collections import defaultdict
import contextlib
import io
import json
from unittest.mock import patch

import _l02_support as l2
import _l03_support as s
import support
from live import gepnic_run as run
from live import gepnic_seeds as sd
from live import gepnic_store as st

ORG = s.ORG  # "Demo Water Board", learned from the feed's detail
SEED = "Demo Zone Highways Authority"  # sorts after ORG
SEED_B = "Demo Zone Rail Works Limited"
NEAR = "Demo Zone Highways authority"  # SEED with one character changed
OTHER = "Demo Ports Board"
DAY = 86400.0


class Offline(s.Offline):
    def setUp(self):
        super().setUp()
        support.tripwire(self)


def chain(org):
    return f"{org}||North Circle||Works Division"


def portal(**changes):
    """ORG lists work items 1-2 and is in the feed; SEED lists 201-203 and is not."""
    return s.portal(orgs={ORG: [1, 2], SEED: [201, 202, 203]}, feed=[1]) | changes


class Fabric(s.Fabric):
    """The L03 fake portal, plus: an organisation it does not list answers an empty page
    (tendersCount 0); `chains` gives a work item's detail another orgChain; `gone` answers a work
    item's detail with that HTTP status; `listed_as` makes an organisation's orgwise rows name
    another top-level organisation."""
    def __init__(self, portals, clock=None, hook=None, *, chains=None, gone=None, listed_as=None):
        portals = {o: c | {"orgs": defaultdict(list, c["orgs"])} for o, c in portals.items()}
        super().__init__(portals, clock, hook)
        self.chains, self.gone, self.listed_as = chains or {}, gone or {}, listed_as or {}

    def __call__(self, method, url, headers, body, timeout=None):
        got = super().__call__(method, url, headers, body, timeout)
        doc = json.loads(body) if body else {}
        if url.endswith("/tender-details") and got[0] == 200:
            n = int(doc["workItemId"].removeprefix("DemoWorkItem"))
            if n in self.gone:
                return self.gone[n], b""
            if n in self.chains:
                return 200, l2.detail(n, details={"orgChain": self.chains[n]})
        if url.endswith("-orgwise") and doc["org"] in self.listed_as:
            listed = json.loads(got[1])
            for row in listed["frontEndLatestActiveTendersList"]:
                row["orgDept"] = chain(self.listed_as[doc["org"]])
            return 200, l2.encode(listed)
        return got

    def asked(self):
        """(endpoint, org or work item) of each portal API call, in order."""
        out = []
        for _, url, body in self.log:
            doc = json.loads(body) if body else {}
            out.append((url.rsplit("/", 1)[1] or "home", doc.get("org", doc.get("workItemId"))))
        return out

    def seed_calls(self, *names):
        return [org for kind, org in self.asked() if kind.endswith("-orgwise") and org in names]


def execute(root, portals=None, *, seeds, flags=(), clock=None, fabric=None, names=None):
    """main() over the synthetic portals with `seeds` pinned (None: the real pinned list); returns
    (exit code, summary, fabric)."""
    clock = clock or s.Clock()
    fabric = fabric or Fabric(portals or {s.ORIGIN: portal()}, clock)
    (root / "portals.json").write_text(json.dumps(names or {"demo": s.ORIGIN + "/"}))
    out = io.StringIO()
    pinned = contextlib.nullcontext() if seeds is None else patch.object(sd, "SEEDS", sd.check(seeds))
    with pinned, contextlib.redirect_stdout(out):
        code = run.main(["--state-dir", str(root / "state"), "--portals", str(root / "portals.json"), *flags],
                        transport=fabric, clock=clock, sleep=clock.sleep)
    return code, json.loads(out.getvalue()), fabric


def files(root):
    """Every state file's bytes, the lock aside."""
    return {p.name: p.read_bytes() for p in sorted((root / "state").glob("*.json"))}


def load(root, kind):
    return st.load(root / "state" / f"{kind}.json", kind)
