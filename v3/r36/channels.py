"""R36 group 1: designated change routes, detail observation, file versions, channel readers, route gaps."""
from v3.r36.core import Queue, Rejected, normal_date


def index_routes(rfp, routes):
    """R36.01 Index the RFP-designated issuer and route per change type; copies stay secondary evidence."""
    index = {}
    for clause in rfp["clauses"]:
        route = routes.get(clause["route"])
        if route is None:
            raise Rejected("route_unknown", route=clause["route"])
        if route["kind"] == "buyer_copy":
            raise Rejected("copy_not_designatable", clause=clause["clause"])
        if clause["change_type"] in index:
            raise Rejected("duplicate_designation", change_type=clause["change_type"])
        copies = sorted(rid for rid, r in routes.items() if r.get("copy_of") == clause["route"])
        index[clause["change_type"]] = {"tender": rfp["tender"], "clause": clause["clause"],
                                        "issuer": clause["issuer"], "required": clause["route"],
                                        "secondary": copies}
    return index


def required_checks(index, planned):
    """R36.01 A change type is covered only by its designated route; a copy never stands in for it."""
    report = {}
    for change_type, entry in sorted(index.items()):
        checked = entry["required"] in planned
        report[change_type] = {"required": entry["required"], "checked": checked,
                               "secondary_seen": [r for r in entry["secondary"] if r in planned],
                               "gap": None if checked else "designated_route_unchecked"}
    return report


def closing_review(capture, verified, queue, rules):
    """R36.02 A permitted detail capture whose closing instant differs from the verified one enters review."""
    if capture.get("permitted") is not True:
        raise Rejected("detail_not_permitted", tender=capture["tender"])
    observed = normal_date(capture["closing"], rules)
    prior = verified[capture["tender"]]
    if (observed["value"], observed["precision"]) == (prior["value"], prior["precision"]):
        return None
    return queue.add("revision_review", [capture["tender"], "closing", prior["value"], observed["value"]],
                     tender=capture["tender"], field="closing", before=prior["value"],
                     after=observed["value"], source=capture["url"])


class VersionWatch:
    """R36.03 Keep a version token per source file reference; a changed token enqueues a comparison."""

    def __init__(self, queue):
        self.queue = queue
        self.tokens = {}

    def observe(self, ref, token, title):
        prior = self.tokens.get(ref)
        self.tokens[ref] = token
        if prior is None or prior == token:
            return None
        return self.queue.add("compare_file", [ref, prior, token], ref=ref, before=prior, after=token, title=title)


def _minutes(event):
    for row in event["rows"]:
        if row["kind"] == "revised_condition":
            yield row["tender"], row["clause"], row["text"]


def _bulletin(event):
    for entry in event["entries"]:
        for tender in entry["tenders"]:
            yield tender, entry["clause"], entry["text"]


def _clarification(event):
    for reply in event["replies"]:
        if reply["changes_terms"] is True:
            yield reply["tender"], reply["clause"], reply["text"]


def _alert(event):
    yield event["tender"], event["clause"], event["text"]


def _replacement(event):
    yield event["tender"], "file:" + event["file"], "replaces " + event["replaces"]


READERS = {"minutes": _minutes, "bulletin": _bulletin, "clarification": _clarification,
           "portal_alert": _alert, "replacement_file": _replacement}


def channel_queue(events, queue=None):
    """R36.04 Read every change channel through its own reader into one amendment review queue."""
    queue = queue if queue is not None else Queue()
    for event in events:
        reader = READERS.get(event["channel"])
        if reader is None:
            raise Rejected("no_reader_for_channel", channel=event["channel"])
        for tender, clause, text in reader(event):
            queue.add("amendment_review", [tender, clause, event["channel"], event["id"]], tender=tender,
                      clause=clause, channel=event["channel"], source=event["id"], text=text)
    return queue


def route_gaps(expected, decisions, observations):
    """R36.05 Left-join expected routes to access decisions and observations; uncovered routes stay named gaps."""
    seen = {(o["tender"], o["route"]): o["result"] for o in observations}
    report = {}
    for row in expected:
        entry = report.setdefault(row["tender"], {"covered": [], "gaps": []})
        decision = decisions.get(row["route"])
        if decision is None:
            reason = "no_access_decision"
        elif decision != "allow":
            reason = "no_authorised_access"
        elif (row["tender"], row["route"]) not in seen:
            reason = "not_observed"
        elif seen[(row["tender"], row["route"])] != "ok":
            reason = "observation_failed"
        else:
            entry["covered"].append({"route": row["route"], "purpose": row["purpose"]})
            continue
        entry["gaps"].append({"route": row["route"], "purpose": row["purpose"], "reason": reason})
    for entry in report.values():
        entry["complete"] = not entry["gaps"]
    return report
