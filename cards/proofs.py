"""Independent assertions over the actual card output and its navigation."""
from copy import deepcopy
from hashlib import sha256
import json
from urllib.parse import parse_qs, urlsplit

from identity.model import encode
from policy.model import fields, require, rows
from .model import landing, render_card


LONG = ("District school roof repairs, waterproofing and drainage " * 3)[:150]
BILINGUAL = "नाली निर्माण/Drainage-" + "अभियंत्रण" * 9 + "-2026/04"


def fixture(n):
    code = "B/04"
    unit = dict(id=code, title="RCC drain at Ward 4", state="Bihar", district="Darbhanga",
                changes=[], notes=[], evidence=[], deadline="2026-11-30T11:00", timeZone="IST",
                estimate=None)
    tender = dict(id="drain-44", reference="WRD/44", title=unit["title"], source="https://board.example/notices/44",
                  buyer="WRD", division="Motihari division", checked="2026-11-12T12:04:00+05:30",
                  category="Works", lots=[unit])
    request = dict(tender=tender, lot=code)
    panel = dict(projections=[request])
    if n == 6:
        unit["emdPercent"] = 2
    if n == 7:
        unit["deadline"] = "2026-11-30"
    if n in (9, 26):
        for name, old, new in [("C1", 20, 24), ("C2", 24, 30)]:
            unit["changes"].append({"from": f"2026-11-{old}T11:00", "to": f"2026-11-{new}T11:00",
                                    "evidence": dict(label=name, url=f"https://board.example/44/{name}.pdf")})
        if n == 26:
            request["cached_close"] = "2026-11-24T11:00"
    if n == 10:
        unit["evidence"] = [dict(label=name, url=f"https://board.example/44/{name}.pdf",
                                 access="source-only" if name == "map" else "mirrored")
                            for name in ("notice", "schedule", "BOQ", "map")]
    if n in (11, 12):
        request["as_of"] = "2026-11-12T14:30:00+05:30"
    if n == 12:
        request["max_age_minutes"] = 60
    if n == 14:
        tender["title"] = LONG
    if n == 15:
        tender.update(title="नाली निर्माण · RCC drain at Ward 4", reference=BILINGUAL)
    if n in (16, 17):
        request["filters"] = dict(state="Bihar", district="Darbhanga", category="Works")
    if n == 17:
        request["cursor"] = "12.SavedPage"
    if n == 18:
        panel["paths"] = ["/worksites/in-br", "/worksites/Bihar"]
    if n == 19:
        panel["paths"] = ["/worksites/in-br/district/Aurangabad", "/worksites/in-mh/district/Aurangabad"]
        unit["district"] = "Aurangabad"
        other = deepcopy(request)
        other["tender"].update(id="mh-55", reference="WRD/55", source="https://board.example/notices/55")
        other["tender"]["lots"][0]["state"] = "Maharashtra"
        panel["projections"].append(other)
    if n == 20:
        panel["paths"] = ["/worksites/in-br/district/Darbhanga", "/worksites/in-br/city/Darbhanga"]
    if n == 21:
        panel["paths"] = ["/worksites/in-ka/city/Bangalore", "/worksites/in-ka/city/Bengaluru"]
    if n == 22:
        revised = deepcopy(request)
        revised["tender"]["title"] = "Amended ward drainage works"
        panel["projections"].append(revised)
    if n == 23:
        panel["projections"] = [dict(request, tender=dict(tender, id=f"ward-{i}", reference=f"WRD/{i}",
                                     source=f"https://board.example/notices/{i}")) for i in range(1, 6)]
    if n == 24:
        unit["id"] = "A"
        removed = dict(unit, id="B", status="cancelled")
        del removed["deadline"]
        tender["lots"].append(removed)
        request["lot"] = "A"
        panel["projections"].append(dict(request, lot="B"))
    if n == 25:
        # Synthetic event timings for deterministic replay. The browser suite
        # measures a separate cold navigation on the same fixed profile.
        request["measurement"] = dict(latency_ms=150, download_bps=1600000, upload_bps=750000,
                                      request_ms=120, paint_ms=1750, budget_ms=1000)
    return panel


def replay(panel):
    fields(panel, "projections", "paths")
    requests = rows(panel["projections"], "projections")
    require(1 <= len(requests) <= 50, "Page limit")
    cards = [render_card(request) for request in requests]
    return dict(cards=cards, pages=[landing(cards, path) for path in panel.get("paths", [])])


