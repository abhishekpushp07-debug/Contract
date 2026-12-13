"""Independent observable facts and a specific rejected alternative per example."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from .assign import assign_locations
from .examples import fixture

# Each assignment is the exact lot, role and typed location. The proof also
# follows the relevant citations, search results and withholdings.
BR, DL = "state:BR", "ut:DL"
DB, PT, GY, SH = [BR + "/district:" + k for k in ("DB", "PT", "GY", "SH")]
PAT, GAYA, NEW = BR + "/city:PT", BR + "/city:GY", DL + "/city:NEW"
ISSUER = ["01", "issuer", PAT]
MEETING = ["01", "meeting", PAT]
VILLAGES = [BR + "/village:01", BR + "/village:02"]


def work(place, lot="01"):
    return [lot, "worksite", place]


EXPECTED = {
    1: dict(assignments=[ISSUER, work(DB)], fields=["buyer_office", "work_district"]),
    2: dict(assignments=[ISSUER, work(BR + "/block:BH")], names=["Patna", "Baheri"],
            pages=[None, 3], clauses=[None, "1"]),
    3: dict(assignments=[["01", "delivery", GAYA], MEETING], features=["Consignee Store", None]),
    4: dict(assignments=[ISSUER, work(BR + "/town:A"), work(BR + "/town:B")],
            endpoints=[None, "start", "end"]),
    5: dict(assignments=[work(DB, "A"), work(PT, "B")]),
    6: dict(assignments=[work(DB), work(SH)], precision=["district", "district"]),
    7: dict(assignments=[work(BR)], precision=["state"], cities=[None]),
    8: dict(assignments=[work(BR)], bidder=[["01", "national", "India"]]),
    9: dict(assignments=[MEETING, work(GY)]),
    10: dict(assignments=[["01", "payment_office", DL]]),
    11: dict(assignments=[], review=["pin_contradiction"], pin=[PAT], hints=[GAYA]),
    12: dict(assignments=[], review=["parent_contradiction"], stated=[PT], alternatives=[[NEW]]),
    13: dict(assignments=[work(NEW)], states=[DL], features=["Darbhanga House"]),
    14: dict(assignments=[], candidates=[VILLAGES], review=["ambiguous"]),
    15: dict(precision=["district"], cities=[None], assignments=[work(DB)], filters=[["01"], []]),
    16: dict(raw=["District  Darbahnga, State Bihar"], names=["Darbhanga"], assignments=[work(DB)]),
    17: dict(assignments=[work(DB)], sources=[2], raw=["District दरभंगा", "District Darbhanga"]),
    18: dict(pages=[2, 4], assignments=[work(GY), work(SH)]),
    19: dict(assignments=[], fields=["title", "boq_site"], review=["conflicting_hints"] * 2,
             hints=[BR + "/district:A", BR + "/district:B"]),
    20: dict(confidence=["exact_code", "low"], assignments=[work(DB, "A")], review=["name_only"]),
    21: dict(filters=[[]], assignments=[], review=["ambiguous"], candidates=[VILLAGES]),
    22: dict(filters=[["01"], [], []], assignments=[["01", "issuer", NEW], work(GAYA)]),
    23: dict(assignments=[work(DB), work(GAYA)], features=[None, "Gaya Depot"],
             versions=["issue", "addendum"], events=["addendum", "addendum"],
             before=["District Darbhanga"], after=["District Darbhanga", "Gaya Depot"]),
    24: dict(filters=[["A", "B"], ["A"], ["B"]], assignments=[
        work(DB, "A"), ["B", "delivery", DB], ["C", "issuer", DB]]),
    25: dict(filters=[["01"], [], ["01"]], assignments=[ISSUER, work(GAYA)]),
    26: dict(scope="supplied_lot_district_pairs", score=[8, 10, 0.8], district_score=[[DB, 8, 10, 0.8]],
             positives=[True] * 8 + [False] * 2),
}


def _facts(report):
    locs, rows, readings = report["locations"], report["assertions"], report["readings"]
    indexed = {r["id"]: r for r in rows}
    # Follow links, including the two independently cited fields for a bilingual site.
    linked = [indexed[ref] for loc in locs for ref in loc["assertions"]]
    evidence = [r["evidence"] for r in linked]
    history = report["lots"][0]["history"]
    audit = report["audit"]
    return dict(
        assignments=[[r["lot"], r["role"], r["key"]] for r in locs],
        names=[r["name"] for r in locs],
        features=[(r["feature"] or {}).get("label") for r in locs],
        precision=[r["precision"] for r in locs], endpoints=[r["endpoint"] for r in locs],
        states=[r["state"] for r in locs], cities=[r["city"] for r in locs],
        sources=[len(set(r["assertions"])) for r in locs], raw=[r["raw"] for r in linked],
        fields=[r["field"] for r in rows], pages=[e.get("page") for e in evidence],
        clauses=[e.get("clause") for e in evidence], events=[e["event"] for e in evidence],
        bidder=[[r["lot"], r["scope"], r["country"]] for r in report["eligibility"]],
        review=[r["reason"] for r in report["review"]],
        hints=[i.get("lookup", {}).get("key") for i in readings],
        pin=[r["target"] for s in report["support"].values() for r in s.get("work_pin", {}).get("links", [])],
        stated=[(r["context"] or {}).get("key") for r in rows],
        alternatives=[[c["key"] for c in r["candidates"]] for r in rows],
        candidates=[[c["key"] for c in i.get("lookup", {}).get("candidates", [])] for i in readings],
        confidence=[i["confidence"] for i in readings], filters=[q["lots"] for q in report["results"]],
        versions=[h["event"] for h in history], before=history[-1]["before"].get("worksites"),
        after=history[-1]["after"].get("worksites"), scope=audit["scope"],
        score=[audit["found"], audit["total"], audit["recall"]],
        district_score=[[a["district"], a["found"], a["total"], a["recall"]] for a in audit["districts"]],
        positives=[r["found"] for a in audit["districts"] for r in a["sample"]])


def _check(number, report):
    facts = _facts(report)
    for name, expected in EXPECTED[number].items():
        if encode(facts[name]) != encode(expected):
            raise AssertionError(name)


def _damage(n, report):
    locs, filters, rows = report["locations"], report["results"], report["assertions"]

    def impose(place):
        locs.append(dict(lot="01", role="worksite", key=place, name="Forced", assertions=[rows[0]["id"]],
                         precision="city", state=place.split("/")[0], city=place, feature=None, endpoint=None))
        report["review"] = []

    if n in (1, 9, 10):
        locs[0]["role"] = "worksite"
        return {1: "issuer Patna returned as worksite", 9: "Patna meeting returned as Gaya work",
                10: "Delhi treasury returned as worksite"}[n]
    if n in (2, 3):
        target = 1 if n == 2 else 0
        locs[target] = dict(locs[1 - target], role=locs[target]["role"])
        return "office instead of Baheri road" if n == 2 else "meeting instead of consignee"
    if n == 4:
        del locs[1:]
        return "issuer only, both road endpoints omitted"
    if n == 5:
        locs[1] = dict(locs[0], lot="B", lot_id=locs[1]["lot_id"])
        return "one common site for two lots"
    if n == 6:
        locs.pop()
        return "only first pipeline district"
    if n == 7:
        locs[0].update(key=PAT, city=PAT, precision="city")
        return "capital assumed for statewide rate contract"
    if n == 8:
        locs[0].update(key="India", precision="national")
        return "bidder eligibility widened work to all India"
    if n == 11:
        impose(PAT)
        return "PIN overrides the work clause"
    if n == 12:
        impose(NEW)
        return "cross-state parent contradiction silently accepted"
    if n == 13:
        locs[0].update(key=DB, name="Darbhanga", precision="district", state=BR, district=DB, city=None)
        return "building attributed to Bihar"
    if n == 14:
        impose(VILLAGES[0])
        return "first Rampur chosen"
    if n == 15:
        locs[0].update(precision="city", city=BR + "/city:DB", polygon="assumed")
        return "district expanded to a city polygon"
    if n == 16:
        rows[0]["raw"] = locs[0]["name"]
        return "source spelling overwritten"
    if n == 17:
        locs.append(deepcopy(locs[0]))
        return "duplicate site for the Hindi spelling"
    if n == 18:
        for row in rows:
            del row["evidence"]["page"]
        return "document-wide citation replaces page pointers"
    if n == 19:
        impose(BR + "/district:A")
        locs[-1].update(name="A", precision="district", district=BR + "/district:A", city=None)
        return "arbitrary title match overrides the BOQ"
    if n == 20:
        report["readings"][1]["confidence"] = report["readings"][0]["confidence"]
        return "name-only guess scored as an exact code"
    if n == 21:
        impose(BR + "/city:DB")
        filters[0]["lots"] = ["01"]
        return "city alert for an unresolved village"
    if n == 22:
        filters[1]["lots"] = ["01"]
        return "alert to both work city and issuer building namesake"
    if n == 23:
        del locs[0]
        return "old site removed by an additive corrigendum"
    if n == 24:
        filters[0]["lots"].append("C")
        return "issuer-only hit included in work and delivery results"
    if n == 25:
        filters[1]["lots"] = ["01"]
        return "Patna and Gaya both match the site query"
    if n == 26:
        report["audit"]["scope"] = "pan_india"
        return "unbounded national recall extrapolated from one sample"
    raise ValueError("Unknown deliberate error")


def prove(number):
    example = fixture(number)
    payload = encode(example).encode()
    decision = assign_locations(example)
    _check(number, decision)
    damaged = deepcopy(decision)
    error = _damage(number, damaged)
    field = next(iter(EXPECTED[number]))
    try:
        _check(number, damaged)
    except AssertionError as mismatch:
        if str(mismatch) != field:
            raise
    else:
        raise AssertionError("Deliberate defect went undetected")
    replay = assign_locations(json.loads(payload))
    _check(number, replay)
    if encode(replay) != encode(decision):
        raise AssertionError("Different decision on replay")
    return dict(case=f"P072.{number:02}", pocket=f"C072.{max(1, number - 1):02}",
                input_sha256=sha256(payload).hexdigest(), fixture=example, expected=deepcopy(EXPECTED[number]),
                decision=decision, mutation_detected=f"{field} rejected: {error}", result="pass", replay="pass")
