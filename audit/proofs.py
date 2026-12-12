"""Check preserved input bindings and independent expected outcomes, then replay."""

from copy import deepcopy
from hashlib import sha256
import json

from . import baseline
from .fixtures import fixture


# Keep scope, citations and expected observations independent of the fixture factory.
_ORCHARD = dict(source="orchard", stratum="district site", start="2026-10-01", end="2026-10-31",
                reference_citation="orchard bulletin ending 2026-10-31", reference_status="observed",
                collector_citation="orchard export ending 2026-10-31", collector_only=[])
_CANCEL = dict(invitation="B2", id="CO-8", kind="cancellation",
               published_at="2026-10-08T10:00:00+05:30", raw="Order  8 · Tender cancelled")
_UPDATE = dict(invitation="NIT-6", id="BOQ-2", kind="boq_revision",
               published_at="2026-10-09T04:30:00Z", raw="Revised BOQ · issue 2")
_AWARD = dict(invitation="D4", id="AW-1", kind="award",
              published_at="2026-10-01T00:00:00+05:30", raw="Award · D4")
_CAPTURED_AWARD = dict(_AWARD, published_at="2026-09-30T18:30:00Z")
_ANNEX_A = dict(invitation="P3", id="Annexure A", kind="annexure", status="public")
_ANNEX_B = dict(invitation="P3", lot="02", id="Annexure B", kind="annexure", status="public")
_DRAWING = dict(invitation="L9", id="Plan-4", kind="drawing", status="bidder_only")
_BROKEN = dict(invitation="G4", lot="01", id="Rates", kind="boq", status="public", http_status=404)
_LISTED = dict(invitation="G4", lot="02", id="Rates", kind="boq", status="public")


