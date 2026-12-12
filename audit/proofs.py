"""Check preserved input bindings and independent expected outcomes, then replay."""

from copy import deepcopy
from hashlib import sha256
import json

from . import baseline
from .engine import UnlinkedRelease, _metric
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


_UNMEASURED = dict(status="unmeasured", numerator=None, denominator=None, rate=None, uncertainty=None)
_NO_CHILDREN = dict(reference=None, collector=None, matched=None, missing=None, collector_only=None)


def _score(k, n, rate, lower, upper):
    return dict(status="measured", numerator=k, denominator=n, rate=rate,
                uncertainty=dict(method="Wilson", confidence=0.95, sample_size=n, lower=lower, upper=upper))


def _observation(day, label, ids, matched, missing, notices, *, extra=(), lots=(),
                 amendments=_NO_CHILDREN, files=_NO_CHILDREN, updates=_UNMEASURED, attachments=_UNMEASURED):
    return dict(source="terrace", stratum="municipality", label=label, start=day, end=day,
                reference_citation=f"terrace bulletin ending {day}", reference_status="observed",
                reference_count=len(ids), invitations=[dict(id=k, lots=list(lots)) for k in ids],
                collector_citation=f"terrace export ending {day}", collector_ids=sorted([*matched, *extra]),
                matched=matched, missing=missing, collector_only=list(extra), amendments=amendments, files=files,
                metrics=dict(notice_recall=notices, amendment_recall=updates, attachment_completeness=attachments))


_NOTICES = [f"N{i:02}" for i in range(1, 21)]
_CHANGES = [dict(invitation="T4", id=f"M{i}", kind="amendment", raw=f"Change order {i}",
                 published_at=f"2026-11-24T0{i}:00:00Z") for i in range(1, 9)]
_SCHEDULES = [dict(invitation="T6", lot="01", id=k, kind="boq", status="public") for k in "ABCDEFGHI"]
_AVAILABLE = [dict(item, accessible=True) for item in _SCHEDULES[:6]]
_WORKS = dict(invitation="V7", id="Works", kind="boq", status="public")
_FOUND = dict(_WORKS, accessible=True)
_RATES = dict(_FOUND, id="Rates")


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
    20: [_observation("2026-11-23", "Water works", _NOTICES, _NOTICES[:18], ["N19", "N20"],
                      _score(18, 20, 0.9, 0.698966, 0.972134), extra=["N30"])],
    21: [_observation("2026-11-24", "Supply contracts", ["T4"], ["T4"], [],
                      _score(1, 1, 1.0, 0.206549, 1.0),
                      amendments=dict(reference=_CHANGES, collector=_CHANGES[:6], matched=_CHANGES[:6],
                                      missing=_CHANGES[6:], collector_only=[]),
                      updates=_score(6, 8, 0.75, 0.409275, 0.928521))],
    22: [_observation("2026-11-25", "Pump schedules", ["T6"], ["T6"], [],
                      _score(1, 1, 1.0, 0.206549, 1.0), lots=["01"],
                      files=dict(reference=[*_AVAILABLE, dict(_SCHEDULES[6], accessible=False),
                                            dict(_SCHEDULES[7], status="bidder_only"),
                                            dict(_SCHEDULES[8], accessible=None)],
                                 collector=_SCHEDULES[:5], matched=_AVAILABLE[:5], missing=_AVAILABLE[5:],
                                 collector_only=[]),
                      attachments=_score(5, 6, 5 / 6, 0.436497, 0.969947))],
    23: [_observation("2026-11-26", "Culverts", ["K1", "K2", "K3"], ["K1", "K3"], ["K2"],
                      _score(2, 3, 2 / 3, 0.20766, 0.938508))],
    24: [dict(source="terrace", stratum="municipality", label="Night shift",
              start="2026-11-27", end="2026-11-27", gap_reason="Archive unavailable during register check",
              reference_citation=None, reference_status="missing", reference_count=None, invitations=None,
              collector_citation="terrace export ending 2026-11-27", collector_ids=["V6"],
              matched=None, missing=None, collector_only=None, amendments=_NO_CHILDREN, files=_NO_CHILDREN,
              metrics=dict(notice_recall=_UNMEASURED, amendment_recall=_UNMEASURED,
                           attachment_completeness=_UNMEASURED))],
    25: [dict(_observation("2026-11-28", "Village roads", ["V7", "V8"], ["V7"], ["V8"],
                           _score(1, 2, 0.5, 0.094531, 0.905469), extra=["V9"],
                           files=dict(reference=[_RATES, _FOUND], collector=[_WORKS], matched=[_FOUND],
                                      missing=[_RATES], collector_only=[]),
                           attachments=_score(1, 2, 0.5, 0.094531, 0.905469)),
              reconciliation=dict(notices=[dict(id="V7", outcome="matched"), dict(id="V8", outcome="missing"),
                                           dict(id="V9", outcome="collector_only")], amendments=None,
                                  files=[dict(_FOUND, outcome="matched"), dict(_RATES, outcome="missing")]))],
}


