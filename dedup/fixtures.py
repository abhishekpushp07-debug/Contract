"""Synthetic extract builder, reserved domains and fictional registration IDs."""
from base64 import b64encode
from hashlib import sha256

from sources.onboarding import evaluate
from .adjudicator import adjudicate


SCOPE = dict(financial_year="2026-27", round="First", extra_package="all", extra_lot="all")
BID = "GEM/2026/B/000321"
NAMED = dict(extra_target_source="gem", extra_target_tenant="public", extra_target_bid=BID)
REVIEW = dict(operator="reviewer9", at="2026-05-01T12:00:00Z")


def delivery(name, source, values, *, buyer="water", tenant="public", seq=1):
    url = f"https://{source}.example/{tenant}/{name}"
    scope = dict(source_id=source, tenant=tenant, selector="notices", buyer=buyer, url=url)
    profile = dict(scope, evidence=dict(kind="official", source="Water board directory p. 9",
                                        observed_at="2026-04-01T08:00:00Z"))
    result = evaluate(dict(candidates=[dict(scope, display_name="Board")], links=[profile]))
    body = "\n".join(f"{k} = {v}" for k, v in values.items()).encode()
    stamp = f"2026-04-{seq+10:02}T13:00:00Z"
    obs = dict(sequence=seq, source_key=result["profiles"][0]["source_key"], url=url,
               observed_at=stamp, fetched_at=stamp, processed_at=stamp,
               parser_version="table-1", normalization_version="print-2",
               fields=[dict(name=k, kind="text", raw=v) for k, v in values.items()],
               body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
    return dict(profile=profile, observation=obs, kind="detail", record=name,
                envelope=f"read-{seq}")


def _audit():
    panel = dict(notices={}, sample=[])
    for number in range(100):
        a, b = f"a{number:02}", f"b{number:02}"
        values = dict(SCOPE, title=f"Inspection district {number}", reference=f"NIT/{number:02}")
        panel["notices"][a] = [delivery(a, "council", values)]
        panel["notices"][b] = [delivery(b, "works", values)]
        panel["sample"].append(dict(REVIEW, pair=[a, b], correct=number != 17,
                                    citation=f"Adjudication register p. {number+1}"))
    return panel


def action(panel, kind, reason):
    prior = adjudicate(panel)["comparisons"][0]["latest"]
    panel.setdefault("actions", []).append(dict(REVIEW, pair=["a", "b"], kind=kind,
                                                 reason=reason, predecessor=prior))


def fixture(n):
    if n == 26:
        return _audit()
    a = dict(SCOPE, title="Bridge restoration")
    b = dict(a)
    source, buyer = "works", "water"
    panel = dict(pairs=[["a", "b"]])
    if n in (1, 4, 14, 19, 22, 23, 24):
        a.update(NAMED)
        b.update(portal_id=BID)
        source = "gem"
        if n in (1, 23):
            a.update(extra_target_bid="GEM / 2026 / B / 000321")
        if n == 14:
            b.update(title="Bridge restoration works")
    elif n in (2, 15):
        buyer = "water2"
        a.update(extra_buyer_label="Water Board")
        b.update(extra_buyer_label="Water Boards")
    elif n in (3, 17):
        a.update(reference="NIT/07", financial_year="2025-26")
        b.update(reference="NIT/07")
    elif n == 5:
        a.update(extra_official_url="https://works.example/public/b")
        b.update(portal_id="W-002")
    elif n in (6, 7, 8, 9, 10, 11, 16, 18):
        a.update(reference="NIT / 07")
        b.update(reference="NIT/07")
        if n == 6:
            a.update(extra_package="02", reference="NIT/07-02")
            b.update(extra_package="03", reference="NIT/07-03")
        elif n in (7, 16):
            a.update(extra_lot="east")
            b.update(extra_lot="west")
        elif n == 8:
            a.update(extra_city="Panaji")
            b.update(extra_city="Margao")
        elif n == 9:
            a.update(extra_category="repair")
            b.update(extra_category="supply")
        elif n == 10:
            panel["tolerance_days"] = 5
            a.update(extra_issued="2026-03-30")
            b.update(extra_issued="2026-04-10")
        elif n == 11:
            a.update(extra_amount="100000", extra_currency="INR")
            b.update(extra_amount="100000", extra_currency="USD")
    elif n == 12:
        template = b"Standard Bidding Document - generic conditions"
        a.update(title="Fence construction", extra_file_sha256=sha256(template).hexdigest())
        b.update(title="Computer supply", extra_file_sha256=a["extra_file_sha256"])
        panel["files"] = {k: b64encode(template).decode() for k in ("a", "b")}
    elif n == 13:
        b.update(title="Bridge restoration works")
    elif n in (20, 21):
        a = dict(title="Resurface road", extra_issued="2026-04-01")
        b = dict(a)
    elif n == 25:
        a.update(title="Asphalt road restoration", reference="NIT-11", extra_street="First")
        b.update(title=a["title"], reference="NIT-12", extra_street="Second")
    else:
        raise ValueError("No such example")
    notices = panel["notices"] = dict(a=[delivery("a", "board", a)],
                                       b=[delivery("b", source, b, buyer=buyer)])
    if n == 18:
        notices["c"] = [delivery("c", "board", b, buyer="other")]
        del panel["pairs"]
    if n == 21:
        action(panel, "reject", "Register shows independent contracts")
        action(panel, "repeat", "Same evidence found again")
    if n == 22:
        panel["attestations"] = {"a": dict(REVIEW, signed_sha256=notices["a"][0]["observation"]["sha256"])}
    if n == 23:
        notices["a"].append(delivery("a", "board", dict(a, title="Bridge restoration, revised"), seq=2))
    if n == 24:
        panel["watches"] = {"north": "a", "south": "b"}
        action(panel, "reverse", "Reviewer found incorrect source citation")
    return panel
