"""Independent checks on facts observable in the synthetic histories."""
from identity.model import encode


EXPECTED = {
    1: dict(classification="rebid", wording="second invitation", cited=True),
    2: dict(lots=["A"], call_index=3),
    3: dict(new_id="16", predecessor=["14"], old_reference="NIT 14"),
    4: dict(predecessor=["T8"], division="North", excluded="South", unrelated_links=[]),
    5: dict(links=[], flags=["different_district"], districts=["Lake", "Hill"]),
    6: dict(lots=["A1", "A2", "B"], old=["A", "B"], pairs=[["A", "A1"], ["A", "A2"], ["B", "B"]]),
    7: dict(delta=dict(item="asphalt", change=15, unit="tonnes"), quantities=[40, 55]),
    8: dict(canonical_count=2, records=["T12", "T15"], predecessor=["T12"]),
    9: dict(classification="rebid", distinct=True, wording="Second call"),
    10: dict(deadlines={"East": ["2026-05-19T11:00"], "West": ["2026-05-22T10:00"]},
             pairs=[["A", "East"], ["A", "West"]], forward=2),
    11: dict(pairs=[["A", "AB"], ["B", "AB"]], previous=["A", "B"]),
    12: dict(hashes=["cfaad1182bdb68380fe4afc18be877d7e55d4e330686b9b327ff9d0582166fbc",
                     "5681577b7014f6bf50f56d262de882504a2e20bd2c78a8424097f8ddadf972b5"],
             bundles=[["rates-T8"], ["rates-T9"]], scoped=True),
    13: dict(fresh=["2026-05-19T11:00"], old=["2026-04-12T10:00", "2026-04-15T11:00",
                                            "2026-04-19T11:00"]),
    14: dict(emd=None, previous=12500, fee=None, previous_fee=500),
    15: dict(excerpt="No bids received", cited=True),
    16: dict(new_award=None, old_award="Award order AW-18", pairs=[["B", "B"]]),
    17: dict(new_status="open", old_status="cancelled", predecessor=["T8"], order="STOP", fresh_orders=[]),
    18: dict(records=["T9"], missing=["T0"], status="unresolved", edges=[],
             stub_fields=["citation", "financial_year", "new_lot", "old_label", "old_lot",
                          "predecessor", "reference", "status", "wording"]),
    19: dict(records=["T8", "T9"], signals=["title"], edges=[], classification="pending"),
    20: dict(edges=[], possible="T8", signals=["district"], classification="pending"),
    21: dict(status="verified", detail="T9", predecessor="T8", cited=True),
    22: dict(archive="T8", successor="T9", status="verified", retained=True),
    23: dict(canonical_count=2, records=["T8", "T9"], different_buyers=True, years=["2021", "2026"],
             edges=[], candidates=[]),
    24: dict(actions=["verify", "revoke"], old="T3", new="T9", disposition="revoked", visible=[],
             citation="Correction 17 names a different road", bound=True),
    25: dict(messages=1, kind="new_opportunity", portal="T9", mirrors=2, observations=3),
    26: dict(precision_percent=95.0, reviewed=20, correct=19, distinct=20),
}


def _cited(row, fact):
    return bool(fact and fact.get("evidence", {}).get("sha256") == row["source"]["sha256"]
                and fact["evidence"].get("url") == row["source"]["url"])