def _expected_history():
    original = _observation("2026-11-29", "Reservoir", ["R12"], ["R12"], [], _score(1, 1, 1.0, 0.206549, 1.0))
    corrected = _observation("2026-11-29", "Reservoir", ["R21"], [], ["R21"],
                             _score(0, 1, 0.0, 0.0, 0.793451), extra=["R12"])
    first = dict(id="r1", predecessor=None, predecessor_sha256=None, prepared_by="clerk-a",
                 review=dict(reviewer="auditor-b", approved=True, reviewed_at="2026-11-30T09:00:00Z",
                             reason="Checked against register copy"), windows=[original])
    first_digest = sha256(_freeze(first).encode()).hexdigest()
    second = dict(id="r2", predecessor="r1", predecessor_sha256=first_digest, prepared_by="clerk-a",
                  review=dict(reviewer="auditor-b", approved=True, reviewed_at="2026-12-01T09:00:00Z",
                              reason="Signed page confirms transposition to R21"), windows=[corrected])
    return dict(unit="invitation", coverage="unknown", identities_verified=False, current="r2", read="r1",
                windows=[original], history=[dict(first, status="superseded", sha256=first_digest),
                                             dict(second, status="current", sha256=sha256(_freeze(second).encode()).hexdigest())])


def _expected(number):
    if number == 26:
        return deepcopy(_expected_history())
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


def drop_predecessor(panel):
    """Retry the same historical read after detaching the correction from its parent."""
    changed = deepcopy(panel)
    changed["releases"][-1]["predecessor"] = None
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
    elif number == 20:
        del windows[0]["metrics"]["notice_recall"]
    elif number == 21:
        del windows[0]["metrics"]["amendment_recall"]
    elif number == 22:
        subset = dict(windows[0]["files"], missing=[])
        windows[0]["metrics"]["attachment_completeness"] = _metric(subset)
    elif number == 23:
        del windows[0]["metrics"]["notice_recall"]["uncertainty"]
    elif number == 24:
        windows[0]["metrics"]["notice_recall"]["rate"] = 0.0
    elif number == 25:
        del windows[0]["reconciliation"]["notices"][1]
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
    20: "Dropped the notice recall calculation while retaining the invitation sample",
    21: "Dropped amendment recall while retaining the change orders",
    22: "Divided the found files by the matched subset, falsely reporting a perfect score",
    23: "Removed the uncertainty interval for the three-invitation sample",
    24: "Reported zero recall for the day the archive was unavailable",
    25: "Removed the unmatched invitation from the exported comparison",
    26: "Detached the corrected release from its predecessor and retried the historical read",
}


def _detect_mutation(number, panel, decision):
    if number == 26:
        try:
            drop_predecessor(panel)
        except UnlinkedRelease:
            return CONTROLS[number]
    else:
        mutant = merge_readings(panel) if number == 16 else corrupt(number, decision)
        try:
            verify(number, mutant)
        except AssertionError:
            return CONTROLS[number]
    raise AssertionError("Undetected baseline mutation")


def prove(number):
    panel = fixture(number)
    frozen = _freeze(panel)
    decision = baseline(panel)
    verify(number, decision)
    if _freeze(panel) != frozen or _freeze(baseline(json.loads(frozen))) != _freeze(decision):
        raise AssertionError("Changed input or failed baseline replay")
    detected = _detect_mutation(number, panel, decision)
    return dict(kind="synthetic", case=f"P007.{number:02}", pocket=f"C007.{number - (number > 3):02}",
                fixture=panel, input_sha256=sha256(frozen.encode()).hexdigest(),
                expected=_expected(number), decision=decision, replay="pass",
                mutation_detected=detected, result="pass")
