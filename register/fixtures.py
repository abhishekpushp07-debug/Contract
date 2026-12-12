"""Synthetic examples only. Public names and links require code-side approval."""
from copy import deepcopy

from .engine import Directory, Scope


def directory():
    return Directory(
        {"Bihar": "state", "Odisha": "state", "Ladakh": "ut"},
        {
            "works": Scope("roads", "Roads portal", "Bihar", "engineering",
                           "District engineering office", "works-dept",
                           "https://roads.example.org/board/", "issuer-review"),
            "north": Scope("roads", "Roads portal", "Bihar", "north-office",
                           "Northern office", "works-dept", None, None),
            "south": Scope("roads", "Roads portal", "Bihar", "south-office",
                           "Southern office", "works-dept", None, None),
            "town": Scope("council", "Municipal portal", "Bihar", "municipality",
                          "Municipal office", "council-body", None, None),
            "east": Scope("state", "State portal", "Odisha", "transport",
                          "Transport office", "transport-dept", None, None),
        }, {"n1": ("works", "NIT-11")})


def audit(total=20, matches=18, *, stale=False):
    reference = [f"n{i + 1}" for i in range(total)]
    return {
        "from": "2026-03-01T00:00:00Z", "to": "2026-04-01T00:00:00Z",
        "sampled": "2026-04-01T10:00:00Z",
        "expires": "2026-04-10T00:00:00Z" if stale else "2026-05-01T00:00:00Z",
        "reference": reference, "observed": reference[:matches],
        "files": {f"f{i + 1}": "accessible" if i < 7 else "restricted" for i in range(10)},
        "notice": {"visible": "2026-03-15T09:00:00Z", "observed": "2026-03-15T09:10:00Z",
                   "processed": "2026-03-15T09:30:00Z"},
        "amendment": {"visible": "2026-03-16T09:00:00Z", "observed": "2026-03-16T09:45:00Z"},
    }


def dossier(key):
    check = "2026-04-02T10:00:00Z"
    return dict(id=key, vendor="platform", verified=True, roles=["notices"], stage="active",
                permission="unreviewed", issuerProof="issuer-review" if key == "works" else None,
                attempts=[dict(at=check, result="success", status=200)],
                records=[dict(id="n1", checked=check)] if key == "works" else [])


def panel(keys):
    return dict(revision="r1", asOf="2026-04-15T10:00:00Z", regions=["Bihar", "Odisha", "Ladakh"],
                dossiers=[dossier(key) for key in keys], claims=[dict(id=key, role="notices") for key in keys])


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown case")
    keys = ["works"]
    if n == 3:
        keys.extend(["east", "town"])
    elif n in (4, 7, 20, 25):
        keys.append("town")
    elif n == 8:
        keys.extend(["north", "south"])
    data = panel(keys)
    sample = dict(panel=data)
    first = data["dossiers"][0]
    if n in (2, 23):
        first["internal"] = dict(owner="steward@example.invalid", escalation="private@example.invalid")
    elif n == 3:
        data["dossiers"][2]["verified"] = False
        sample["query"] = dict(state="Bihar")
    elif n == 4:
        sample["query"] = dict(buyer="engineering")
    elif n in (5, 24):
        first["roles"].append("awards")
        data["claims"].append(dict(id="works", role="awards"))
        if n == 24:
            data["claims"].append(dict(id="works", role="documents"))
    elif n == 6:
        first.update(stage="candidate", attempts=[], records=[])
    elif n == 9:
        first["audit"] = audit(7, 7)
    elif 10 <= n <= 14:
        first["audit"] = audit(stale=n == 14)
    elif n == 16:
        first["permission"] = "index-only"
    elif n == 17:
        first["document"] = None
    elif n in (18, 22, 26):
        later = panel(["works", "town"])
        later["revision"] = "r2"
        later["asOf"] = {18: "2026-07-15T10:00:00Z", 22: "2026-04-16T10:00:00Z",
                         26: "2026-04-22T10:00:00Z"}[n]
        sample.update(next=later, processed="2026-08-01T10:00:00Z")
        if n == 18:
            sample["lookup"] = dict(as_of="2026-04-30T23:59:59Z")
        if n == 26:
            sample["lookup"] = dict(revision="r1")
    elif n == 19:
        data["claims"] = [dict(id="works", role="notices", sector=sector)
                          for sector in ("rail", "roads", "water")]
    elif n in (20, 25):
        first["audit"] = audit()
        if n == 20:
            town = data["dossiers"][1]
            town["stage"] = "unavailable"
            town["attempts"].append(dict(at="2026-04-03T10:00:00Z", result="failed", status=503))
        if n == 25:
            data["dossiers"][1]["audit"] = audit(stale=True)
    elif n == 21:
        sample["query"] = dict(state="Ladakh")
    return deepcopy(sample)
