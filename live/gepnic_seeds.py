"""L07.01 Pinned GePNIC organisation seeds.

A seed is an exact top-level organisation name, pinned per portal code. It only chooses which
tender detail a portal run reads: one orgwise page 1 for the seed, then ONE detail of a row that
page lists under the seed. The seed joins the registry only through gepnic_store.record_org from
that verified detail, and only when the detail's orgChain[0] equals the seed exactly. No guessing,
no fuzzy matching, and the portal's captcha-gated organisation list is never used.

Rules (gepnic_run._seeds applies them):
- A seed for a portal code that is not run is never looked at.
- A seed already in the registry, or tried less than WINDOW seconds ago, is not tried.
- At most one seed attempt per portal per run, after the feed details and before the round-robin
  over known organisations, and only while COST + RESERVE requests are left in the run's budget,
  so an attempt never takes the last request the known organisations could have had. Its
  requests go through the run's own budget, spacing and back-off.
- An attempt is kept as the seed's last try (seeds.json, {code: {seed: UTC}}, rounded up to the
  second) once a request went out for it, whatever its end. An attempt that does not confirm the
  seed is counted as UNCONFIRMED. A confirmed seed is in the registry and is never tried again.
"""
from datetime import datetime, timezone
from types import MappingProxyType

from live import gepnic as g

WINDOW = 86400.0  # seconds before a seed may be tried again
COST = 2  # requests of one attempt at most: the orgwise page and one detail
RESERVE = 1  # requests an attempt must leave in the budget for the known organisations
UNCONFIRMED = "seed-unconfirmed"


def check(seeds):
    """{code: (exact names)} or ValueError: portal codes, organisation names, no repeats."""
    if not isinstance(seeds, (dict, MappingProxyType)):
        raise ValueError("seeds must map a portal code to its names")
    for code, names in seeds.items():
        if not (g._is(code, g._CODE) and isinstance(names, tuple) and all(map(g._org, names))
                and len(set(names)) == len(names)):
            raise ValueError("a seed is a portal code and a tuple of distinct organisation names")
    return MappingProxyType(dict(seeds))


SEEDS = check({  # L10.04: CPWD on both central portals, DDA and RVNL; each joins only once a detail confirms it
    "eps": ("National Highways Authority of India", "IRCON International Limited", "Central Public Works Department",
            "Rail Vikas Nigam Limited",
            # L10.15: the one railway name of 14 probed on eps/epr (15 Dec) whose orgwise page 1 listed rows (3)
            "National High Speed Rail Corporation Limited"),
    "epr": ("Central Public Works Department", "Delhi Development Authority", "DG,BSF,MHA"),
    # L10.06: organisation names exactly as public tender details of these portals printed them (15 Dec probe)
    "mah": ("Municipal Corporation of Greater Mumbai",),
    "mph": ("Directorate Urban Administration and Development", "Capital Project Administration"),
    "uph": ("Varanasi Nagar Nigam  Varanasi", "Yamuna Expressway Industrial Development Authority"),
    "wbl": ("WBSIDCL", "WB HIDCO LTD"),
})


def _epoch(stamp):
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def due(tries, code, seed, now):
    """True when the seed was never tried on this portal or its last try is WINDOW s ago or more."""
    last = tries.get(code, {}).get(seed)
    return last is None or now >= _epoch(last) + WINDOW


def tried(tries, code, seed, stamp):
    """A new state with `stamp` as the seed's last try on this portal."""
    return tries | {code: tries.get(code, {}) | {seed: stamp}}


def clamp(tries, stamp):
    """A last try later than now (a clock that went back) counts as now, so it cannot hold a seed
    back for longer than one WINDOW."""
    return {code: {seed: min(last, stamp) for seed, last in inner.items()} for code, inner in tries.items()}