# Expected fragments are inspected on the rendered, escaped HTML. An altered
# value must be rejected even when the accompanying structured facts look fine.
MARKUP = {
    1: (">RCC drain at Ward 4</a>", ">New highway project</a>"),
    2: ("<p>WRD · Motihari division</p>", "<p>Bihar</p>"),
    3: ("Darbhanga district, Bihar", "Darbhanga city, Bihar"),
    4: ("Lot B/04 ·", "Lot B ·"),
    5: ("Estimated value</dt><dd>Undisclosed", "Estimated value</dt><dd>₹0"),
    6: ("2% of tender value", "₹25,000"),
    7: ("Submission deadline</dt><dd>2026-11-30</dd>", "Submission deadline</dt><dd>2026-11-30 23:59</dd>"),
    8: ("11:00 IST</dd>", "11:00</dd>"),
    9: ('href="https://board.example/44/C2.pdf">Latest change · C2', 'href="https://board.example/44/C1.pdf">Latest change · C1'),
    10: ("3 mirrored · 1 source-only", "4 downloadable"),
    11: ("2026-11-12 12:04 IST", "2026-11-12 14:30 IST"),
    12: ("Stale listing", "Fresh listing"),
    13: ('href="https://board.example/notices/44"', 'href="https://board.example/login"'),
    14: ('aria-label="View WRD/44 · ' + LONG + '"', 'aria-label="View WRD/44 · ' + LONG[:20] + '…"'),
    15: ("overflow-wrap:anywhere", "white-space:nowrap"),
    26: ("2026-11-30 11:00 IST", "2026-11-24 11:00 IST"),
}
A = "/?tender=drain-44&lot=B%2F04"
B = "/?tender=mh-55&lot=B%2F04"
CASES = {
    16: ("three visible filter entries", "remove the district control"),
    17: ("return to the same filtered page", "return to the homepage"),
    18: ("one Bihar route", "admit a competing display alias"),
    19: ("state-qualified Aurangabad routes", "combine results across states"),
    20: ("district route only", "admit an inferred city"),
    21: ("no indexed empty aliases", "allow indexed empty aliases"),
    22: ("same canonical after title amendment", "use a title slug"),
    23: ("five reachable detail links in order", "trap focus before the third item"),
    24: ("lot B cancelled only", "mark the entire tender cancelled"),
    25: ("render took 1630 ms, exceeding 1000 ms", "accept HTTP success alone"),
}


def validate(n, decision):
    cards, pages = decision["cards"], decision["pages"]
    main = cards[0]
    html = main["html"]
    if n in MARKUP:
        wanted, rejected = MARKUP[n]
        valid = wanted in html and rejected not in html
        if n == 12:
            valid &= "2026-11-12 12:04 IST" in html
        if n == 14:
            valid &= "-webkit-line-clamp:3" in html and "overflow:hidden" in html
        if n == 15:
            valid &= BILINGUAL in html and "नाली निर्माण" in html
        if n == 26:
            valid &= "Latest change · C2" in html and main["cache_mismatch"]
    elif n == 16:
        valid = all(text in main["controls"] for text in ("<summary>Filters (3)", "Bihar", "Works", "Darbhanga"))
    elif n == 17:
        params = {"category": ["Works"], "district": ["Darbhanga"], "state": ["Bihar"], "cursor": ["12.SavedPage"]}
        valid = (parse_qs(urlsplit(main["back"]).query) == params and
                 parse_qs(urlsplit(main["detail"]).query) == dict(params, tender=["drain-44"], lot=["B/04"]))
    elif n in (18, 19, 20):
        expected = [[A], [B] if n == 19 else []]
        valid = [p["items"] for p in pages] == expected and [p["status"] for p in pages] == [200, 200 if n == 19 else 404]
    elif n == 21:
        valid = len(pages) == 2 and all(p["status"] == 404 and "noindex" in p["robots"] for p in pages)
    elif n == 22:
        valid = cards[1]["canonical"] == main["canonical"] == A and cards[1]["title"] != main["title"]
    elif n == 23:
        valid = len(cards) == 5 and all(
            f'<a href="/?tender=ward-{i}&amp;lot=B%2F04"' in item["html"]
            and "tabindex" not in item["html"] and "inert" not in item["html"]
            for i, item in enumerate(cards, 1))
    elif n == 24:
        valid = "Lot B · Cancelled" in cards[1]["html"] and "No active deadline" in cards[1]["html"] and (
            "Cancelled" not in html and "Lot A" in html and "2026-11-30 11:00 IST" in html)
    else:
        valid = main["measurement"] == dict(profile="3G", result="over_budget", elapsed_ms=1630, budget_ms=1000)
    if not valid:
        raise ValueError((MARKUP.get(n) or CASES[n])[1])


def mutate(n, decision):
    cards, pages = decision["cards"], decision["pages"]
    main = cards[0]
    if n in MARKUP:
        main["html"] = main["html"].replace(*MARKUP[n])
    elif n == 16:
        main["controls"] = main["controls"].replace("<li>district · Darbhanga</li>", "")
    elif n == 17:
        main["back"] = "/"
    elif n in (18, 19, 20):
        pages[1].update(status=200, items=[A])
    elif n == 21:
        for page in pages:
            page["robots"] = "index, follow"
    elif n == 22:
        cards[1]["canonical"] = "/tenders/amended-ward-drainage"
    elif n == 23:
        cards[2]["html"] = cards[2]["html"].replace("<article ", "<article inert ")
    elif n == 24:
        cards[1]["html"] = cards[1]["html"].replace("Lot B · Cancelled", "Tender cancelled")
    else:
        main["measurement"] = {"http": 200}


def prove(n):
    request = fixture(n)
    data = encode(request).encode()
    decision = replay(request)
    validate(n, decision)
    require(replay(json.loads(data)) == decision, "Card replay changed")
    altered = deepcopy(decision)
    mutate(n, altered)
    expected, error = MARKUP.get(n) or CASES[n]
    try:
        validate(n, altered)
    except ValueError as exc:
        require(str(exc) == error, "Wrong mutation")
    else:
        raise AssertionError("Missed card mutation")
    return dict(case=f"P076.{n:02}", pocket=f"C076.{n - int(n > 7):02}", fixture=request,
                input_sha256=sha256(data).hexdigest(), expected=expected, decision=decision, result="pass",
                replay="pass", mutation_detected=error)