FACTS = {
    1: [
        dict(source="river", stratum="municipality", label="Pump replacements",
             start="2026-04-01", end="2026-04-30",
             reference_citation="river bulletin ending 2026-04-30",
             collector_citation="river export ending 2026-04-30",
             reference_status="observed", reference_count=1,
             invitations=[dict(id="R7", lots=["east", "north", "west"])],
             collector_ids=["R7"], matched=["R7"], missing=[], collector_only=[]),
    ],
    2: [
        dict(source="upland", stratum="state portal", label="Works board",
             start="2026-05-01", end="2026-05-31",
             reference_citation="upland bulletin ending 2026-05-31",
             collector_citation="upland export ending 2026-05-31",
             reference_status="observed", reference_count=5,
             invitations=[dict(id=k, lots=[]) for k in ("A", "B", "C", "D", "E")],
             collector_ids=["A", "B", "D", "E"], matched=["A", "B", "D", "E"], missing=["C"],
             collector_only=[]),
        dict(source="oak", stratum="district site", label="District register",
             start="2026-05-01", end="2026-05-31",
             reference_citation="oak bulletin ending 2026-05-31",
             collector_citation="oak export ending 2026-05-31",
             reference_status="observed", reference_count=1, invitations=[dict(id="C", lots=[])],
             collector_ids=["C"], matched=["C"], missing=[], collector_only=[]),
    ],
    3: [
        dict(source="upland", stratum="state portal", label="Peak  week · road works",
             start="2026-06-08", end="2026-06-14",
             reference_citation="upland bulletin ending 2026-06-14",
             collector_citation="upland export ending 2026-06-14",
             reference_status="observed", reference_count=6,
             invitations=[dict(id=k, lots=[]) for k in ("W1", "W2", "W3", "W4", "W5", "W6")],
             collector_ids=["W1", "W3", "W4", "W5", "W6", "W8"],
             matched=["W1", "W3", "W4", "W5", "W6"], missing=["W2"], collector_only=["W8"]),
    ],
    4: [
        dict(source="river", stratum="municipality", label="Quiet month",
             start="2026-07-01", end="2026-07-31",
             reference_citation="river bulletin ending 2026-07-31",
             collector_citation="river export ending 2026-07-31",
             reference_status="confirmed_zero", reference_count=0, invitations=[],
             collector_ids=[], matched=[], missing=[], collector_only=[]),
        dict(source="river", stratum="municipality", label="Unreviewed month",
             start="2026-08-01", end="2026-08-31",
             reference_citation=None, collector_citation="river export ending 2026-08-31",
             reference_status="missing", reference_count=None, invitations=None,
             collector_ids=[], matched=None, missing=None, collector_only=None),
    ],
    5: [
        dict(source="oak", stratum="district site", label="Friday",
             start="2026-08-07", end="2026-08-07",
             reference_citation="Oak register 7–9 August", collector_citation="Oak export 7–9 August",
             reference_status="unconfirmed", reference_count=None, invitations=None,
             collector_ids=[], matched=None, missing=None, collector_only=None,
             reference_publications=[], collector_publications=[]),
        dict(source="oak", stratum="district site", label="Weekend",
             start="2026-08-08", end="2026-08-09",
             reference_citation="Oak register 7–9 August", collector_citation="Oak export 7–9 August",
             reference_status="observed", reference_count=1, invitations=[dict(id="S8", lots=[])],
             collector_ids=[], matched=[], missing=["S8"], collector_only=[],
             reference_publications=[dict(id="S8", published_at="2026-08-07T18:30:00Z")],
             collector_publications=[]),
    ],
    6: [
        dict(source="river", stratum="municipality", label="August",
             start="2026-08-01", end="2026-08-31",
             reference_citation="River register August–September", collector_citation="River export August–September",
             reference_status="observed", reference_count=1, invitations=[dict(id="M1", lots=[])],
             collector_ids=["M1"], matched=["M1"], missing=[], collector_only=[],
             reference_publications=[dict(id="M1", published_at="2026-08-31T18:29:59.999999Z")],
             collector_publications=[dict(id="M1", published_at="2026-08-31T23:59:59.999999+05:30")]),
        dict(source="river", stratum="municipality", label="September",
             start="2026-09-01", end="2026-09-30",
             reference_citation="River register August–September", collector_citation="River export August–September",
             reference_status="observed", reference_count=1, invitations=[dict(id="M2", lots=[])],
             collector_ids=["M2"], matched=["M2"], missing=[], collector_only=[],
             reference_publications=[dict(id="M2", published_at="2026-08-31T18:30:00Z")],
             collector_publications=[dict(id="M2", published_at="2026-09-01T00:00:00+05:30")]),
    ],
    7: [
        dict(_ORCHARD, label="Road maintenance", reference_count=5,
             invitations=[dict(id=k, lots=[]) for k in ("A1", "A2", "A3", "A4", "A5")],
             collector_ids=["A1", "A2", "A3", "A5"], matched=["A1", "A2", "A3", "A5"], missing=["A4"],
             lifecycle=dict(
                 reference=dict(open=["A1", "A2", "A3", "A4"], closed=["A5"], unknown=[], closed_at={},
                                observations=None, updates=None, cancellations=None, outcomes=None),
                 collector=dict(open=["A1", "A2", "A3"], closed=["A5"], unknown=[], closed_at={},
                                observations=None, updates=None, cancellations=None, outcomes=None),
                 open=dict(matched=["A1", "A2", "A3"], missing=["A4"], collector_only=[], unresolved=[]),
                 events=dict(matched=None, missing=None, collector_only=None))),
    ],
    8: [
        dict(_ORCHARD, label="Well repairs", reference_count=1, invitations=[dict(id="B2", lots=[])],
             collector_ids=["B2"], matched=["B2"], missing=[],
             lifecycle=dict(
                 reference=dict(open=[], closed=["B2"], unknown=[], closed_at={},
                                observations=[_CANCEL], updates=[], cancellations=[_CANCEL], outcomes=[]),
                 collector=dict(open=["B2"], closed=[], unknown=[], closed_at={},
                                observations=[], updates=[], cancellations=[], outcomes=[]),
                 open=dict(matched=[], missing=[], collector_only=["B2"], unresolved=[]),
                 events=dict(matched=[], missing=[_CANCEL], collector_only=[]))),
    ],
    9: [
        dict(_ORCHARD, label="Canal works", reference_count=1, invitations=[dict(id="NIT-6", lots=["01", "02"])],
             collector_ids=["NIT-6"], matched=["NIT-6"], missing=[],
             lifecycle=dict(
                 reference=dict(open=["NIT-6"], closed=[], unknown=[], closed_at={},
                                observations=[_UPDATE, _UPDATE], updates=[_UPDATE], cancellations=[], outcomes=[]),
                 collector=dict(open=["NIT-6"], closed=[], unknown=[], closed_at={},
                                observations=[], updates=[], cancellations=[], outcomes=[]),
                 open=dict(matched=["NIT-6"], missing=[], collector_only=[], unresolved=[]),
                 events=dict(matched=[], missing=[_UPDATE], collector_only=[]))),
    ],
    10: [
        dict(_ORCHARD, label="Footbridge", reference_count=1, invitations=[dict(id="D4", lots=[])],
             collector_ids=["D4"], matched=["D4"], missing=[],
             lifecycle=dict(
                 reference=dict(open=[], closed=["D4"], unknown=[], closed_at={"D4": "2026-09-30T23:00:00+05:30"},
                                observations=[_AWARD], updates=[], cancellations=[], outcomes=[_AWARD]),
                 collector=dict(open=[], closed=["D4"], unknown=[], closed_at={"D4": "2026-09-30T17:30:00Z"},
                                observations=[_CAPTURED_AWARD], updates=[], cancellations=[], outcomes=[_CAPTURED_AWARD]),
                 open=dict(matched=[], missing=[], collector_only=[], unresolved=[]),
                 events=dict(matched=[_AWARD], missing=[], collector_only=[]))),
    ],
    11: [
        dict(source="ridge", stratum="municipality", label="Park paths", start="2026-11-01", end="2026-11-07",
             reference_citation="ridge bulletin ending 2026-11-07", reference_status="observed", reference_count=1,
             invitations=[dict(id="P3", lots=["01", "02"])],
             collector_citation="ridge export ending 2026-11-07", collector_ids=["P3"],
             matched=["P3"], missing=[], collector_only=[],
             files=dict(reference=[_ANNEX_A, _ANNEX_B], collector=[_ANNEX_A],
                        matched=[_ANNEX_A], missing=[_ANNEX_B], collector_only=[])),
    ],
    12: [
        dict(source="ridge", stratum="municipality", label="Reading room", start="2026-11-08", end="2026-11-14",
             reference_citation="ridge bulletin ending 2026-11-14", reference_status="observed", reference_count=1,
             invitations=[dict(id="L9", lots=[])],
             collector_citation="ridge export ending 2026-11-14", collector_ids=["L9"],
             matched=["L9"], missing=[], collector_only=[],
             files=dict(reference=[_DRAWING], collector=[_DRAWING], matched=[_DRAWING], missing=[], collector_only=[])),
    ],
    13: [
        dict(source="harbour", stratum="municipality", label="Active notices", start="2026-11-16", end="2026-11-16",
             reference_citation="Harbour register 2026-11-16", reference_status="observed", reference_count=2,
             invitations=[dict(id="H1", lots=[]), dict(id="H2", lots=[])],
             collector_citation="harbour export ending 2026-11-16", collector_ids=["H1"],
             matched=["H1"], missing=["H2"], collector_only=[],
             reference_snapshot=dict(issuer_stated_total=dict(scope="active_notices", count=12),
                                     observed_at=None, bulletin=None)),
    ],
    14: [
        dict(source="harbour", stratum="municipality", label="Morning register", start="2026-11-17", end="2026-11-17",
             reference_citation="Harbour register 2026-11-17", reference_status="observed", reference_count=2,
             invitations=[dict(id="H3", lots=[]), dict(id="H4", lots=[])],
             collector_citation="harbour export ending 2026-11-17", collector_ids=["H4"],
             matched=["H4"], missing=["H3"], collector_only=[],
             reference_snapshot=dict(issuer_stated_total=None, observed_at="2026-11-17T11:07:00+05:30", bulletin=None)),
    ],
    15: [
        dict(source="harbour", stratum="municipality", label="Harbour improvements",
             start="2026-11-18", end="2026-11-18",
             reference_citation="Harbour register 2026-11-18", reference_status="observed", reference_count=2,
             invitations=[dict(id="H5", lots=[]), dict(id="H6", lots=[])],
             collector_citation="harbour export ending 2026-11-18", collector_ids=["H5"],
             matched=["H5"], missing=["H6"], collector_only=[],
             reference_snapshot=dict(issuer_stated_total=None, observed_at=None,
                                     bulletin=dict(id="Harbour official bulletin 47", page=4))),
    ],
    16: [
        dict(source="marsh", stratum="municipality", label="Flood gates", start="2026-11-19", end="2026-11-19",
             reference_citation="Marsh register 2026-11-19", reference_status="pending_adjudication",
             reference_count=None, invitations=[dict(id="NIT-0022", lots=[]), dict(id="NIT-0026", lots=[])],
             collector_citation="marsh export ending 2026-11-19", collector_ids=["NIT-0017", "NIT-0022"],
             matched=["NIT-0022"], missing=["NIT-0026"], collector_only=None,
             transcriptions=[
                 dict(page=3, row=1, readings=[dict(transcriber="t1", id="NIT-0017"),
                                               dict(transcriber="t2", id="NIT-0019")],
                      decision=None, status="needs_independent_adjudication", confirmed_id=None),
                 dict(page=3, row=2, readings=[dict(transcriber="t1", id="NIT-0022"),
                                               dict(transcriber="t2", id="NIT-0022")],
                      decision=None, status="agreed", confirmed_id="NIT-0022"),
                 dict(page=3, row=3, readings=[dict(transcriber="t1", id="NIT-0026"),
                                               dict(transcriber="t2", id="NIT-0026")],
                      decision=None, status="agreed", confirmed_id="NIT-0026")]),
    ],
    17: [
        dict(source="marsh", stratum="municipality", label="Canal banks", start="2026-11-20", end="2026-11-20",
             reference_citation="Marsh register 2026-11-20", reference_status="observed", reference_count=2,
             invitations=[dict(id="NIT  0043", lots=[]), dict(id="NIT-0046", lots=[])],
             collector_citation="marsh export ending 2026-11-20", collector_ids=["NIT  0034", "NIT-0046"],
             matched=["NIT-0046"], missing=["NIT  0043"], collector_only=["NIT  0034"],
             transcriptions=[
                 dict(page=3, row=1, readings=[dict(transcriber="t1", id="NIT  0034"),
                                               dict(transcriber="t2", id="NIT  0043")],
                      decision=dict(adjudicator="a3", id="NIT  0043", reason="Printed NIT ends in 43 on the signed page"),
                      status="adjudicated", confirmed_id="NIT  0043"),
                 dict(page=3, row=2, readings=[dict(transcriber="t1", id="NIT-0046"),
                                               dict(transcriber="t2", id="NIT-0046")],
                      decision=None, status="agreed", confirmed_id="NIT-0046")]),
    ],
    18: [
        dict(source="mill", stratum="district site", label="Weir repairs", start="2026-11-21", end="2026-11-21",
             reference_citation="mill bulletin ending 2026-11-21", reference_status="observed", reference_count=3,
             invitations=[dict(id=k, lots=[]) for k in ("W10", "W8", "W9")],
             collector_citation="mill export ending 2026-11-21", collector_ids=["W8"],
             matched=["W8"], missing=["W10", "W9"], collector_only=[],
             register_rows=[dict(row_id="p2r1", id="W8"), dict(row_id="p2r2", id="W9"), dict(row_id="p2r3", id="W10")],
             row_traces=[dict(row_id="p2r3", fetched=False, id_parse=None),
                         dict(row_id="p2r2", fetched=True, id_parse="failed")],
             misses=[dict(id="W9", row_id="p2r2", classification="parsing"),
                     dict(id="W10", row_id="p2r3", classification="discovery")],
             files=dict(reference=None, collector=None, matched=None, missing=None, collector_only=None,
                        availability=None)),
    ],
    19: [
        dict(source="mill", stratum="district site", label="Sluice gates", start="2026-11-22", end="2026-11-22",
             reference_citation="mill bulletin ending 2026-11-22", reference_status="observed", reference_count=1,
             invitations=[dict(id="G4", lots=["01", "02"])],
             collector_citation="mill export ending 2026-11-22", collector_ids=["G4"],
             matched=["G4"], missing=[], collector_only=[],
             register_rows=[dict(row_id="p3r1", id="G4")], row_traces=None, misses=[],
             files=dict(reference=[_BROKEN, _LISTED], collector=[_LISTED], matched=[_LISTED], missing=[],
                        collector_only=[], availability=[
                            dict(_BROKEN, classification="referenced_inaccessible_file"),
                            dict(_LISTED, http_status=None, classification="unknown")])),
    ],
}


