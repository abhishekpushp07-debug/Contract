"""Independent observations expected of the synthetic examples."""
from identity.model import encode
from .tree import history


EXPECTED = {
    1: dict(schedules=["A", "B"], distinct=2),
    2: dict(serial="03", kind="work"),
    3: dict(group="04", kind="group"),
    4: dict(package="BR-07-19", kind="package"),
    5: dict(roman=["Schedule II", "Schedule III"], codes=["II", "III"]),
    6: dict(lots=1, items=40, boq_lines=40, lot_items=[40]),
    7: dict(parents=[True, True, True], packages=3),
    8: dict(sublots=["A", "B"], parents=[True, True], distinct=2),
    9: dict(title="Relay footpath", group="3"),
    10: dict(worksites={"1": ["Gaya"], "2": ["Patna"]}),
    11: dict(estimates={"1": None, "2": None, "3": None, "4": 700000}),
    12: dict(emd={"1": None, "2": 5000}, parent=None, currency="INR"),
    13: dict(deadlines={"1": "2026-05-14T15:30", "2": "2026-05-15T15:30"}),
    14: dict(shared=["notice", "terms"], parent_link=[True, True], specific=[[], []],
             available={"1": ["notice", "terms"], "2": ["notice", "terms"]}),
    15: dict(boq={"1": [], "2": [], "3": ["rates"]}, target="3", basis="filename",
             available={"1": [], "2": [], "3": ["rates"]}),
    16: dict(forms=["offer", "security", "experience"], files=3),
    17: dict(combined=[["1", "3"]], active=[True]),
    18: dict(order=["2", "1"]),
    19: dict(first_revision=[[1, "order", None]], owned=True),
    20: dict(statuses={"1": "active", "2": "active", "3": "active",
                       "4": "withdrawn", "5": "active", "6": "active"}),
    21: dict(names=["Bridge", "Bridge deck"], prior="Bridge", current="Bridge deck", stable=True),
    22: dict(estimate=20, basis="invitation", parent=20, children=[10, 10]),
    23: dict(tenders=1, lots=6, unique=6),
    24: dict(selected=["02"], files=["notice", "terms", "lights"],
             shared=["notice", "terms"], specific=["lights"],
             available={"02": ["notice", "terms", "lights"]}),
    25: dict(deadlines={"1": "2026-05-12T10:00", "2": "2026-05-12T10:00",
                        "3": "2026-05-18T10:00"},
             prior="2026-05-12T10:00", lengths=[1, 1, 2]),
    26: dict(missing=["M-3"], complete=False, received=["M-1", "M-2", "M-4", "M-5"]),
}


def facts(n, report):
    lots, docs = report["lots"], report["documents"]
    parent, totals = report["parent"], report["totals"]
    ids = [r["id"] for r in lots]
    unique = len({r["lot_id"] for r in lots})

    def by_code(field):
        return {r["id"]: r.get(field) for r in lots}

    if n == 1:
        return dict(schedules=[r["id"] for r in lots if r["kind"] == "schedule"], distinct=unique)
    if n in (2, 3, 4):
        return {("serial", "group", "package")[n-2]: ids[0], "kind": lots[0]["kind"]}
    if n == 5:
        return dict(roman=[r["label"] for r in lots], codes=ids)
    if n == 6:
        return dict(lots=totals["lots"], items=totals["items"], boq_lines=len(docs[0]["items"]),
                    lot_items=[r["item_count"] for r in lots])
    if n == 7:
        return dict(parents=[r["tender_id"] == parent["scope"]["tender_id"] for r in lots],
                    packages=unique)
    if n == 8:
        children = lots[1]["sublots"]
        return dict(sublots=[r["id"] for r in children],
                    parents=[r.get("parent") == lots[1]["lot_id"] for r in children],
                    distinct=len({r["sublot_id"] for r in children}))
    if n == 9:
        return dict(title=lots[1]["title"], group=ids[1])
    if n == 10:
        return dict(worksites=by_code("worksites"))
    if n == 11:
        return dict(estimates=by_code("estimate"))
    if n == 12:
        return dict(emd=by_code("emd"), parent=parent["emd"], currency=report["currency"])
    if n == 13:
        return dict(deadlines=by_code("deadline"))
    if n == 14:
        return dict(shared=parent["documents"], specific=[r["documents"] for r in lots],
                    available=by_code("available_documents"),
                    parent_link=[d["lot_id"] is None and d["tender_id"] == parent["scope"]["tender_id"]
                                 for d in docs])
    if n == 15:
        return dict(boq=by_code("documents"), target=docs[0].get("lot"),
                    basis=docs[0]["scope_basis"], available=by_code("available_documents"))
    if n == 16:
        return dict(forms=lots[0]["documents"], files=len({d["url"] for d in docs if d["role"] == "form"}))
    if n == 17:
        return dict(combined=[o["lots"] for o in report["combined"]],
                    active=[o["all_active"] for o in report["combined"]])
    if n == 18:
        return dict(order=ids)
    if n == 19:
        added = lots[6]
        return dict(first_revision=[[c["revision"], c["event"], c["predecessor"]]
                                    for c in added["history"]],
                    owned=all(c["lot_id"] == added["lot_id"] for c in added["history"]))
    if n == 20:
        return dict(statuses=by_code("status"))
    if n == 21:
        updates = lots[0]["history"]
        return dict(names=[c["after"].get("title") for c in updates],
                    prior=updates[-1]["before"].get("title"), current=lots[0]["title"],
                    stable=all(c["lot_id"] == lots[0]["lot_id"] for c in updates))
    if n == 22:
        return dict(estimate=totals.get("estimate"), basis=totals["basis"], parent=parent["estimate"],
                    children=[r["estimate"] for r in lots])
    if n == 23:
        return dict(tenders=totals["tenders"], lots=totals["lots"], unique=unique)
    if n == 24:
        return dict(selected=ids, files=[d["id"] for d in docs],
                    shared=parent["documents"], specific=lots[0]["documents"],
                    available=by_code("available_documents"))
    if n == 25:
        reads = [history(report, i) for i in ids]
        return dict(deadlines=by_code("deadline"), prior=reads[2][-1]["before"]["deadline"],
                    lengths=list(map(len, reads)))
    if n == 26:
        audit = report["completeness"]
        return dict(missing=audit["missing"], complete=audit["complete"], received=ids)
    raise ValueError("Unknown example")


def verify(n, report):
    observed = facts(n, report)
    for field, value in EXPECTED[n].items():
        if encode(observed[field]) != encode(value):
            raise AssertionError(f"Mismatch in {field}")
