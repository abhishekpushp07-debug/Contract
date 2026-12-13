"""Exercise production lineage, a deliberate defect, and a fresh replay."""
from copy import deepcopy
from hashlib import sha256

from identity.model import encode

from .fixtures import fixture
from .oracle import EXPECTED, verify
from .resolver import link_successor


def _defect(n, report):
    rows = report["records"]
    new = rows[report["current"]]
    old = rows.get("T8")
    if n == 1:
        report["classification"] = "unrelated"
        return "returned an unrelated notice", "classification"
    if n == 2:
        new["lots"] = {code: dict(new["lots"]["A"], label="Package " + code) for code in "ABC"}
        return "treated a third call as three separate lots", "lots"
    if n == 3:
        new["portal_id"] = "14"
        return "overwrote new ID with old ID", "new_id"
    if n == 4:
        new["predecessors"].append(dict(new["predecessors"][0], portal_id="T7"))
        return "merged both divisions by title", "predecessor"
    if n == 5:
        report["edges"].append(dict(predecessor="T8", successor="T9", status="verified", old_lot="A", new_lot="A"))
        return "automatically linked across different districts", "links"
    if n == 6:
        new["lots"] = deepcopy(old["lots"])
        return "assumed unchanged packages", "lots"
    if n == 7:
        report["edges"][0]["quantity_delta"]["change"] = 0
        return "treated changed work as an unchanged duplicate", "delta"
    if n == 8:
        new["tender_id"] = rows["T12"]["tender_id"]
        return "used one canonical ID for both calls", "canonical_count"
    if n == 9:
        report["classification"] = "date_extension"
        return "called fresh ID a date extension", "classification"
    if n == 10:
        new["lots"]["West"]["deadline_history"] = new["lots"]["East"]["deadline_history"]
        return "combined the split deadlines", "deadlines"
    if n == 11:
        report["edges"].pop()
        new["predecessors"].pop()
        return "discarded one previous source", "pairs"
    if n == 12:
        old["documents"][0]["sha256"] = new["documents"][0]["sha256"]
        return "replaced old BOQ bytes with fresh BOQ", "hashes"
    if n == 13:
        new["lots"]["A"]["deadline_history"][:0] = old["lots"]["A"]["deadline_history"]
        return "inherited historic extensions", "fresh"
    if n == 14:
        new["lots"]["A"]["emd_inr"] = old["lots"]["A"]["emd_inr"]
        return "copied old EMD", "emd"
    if n == 15:
        report["edges"][0]["reason"] = dict(raw="Two bids received")
        return "speculated about bid count without a source", "excerpt"
    if n == 16:
        new["lots"]["B"]["award"] = old["lots"]["A"]["award"]
        return "inherited old award", "new_award"
    if n == 17:
        new["lots"]["A"]["status"] = old["lots"]["A"]["status"]
        return "copied T8 cancellation to T9", "new_status"
    if n == 18:
        report["unresolved"][0].update(fee_inr=0, emd_inr=0, deadline="2026-04-04T10:00")
        return "invented procurement terms for missing record", "stub_fields"
    if n == 19:
        rows.pop("T8")
        return "merged two resurfacing records by title", "records"
    if n == 20:
        report["edges"].append(dict(predecessor="T8", successor="T9", status="verified", old_lot="Z", new_lot="A"))
        return "declared a district-only match definitive", "edges"
    if n == 21:
        report["detail"]["predecessors"][0].update(status="search_hit", edge=None)
        return "displayed an unqualified earlier search hit", "status"
    if n == 22:
        report["detail"]["portal_id"] = new["portal_id"]
        return "replaced old tender in archive", "archive"
    if n == 23:
        new["tender_id"] = old["tender_id"]
        return "merged across buyers because the labels match", "canonical_count"
    if n == 24:
        report["history"].clear()
        return "hard-deleted reversal history", "actions"
    if n == 25:
        report["alerts"].append(deepcopy(report["alerts"][0]))
        return "produced two first-publication messages", "messages"
    if n == 26:
        report["audit"]["precision_percent"] = 100
        return "reported 100 percent precision", "precision_percent"
    raise ValueError("Unknown example")


def _control(n, report):
    altered = deepcopy(report)
    label, field = _defect(n, altered)
    try:
        verify(n, altered)
    except AssertionError as error:
        if str(error) != "Incorrect " + field:
            raise
        return f"{label} ({error})"
    raise AssertionError("Negative control escaped")


def prove(n):
    panel = fixture(n)
    frozen = encode(panel)
    report = link_successor(panel)
    verify(n, report)
    detected = _control(n, report)
    replay = deepcopy(panel)
    replay["invitations"].reverse()
    replay.get("syndication", []).reverse()
    second = link_successor(replay)
    verify(n, second)
    if encode(panel) != frozen or encode(report) != encode(second):
        raise AssertionError("Unstable lineage replay")
    return dict(case=f"P066.{n:02}", pocket=f"C066.{n - int(n > 21):02}", fixture=panel,
                input_sha256=sha256(frozen.encode()).hexdigest(), expected=EXPECTED[n],
                decision=report, mutation_detected=detected, result="pass", replay="pass")
