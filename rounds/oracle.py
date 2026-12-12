"""Check exact facts from the synthetic schedules and orders without invoking the reducer."""
from hashlib import sha256

from .lineage import history, search_open


EXPECTED = {
    1: dict(scope="parks", cancelled=["1", "2", "02"], unaffected_buyer="water"),
    2: dict(scope="parks", cancelled=["2"], active=["1", "02"]),
    3: dict(scope="parks", withdrawn=["1", "2", "02"], events=["issue", "W-7"], rounds=1),
    4: dict(wording="Second call", rounds=2, separate=True),
    5: dict(reference="NIT 12", cited=True),
    6: dict(references=["NIT-07", "NIT-07"], distinct=True),
    7: dict(wording="Second Re-Tender"),
    8: dict(canonical=True, deadline="2026-11-12T11:00"),
    9: dict(previous="First call", citation="Replaces NIT-07 | First call | 2026-27 | Package 2",
            attached=True),
    10: dict(next=["Second call"], forward=True),
    11: dict(deadline="2026-10-05T11:00", previous="elapsed"),
    12: dict(buyer="roads", supported=True, old_terms=False, old_documents=[]),
    13: dict(old="10 km of resurfacing", current="4 km of resurfacing"),
    14: dict(manifest=["rates-fresh"], source="https://board.example/works/fresh/rates.xlsx"),
    15: dict(previous_current=False, current=["rates-fresh"]),
    16: dict(historical=["BOQ · First call · rates-initial"]),
    17: dict(reason="Administrative grounds.", cited=True),
    18: dict(effective="2026-10-05T13:00", published="2026-10-06T08:00:00Z", seen="2026-10-06T09:00:00Z"),
    19: dict(status="open", reversed="STOP", timeline=["notice-initial", "STOP", "UNDO"]),
    20: dict(invited=["2", "4"], preserved=["1", "3", "5"], terminal=True),
    21: dict(status="uncertain", unlinked=True, review=True),
    22: dict(candidates=["NIT-06", "NIT-07"], unlinked=True),
    23: dict(events=1, sites=["board", "gazette"]),
    24: dict(chain=["First call", "Second call"], linked=True),
    25: dict(standalone=["NIT 15"], predecessor=None, successors=[]),
    26: dict(search=["Second call"], prior="cancelled", prior_open=False),
}


def check(condition, reason):
    if not condition:
        raise AssertionError(reason)


def verify(n, report):
    expected = EXPECTED[n]
    if n > 3:
        actual = _facts(n, report)
        wrong = [k for k, v in expected.items() if k not in actual or actual[k] != v]
        check(not wrong, "Incorrect " + ", ".join(wrong))
        return
    rounds = report["rounds"]
    by_buyer = {r["register"]["parent"]["profile"]["buyer"]: r for r in rounds}
    check(len(rounds) == len(by_buyer) == (2 if n == 1 else 1), "Wrong invitation count")
    primary = by_buyer[expected["scope"]]
    lots = primary["lots"]
    timeline = primary["timeline"]
    if n == 3:
        check(len(rounds) == expected["rounds"] and [e["id"] for e in timeline] == expected["events"]
              and [e["kind"] for e in timeline] == ["published", "withdrawn"],
              "Missing independent withdrawal")
    else:
        check([(e["id"], e["kind"]) for e in timeline] == [("issue", "published"), ("C-4", "cancelled")],
              "Wrong cancellation record")
    original, stop = timeline
    target = expected["withdrawn" if n == 3 else "cancelled"]
    check(stop["lots"] == target and primary["round"] == stop["round"] == "I"
          and stop["scope"] == primary["register"]["parent"]["scope"]
          and stop["scope"]["reference"] == "FP-16", "Wrong order scope")
    observed, = stop["observations"]
    check(observed["observation_id"] != original["observation_id"]
          and observed["receipt"]["sha256"] == sha256(stop["text"].encode()).hexdigest()
          and stop["effective_at"] == "2026-04-08T10:00"
          and observed["receipt"]["observed_at"] == "2026-04-09T10:00:00Z",
          "Detached observation")
    check(set(lots) == {"1", "2", "02", "8"} and lots["8"]["status"] == "withdrawn"
          and lots["8"]["timeline"] == ["issue"] and not lots["8"]["active"], "Changed register")
    if n == 3:
        check(all(lots[k]["status"] == "withdrawn" for k in target), "Wrong withdrawal status")
    else:
        check(all(lots[k].get("status") == "cancelled" for k in target), "Missing cancellation")
    check(all(lots[k]["active"] is False and lots[k]["timeline"] == ["issue", stop["id"]]
              for k in target), "Incomplete terminal history")
    if n == 2:
        check(all(lots[k].get("active") is True and lots[k]["status"] == "open"
                  and lots[k]["timeline"] == ["issue"] for k in expected["active"]),
              "Missing active sibling")
    if n == 1:
        other = by_buyer[expected["unaffected_buyer"]]
        check(other["tender_id"] != primary["tender_id"] and len(other["timeline"]) == 1 and
              all(other["lots"][k]["active"] and other["lots"][k]["status"] == "open" for k in target),
              "Changed another issuer")


