"""Invented audits on reserved hosts. No contact, credentials or live checks."""
from .model import evidence_key

JUNE = [f"2026-06-{n:02}" for n in range(1, 31)]


def source(name="A", *, channel="direct", level="state", buyers=None, events=None, days=None):
    active = channel in ("direct", "licensed")
    selected = (days if days is not None else [JUNE[0], JUNE[-1]]) if active else []
    classes = list(events or ["notice"]) if active else []
    row = dict(id=name, family="NIC template A", state="Bihar", district=None, level=level,
               route=None if channel == "offline" else f"https://{name.lower()}.example/register",
               channel=channel, buyers=buyers or ["WRD"], owner="review-desk",
               events=classes, roles={}, since=JUNE[0] if active else None, until=None,
               proposed_on="2026-05-12", selected=selected, reference="index-" + name, audit=None)
    if active:
        checks = [dict(day=d, reference=f"check-{name}-{i}", events=classes.copy(), records=[], files=[])
                  for i, d in enumerate(selected)]
        row["audit"] = dict(kind="official" if channel == "direct" else "licence",
                            reference="review-" + name, reviewed_on="2026-05-25",
                            checks=checks, downtime=[])
    return row


def panel(*sources, edition="june"):
    version = dict(kind="synthetic", tenant="sample", edition=edition, effective_on="2026-07-01",
                   window=dict(start=JUNE[0], end=JUNE[-1]),
                   definitions=[dict(id="v1", since="2026-01-01", unit="tender")],
                   frame=dict(selected_on="2026-05-30", reference="sampling-plan"),
                   sources=list(sources), claims=[])
    return bind(version)


def bind(version):
    for row in version["sources"]:
        if row["audit"]:
            row["audit"]["scope_sha256"] = evidence_key(version, row)
    return version


def record(identifier, kind="works", **extra):
    return dict(id=identifier, buyer="WRD", tender="W7", type=kind,
                approved=True, public=True, **extra)


def attachment(role, i, captured, access="open"):
    return dict(id=f"{role}-{i}", buyer="WRD", role=role, captured=captured, access=access)


def fixture(n):
    a = source()
    data = panel(a, edition=f"sample-{n:02}")
    sources = data["sources"]
    check = a["audit"]["checks"][0]
    if n == 1:
        sources.append(source("B"))
    elif n == 2:
        a["buyers"] = ["Water Resources", "Road Construction"]
    elif n == 3:
        a["buyers"] = ["WRD", "Roads"]
    elif n in (4, 22):
        city = source("City", channel="excluded", level="municipal", buyers=["City Council"])
        if n == 22:
            a.update(level="district", district="D")
            city["district"] = "D"
        sources.append(city)
    elif n == 5:
        sources[0] = source(events=["notice", "award"])
    elif n in (6, 17):
        other, access = ("CAD", "restricted") if n == 6 else ("BOQ", "gated")
        a["roles"] = {"NIT": "open", other: access}
        check["files"] = [attachment("NIT", 1, True), attachment(other, 1, False, access)]
    elif n in (7, 19, 26):
        sources[0] = source(days=JUNE.copy())
        if n == 19:
            sources[0]["audit"]["downtime"] = [
                dict(start="2026-06-04T11:00:00Z", end="2026-06-04T13:00:00Z", reference="outage-4")]
    elif n == 8:
        sources.append(source("Board", channel="offline", buyers=["Notice board"]))
    elif n in (9, 10):
        vendor = source("Vendor", channel="licensed", buyers=[f"Office {i}" for i in range(1, 7)])
        vendor["family"] = "Monthly licensed feed"
        vendor["authorities"] = [dict(id=f"br-{i}", buyer=f"Office {i}", state="Bihar", district=None,
                                      reference=f"licence-entry-{i}") for i in range(1, 7)]
        sources[:] = [vendor] if n == 9 else [a, source("B"), vendor]
    elif n == 11:
        sources[0] = source("Old", channel="candidate")
        sources[0]["reference"] = "directory-2019"
    elif n == 12:
        sources.append(source("B"))
        for row in sources:
            row["authorities"] = [dict(id="br-water", buyer="WRD", state="Bihar", district=None,
                                       reference="buyer-review")]
            row["audit"]["checks"][0]["records"] = [record("work-" + row["id"], match="review-link-7")]
    elif n == 13:
        a["owner"] = None
    elif n == 14:
        sources[0] = source("District", level="district", days=JUNE[14:])
        sources[0].update(district="D", since=JUNE[14])
    elif n == 15:
        check["records"] = [record("tender"), dict(record("internal", "memo"), public=False, tender="M1")]
    elif n == 16:
        sources[0] = source(events=["amendment"])
        sources[0]["audit"]["checks"][0]["records"] = [
            record("extension", "corrigendum", change="deadline"),
            record("template", "corrigendum", change="footer")]
    elif n == 18:
        sources[:] = [source(f"Portal-{i:02}") for i in range(1, 13)]
    elif n == 20:
        data["definitions"].append(dict(id="v2", since="2026-06-01", unit="package"))
        check["records"] = [record("lot-a", package="A"), record("lot-b", package="B")]
    elif n == 21:
        sources.append(source("Village", level="rural", channel="candidate", buyers=["Village office"]))
    elif n == 23:
        a["roles"] = {"NIT": "open", "BOQ": "open"}
        check["files"] = [attachment(role, i, i < found) for role, found in
                          (("NIT", 95), ("BOQ", 60)) for i in range(100)]
    elif n == 24:
        verified = source("B", days=[])
        verified.update(proposed_on=JUNE[29], since="2026-07-01")
        verified["audit"]["reviewed_on"] = JUNE[29]
        sources.append(verified)
        for name in ("C", "D"):
            sources.append(dict(source(name, channel="candidate"), proposed_on=JUNE[29]))
    elif n == 25:
        data["claims"] = [dict(source_id="A", scope="statewide", event="award", buyer="WRD", channel="direct")]
    else:
        raise ValueError("Unknown example")
    return bind(data)
