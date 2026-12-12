"""Fictional harbour notices for local rehearsal."""
from datetime import timedelta

from validators.metadata import stamp, utc


def _period():
    return dict(start="2026-08-01T00:00:00Z", end="2026-11-01T00:00:00Z")


def _notice(name, number, lag=120):
    issued = utc("2026-09-28T09:04:00Z")
    return dict(reference=f"NIT-{number:02}/26", title=f"Pier {number} repairs",
                url=f"https://{name}.example/board/{number}", evidence=f"{name}-page-{number}",
                issued_at=stamp(issued), seen_at=stamp(issued + timedelta(seconds=lag)), amendments=[])


def _portal(name, tenant, cursor, clock):
    source = dict(buyer="harbour", source_id=name, tenant=tenant)
    base = f"https://{name}.example/board/"
    review = dict(source=source.copy(), base=base, ownership="publisher", evidence=name+"-review",
                  terms=name+"-terms", collect=True, metadata=True, link=True, mirror=False, **_period())
    return dict(source=source, base=base, mapping=name+"-register", status="up", review=review,
                snapshot=dict(at=f"2026-09-28T{clock}:00Z", cursor=cursor, evidence=name+"-export"),
                notices=[_notice(name, 1)])


def _file(source):
    url = "https://quay.example/archive/1/boq.pdf"
    review = dict(source=source.copy(), url=url, evidence="file-review", link=True, **_period())
    return dict(reference="NIT-01/26", url=url, checked_at="2026-09-28T17:05:00Z",
                evidence="boq-check", reachable=True, review=review)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown comparison")
    old = _portal("quay", "03", "L80", "17:03")
    new = _portal("dock", "400", "R12", "17:04")
    panel = dict(as_of="2026-09-28T18:00:00Z", cutover_at="2026-09-28T17:04:00Z",
                 old=old, new=new, mode="switch", new_percent=100, legacy_slots=2)
    if n == 1:
        panel["release"] = dict(at="2026-09-10T08:00:00Z", notice="Dock board opens in September",
                                evidence="bulletin-5")
    elif n in (2, 3):
        panel["maintenance"] = dict(start="2026-09-29T10:00:00Z", end="2026-09-29T11:00:00Z",
                                    evidence="bulletin-6")
        panel["as_of"] = "2026-09-29T10:45:00Z" if n == 2 else "2026-09-29T11:01:00Z"
        old["status"] = "down"
    elif n in (4, 24):
        old.update(retired_on="2026-09-30", status="unknown")
        panel["as_of"] = "2026-10-01T00:00:00Z" if n == 4 else "2026-09-30T00:00:00Z"
    elif n == 5:
        panel["mode"] = "candidate"
        del new["review"]
    elif n == 6:
        new["review"]["ownership"] = "claim"
    elif n == 7:
        old["review"]["mirror"] = True
        new["review"].update(terms="dock-restricted", mirror=False)
    elif n == 8:
        panel["mode"] = "candidate"
    elif n == 9:
        panel["mode"] = "shadow"
    elif n in (10, 11, 15, 20, 23):
        panel["archives"] = [_file(old["source"])]
        if n == 10:
            del panel["archives"][0]["review"]
        if n == 11:
            panel["new_percent"] = 0
        if n == 15:
            new["notices"].append(_notice("dock", 2))
        if n == 23:
            panel["mode"] = "rollback"
    elif n == 12:
        panel["as_of"] = panel["cutover_at"]
    elif n == 13:
        panel["mode"] = "shadow"
        new["notices"][0]["title"] = "Unconfirmed revision"
    elif n in (14, 25):
        old["notices"] = [_notice("quay", i) for i in range(1, 21)]
        absent = (19, 20) if n == 14 else (2, 12)
        new["notices"] = [_notice("dock", i) for i in range(1, 21) if i not in absent]
    elif n == 16:
        another = _notice("dock", 2)
        another.update(reference="NIT-01/26-II", title="Pier 1 repairs")
        new["notices"].append(another)
    elif n == 17:
        old["notices"][0]["amendments"] = ["addendum", "extension"]
        new["notices"][0]["amendments"] = ["addendum"]
    elif n == 18:
        old["notices"] = [_notice("quay", i, lag) for i, lag in enumerate((60, 120, 180), 1)]
        new["notices"] = [_notice("dock", i, lag) for i, lag in enumerate((300, 720, 840), 1)]
    elif n == 22:
        panel["legacy_slots"] = 7
    elif n == 19:
        panel["new_percent"] = 10
    elif n == 26:
        panel["gap"] = dict(start="2026-09-28T13:00:00Z", end="2026-09-28T17:00:00Z",
                            evidence="observer-log")
    return panel