def _facts(n, report):
    rounds = report["rounds"]
    by_id = {row.get("tender_id"): row for row in rounds}
    by_ref = {row["register"]["parent"]["scope"]["reference"]: row for row in rounds}
    if n in (4, 6):
        names = sorted(row["reference"]["raw"] for row in rounds)
        distinct = len(by_id) == len(rounds) == 2
        if n == 6:
            return dict(references=names, distinct=distinct)
        candidates = [row["candidate"]["wording"] for row in rounds if row.get("candidate")]
        return dict(wording=candidates[0] if len(candidates) == 1 else None, rounds=len(rounds),
                    separate=distinct)
    old = by_ref["NIT-07"]
    if n in (17, 18, 19):
        stop = old["timeline"][1]
        if n == 17:
            linked = any(o["receipt"]["sha256"] == sha256(stop["text"].encode()).hexdigest()
                         for o in stop.get("observations", []))
            return dict(reason=stop.get("reason"), cited=linked and
                        "Reason: Administrative grounds." in stop["text"].splitlines())
        if n == 18:
            return dict(effective=stop["effective_at"], published=stop["published_at"],
                        seen=stop["first_seen_at"])
        state = old["lots"]["2"]
        return dict(status=state.get("status"), reversed=old["timeline"][2].get("reverses"),
                    timeline=state["timeline"])
    new = by_ref["NIT 12"]
    parent = new["register"]["parent"]
    if n == 5:
        source = new["reference"].get("source", {})
        return dict(reference=new["reference"]["raw"], cited=(
            source.get("observation_id") == parent["observation_id"]
            and source.get("sha256") == parent["evidence"]["sha256"]
            and source.get("url") == "https://board.example/works/fresh"))
    if n == 7:
        return dict(wording=new["candidate"]["wording"])
    if n == 8:
        return dict(canonical=new.get("tender_id") == parent["scope"]["tender_id"] != old["tender_id"],
                    deadline=new["lots"]["2"]["schedule"]["deadline"])
    if n in (9, 11, 16, 20, 24, 25):
        subject = by_ref["NIT 15"] if n == 25 else new
        chain = history(report, subject["tender_id"], "2")
        first, last = chain[0], chain[-1]
        if n == 9:
            edge = last["predecessor"]
            return dict(previous=first["round"], citation=edge["citation"]["raw"],
                        attached=edge["citation"]["evidence"]["sha256"] == parent["evidence"]["sha256"]
                        and edge["predecessor"] == first["tender_id"] == old["tender_id"])
        if n == 11:
            return dict(deadline=first["deadline"], previous=first["status"])
        if n == 16:
            return dict(historical=[doc["label"] for doc in first["documents"] if doc["role"] == "boq"])
        if n == 20:
            retained = sorted(k for k in old["lots"] if k not in new["lots"])
            return dict(invited=last["predecessor"]["lots"], preserved=retained,
                        terminal=all(old["lots"][k]["status"] == "cancelled" for k in retained))
        if n == 24:
            previous, = history(report, old["tender_id"], "2")
            return dict(chain=[item["round"] for item in chain],
                        linked=previous["replacements"] == [new["tender_id"]]
                        and last["predecessor"]["predecessor"] == previous["tender_id"])
        return dict(standalone=[by_id[r["tender_id"]]["reference"]["raw"] for r in chain],
                    predecessor=last["predecessor"], successors=last["replacements"])
    if n == 10:
        links = old.get("replacements", [])
        return dict(next=[by_id[e["replacement"]]["round"] for e in links],
                    forward=bool(links) and links[0]["predecessor"] == old["tender_id"])
    if n == 12:
        authority = new.get("authority", {})
        return dict(buyer=authority.get("buyer"), supported=authority == old["authority"] and
                    authority.get("source_key") == parent["profile"]["source_key"],
                    old_terms=bool(parent["extra"].keys() & {"extra_terms", "extra_file_rights"}),
                    old_documents=new["manifest"])
    if n == 13:
        return dict(old=old["register"]["lots"][1]["specification"],
                    current=new["register"]["lots"][0].get("specification"))
    if n == 14:
        return dict(manifest=[doc["id"] for doc in new["manifest"]], source=new["manifest"][0]["url"])
    if n == 15:
        return dict(previous_current=old["manifest"][0].get("current"),
                    current=[doc["id"] for row in rounds for doc in row["manifest"] if doc.get("current")])
    if n == 21:
        return dict(status=new["candidate"].get("status"), unlinked=new["predecessor"] is None,
                    review=report["review_required"])
    if n == 22:
        queue, = report["review_queue"]
        return dict(candidates=sorted(by_id[k]["reference"]["raw"] for k in queue["candidates"]),
                    unlinked=new["predecessor"] is None)
    if n == 23:
        events = report["watch_events"]
        sites = [parent["profile"]["source_id"]] + [o["profile"]["source_id"] for o in events[0]["sightings"]]
        return dict(events=len(events), sites=sorted(sites))
    if n == 26:
        return dict(search=[r["round"] for r in search_open(report, buyer="roads", code="2")],
                    prior=old["lots"]["2"]["status"], prior_open=old["lots"]["2"]["active"])
    raise ValueError("Unknown example")