def facts(n, report):
    rows = report["records"]
    old = rows.get("T8")
    new = rows[report["current"]]
    edges = report["edges"]
    pairs = [[e["old_lot"], e["new_lot"]] for e in edges]
    predecessors = [p["portal_id"] for p in new["predecessors"]]
    queue = report["review_queue"]
    if n == 1:
        return dict(classification=report["classification"], wording=new["wording"],
                    cited=_cited(new, new["fields"]["round"]) and
                    new["wording"] == new["fields"]["round"]["raw"])
    if n == 2:
        return dict(lots=sorted(new["lots"]), call_index=new["call_index"])
    if n == 3:
        return dict(new_id=new["portal_id"], predecessor=predecessors, old_reference=rows["14"]["reference"])
    if n == 4:
        return dict(predecessor=predecessors, division=old["division"], excluded=rows["T7"]["division"],
                    unrelated_links=rows["T7"]["successors"])
    if n == 5:
        return dict(links=edges, flags=[q["reason"] for q in queue], districts=[old["district"], new["district"]])
    if n == 6:
        return dict(lots=sorted(new["lots"]), old=sorted(old["lots"]), pairs=pairs)
    if n == 7:
        return dict(delta=edges[0]["quantity_delta"],
                    quantities=[r["lots"]["A"]["measure"]["quantity"] for r in (old, new)])
    if n == 8:
        return dict(canonical_count=len({r["tender_id"] for r in rows.values()}),
                    records=sorted(rows), predecessor=predecessors)
    if n == 9:
        return dict(classification=report["classification"], distinct=old["tender_id"] != new["tender_id"],
                    wording=new["wording"])
    if n == 10:
        return dict(deadlines={k: v["deadline_history"] for k, v in new["lots"].items()},
                    pairs=pairs, forward=len(old["successors"]))
    if n == 11:
        return dict(pairs=pairs, previous=[link["lot"] for link in new["predecessors"]])
    if n == 12:
        return dict(hashes=[d["sha256"] for r in (old, new) for d in r["documents"]],
                    bundles=[[d["id"] for d in r["documents"]] for r in (old, new)],
                    scoped=all(d["tender_id"] == r["tender_id"] and d["lot_id"] == r["lots"]["A"]["lot_id"]
                               for r in (old, new) for d in r["documents"]))
    if n == 13:
        return dict(fresh=new["lots"]["A"]["deadline_history"], old=old["lots"]["A"]["deadline_history"])
    if n == 14:
        return dict(emd=new["lots"]["A"]["emd_inr"], previous=old["lots"]["A"]["emd_inr"],
                    fee=new["fee_inr"], previous_fee=old["fee_inr"])
    if n == 15:
        reason = edges[0]["reason"]
        return dict(excerpt=reason["raw"], cited=reason == new["fields"]["extra_reason"]
                    and _cited(new, reason))
    if n == 16:
        return dict(new_award=new["lots"]["B"]["award"], old_award=old["lots"]["A"]["award"], pairs=pairs)
    if n == 17:
        return dict(new_status=new["lots"]["A"]["status"], old_status=old["lots"]["A"]["status"],
                    predecessor=predecessors, order=old["orders"][0]["id"], fresh_orders=new["orders"])
    if n == 18:
        missing = report["unresolved"]
        return dict(records=sorted(rows), missing=[m["predecessor"] for m in missing],
                    status=missing[0]["status"], edges=edges, stub_fields=sorted(missing[0]))
    if n == 19:
        return dict(records=sorted(rows), signals=queue[0]["signals"], edges=edges,
                    classification=report["classification"])
    if n == 20:
        return dict(edges=edges, possible=queue[0]["predecessor"], signals=queue[0]["signals"],
                    classification=report["classification"])
    if n == 21:
        link, = report["detail"]["predecessors"]
        return dict(status=link["status"], detail=report["detail"]["portal_id"],
                    predecessor=link["portal_id"], cited=link["edge"] == edges[0]["id"]
                    and _cited(new, edges[0]["citation"]))
    if n == 22:
        link, = report["detail"]["successors"]
        return dict(archive=report["detail"]["portal_id"], successor=link["portal_id"],
                    status=link["status"], retained=report["detail"] == old)
    if n == 23:
        return dict(canonical_count=len({r["tender_id"] for r in rows.values()}), records=sorted(rows),
                    different_buyers=old["profile"]["buyer"] != new["profile"]["buyer"],
                    years=[r["issued_on"][:4] for r in (old, new)], edges=edges, candidates=queue)
    if n == 24:
        past = report["history"]
        return dict(actions=[r["action"] for r in past], old=edges[0]["predecessor"], new=edges[0]["successor"],
                    disposition=edges[0]["status"], visible=new["predecessors"],
                    citation=past[-1]["citation"] if past else None,
                    bound=all(r["edge"] == edges[0]["id"] for r in past))
    if n == 25:
        message = report["alerts"][0]
        return dict(messages=len(report["alerts"]), kind=message["kind"], portal=message["portal_id"],
                    mirrors=len(report["syndication"]), observations=len(set(message["observations"])))
    if n == 26:
        return dict(**report["audit"], distinct=len({r["edge"] for r in report["history"]
                                                    if r["action"] == "audit"}))
    raise ValueError("Unknown example")


def verify(n, report):
    actual = facts(n, report)
    for field, wanted in EXPECTED[n].items():
        if field not in actual or encode(actual[field]) != encode(wanted):
            raise AssertionError("Incorrect " + field)
    if n not in (5, 18, 19, 20, 23, 24):
        if report["classification"] != "rebid" or not report["edges"] or not all(
            e["status"] == "verified" and _cited(report["records"][report["current"]], e["citation"])
            for e in report["edges"]
        ):
            raise AssertionError("Unverified rebid")