def _expected(number):
    return dict(unit="invitation", coverage="unknown", windows=deepcopy(FACTS[number]))


def _freeze(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def verify(number, decision):
    expected = _expected(number)
    if _freeze(decision) != _freeze(expected):
        raise AssertionError(f"Unexpected baseline for P007.{number:02}")


def merge_readings(panel):
    """Simulate reusing the first transcription for both entries before comparison."""
    changed = deepcopy(panel)
    readings = changed["transcriptions"][0]["reference"]["rows"][0]["readings"]
    readings[1]["id"] = readings[0]["id"]
    return baseline(changed)


def corrupt(number, decision):
    changed = deepcopy(decision)
    windows = changed["windows"]
    if number == 1:
        invitations = windows[0]["invitations"]
        invitations.append(deepcopy(invitations[0]))
    elif number == 2:
        del windows[1]
    elif number == 3:
        windows[0]["label"] = " ".join(windows[0]["label"].split())
    elif number == 4:
        del windows[0]
    elif number == 5:
        windows[1].update(reference_status="unconfirmed", reference_count=None, invitations=None,
                          reference_publications=[], matched=None, missing=None, collector_only=None)
    elif number == 6:
        windows[1]["reference_publications"][0]["published_at"] = ""
    elif number == 7:
        del windows[0]["lifecycle"]["reference"]["open"]
    elif number == 8:
        windows[0]["lifecycle"]["reference"]["cancellations"][0]["raw"] = ""
    elif number == 9:
        updates = windows[0]["lifecycle"]["reference"]["updates"]
        updates.append(dict(updates[0]))
    elif number == 10:
        del windows[0]["lifecycle"]["reference"]["outcomes"]
    elif number == 11:
        del windows[0]["files"]["reference"][1]
    elif number == 12:
        del windows[0]["reference_citation"]
    elif number == 13:
        del windows[0]["reference_snapshot"]["issuer_stated_total"]
    elif number == 14:
        del windows[0]["reference_snapshot"]["observed_at"]
    elif number == 15:
        del windows[0]["reference_snapshot"]["bulletin"]
    elif number == 17:
        windows[0]["transcriptions"][0]["readings"][0]["id"] = ""
    elif number == 18:
        del windows[0]["misses"][0]["classification"]
    elif number == 19:
        del windows[0]["files"]["availability"][0]["classification"]
    else:
        raise ValueError("Unknown baseline case")
    return changed


CONTROLS = {
    1: "Duplicated invitation in the reference projection",
    2: "Omitted the district window from the report",
    3: "Collapsed whitespace in the busy week label",
    4: "Dropped the independently confirmed zero window",
    5: "Removed the Saturday invitation from the weekend report",
    6: "Emptied the preserved publication time at the September boundary",
    7: "Removed the list of open invitations",
    8: "Cleared the original wording of the cancellation order",
    9: "Counted a second copy of the revised BOQ as another update",
    10: "Removed the award from the outcome report",
    11: "Removed Annexure B from the file baseline",
    12: "Detached the bulletin citation while retaining the bidder-only drawing",
    13: "Removed the issuer's total of 12 active notices from the comparison",
    14: "Removed the 11:07 IST observation instant from the sample",
    15: "Detached Harbour official bulletin 47 and page 4 while retaining the sample",
    16: "Merged both readings into NIT-0017 before comparison, turning a final-digit dispute into a false match",
    17: "Emptied the original transposed NIT reading while retaining the adjudicator's decision",
    18: "Removed the parsing classification while retaining the failed ID trace",
    19: "Removed the inaccessible file classification while retaining the public reference and HTTP 404",
}


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    decision = baseline(panel)
    verify(number, decision)
    if _freeze(panel) != frozen or _freeze(baseline(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed baseline replay")
    mutant = merge_readings(panel) if number == 16 else corrupt(number, decision)
    try:
        verify(number, mutant)
    except AssertionError:
        detected = CONTROLS[number]
    else:
        raise AssertionError("Undetected baseline mutation")
    return dict(kind="synthetic", case=f"P007.{number:02}", pocket=f"C007.{number - (number > 3):02}",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=_expected(number), decision=decision, replay="pass",
                mutation_detected=detected, result="pass")
