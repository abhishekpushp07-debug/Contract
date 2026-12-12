"""Small synthetic registers and independently specified collector populations."""


def _sample(source, stratum, label, start, end, register, export, *, zero=False):
    reference = None
    if register is not None:
        reference = dict(origin="manual", citation=f"{source} bulletin ending {end}",
                         invitations=register, zero_confirmed=zero)
    collector = dict(citation=f"{source} export ending {end}", invitations=export)
    return dict(source=source, stratum=stratum, label=label, start=start, end=end,
                reference=reference, collector=collector)


def fixture(number):
    if type(number) is not int or number not in range(1, 27):
        raise ValueError("Unknown baseline case")
    if number == 26:
        return _release_fixture()
    if number >= 20:
        return _measurement_fixture(number)
    if number >= 18:
        return _diagnostic_fixture(number)
    if number >= 16:
        return _transcription_fixture(number)
    if number >= 13:
        return _snapshot_fixture(number)
    if number >= 11:
        return _document_fixture(number)
    if number >= 7:
        return _lifecycle_fixture(number)
    if number == 1:
        invitation = dict(id="R7", lots=["west", "east", "north"])
        return dict(windows=[
            _sample("river", "municipality", "Pump replacements", "2026-04-01", "2026-04-30",
                    [invitation], ["R7", "R7"]),
        ])
    if number == 2:
        return dict(windows=[
            _sample("upland", "state portal", "Works board", "2026-05-01", "2026-05-31",
                    [dict(id=k) for k in ("A", "B", "C", "D", "E")], ["B", "A", "D", "E"]),
            _sample("oak", "district site", "District register", "2026-05-01", "2026-05-31",
                    [dict(id="C")], ["C"]),
        ])
    if number == 3:
        return dict(windows=[
            _sample("upland", "state portal", "Peak  week · road works", "2026-06-08", "2026-06-14",
                    [dict(id=k) for k in ("W1", "W2", "W3", "W4", "W5", "W6")],
                    ["W1", "W3", "W4", "W5", "W6", "W8"]),
        ])
    if number == 4:
        return dict(windows=[
            _sample("river", "municipality", "Quiet month", "2026-07-01", "2026-07-31", [], [], zero=True),
            _sample("river", "municipality", "Unreviewed month", "2026-08-01", "2026-08-31", None, []),
        ])
    if number == 5:
        return dict(batches=[dict(
            source="oak", stratum="district site",
            windows=[dict(label="Friday", start="2026-08-07", end="2026-08-07"),
                     dict(label="Weekend", start="2026-08-08", end="2026-08-09")],
            reference=dict(origin="manual", citation="Oak register 7–9 August", invitations=[
                dict(id="S8", published_at="2026-08-07T18:30:00Z"),
            ]),
            collector=dict(citation="Oak export 7–9 August", invitations=[]),
        )])
    return dict(batches=[dict(
        source="river", stratum="municipality",
        windows=[dict(label="August", start="2026-08-01", end="2026-08-31"),
                 dict(label="September", start="2026-09-01", end="2026-09-30")],
        reference=dict(origin="manual", citation="River register August–September", invitations=[
            dict(id="M2", published_at="2026-08-31T18:30:00Z"),
            dict(id="M1", published_at="2026-08-31T18:29:59.999999Z"),
        ]),
        collector=dict(citation="River export August–September", invitations=[
            dict(id="M1", published_at="2026-08-31T23:59:59.999999+05:30"),
            dict(id="M2", published_at="2026-09-01T00:00:00+05:30"),
        ]),
    )])


def _lifecycle_fixture(number):
    official, captured = [], []
    if number == 7:
        label = "Road maintenance"
        register = [dict(id=k, status="open") for k in ("A1", "A2", "A3", "A4")]
        register.append(dict(id="A5", status="closed"))
        export = [dict(id=k, status="open") for k in ("A3", "A1", "A2")]
        export.append(dict(id="A5", status="closed"))
        official = captured = None
    elif number == 8:
        label = "Well repairs"
        register = [dict(id="B2", status="closed")]
        export = [dict(id="B2", status="open")]
        official = [dict(invitation="B2", id="CO-8", kind="cancellation",
                         published_at="2026-10-08T10:00:00+05:30", raw="Order  8 · Tender cancelled")]
    elif number == 9:
        label = "Canal works"
        register = [dict(id="NIT-6", status="open", lots=[lot]) for lot in ("02", "01")]
        export = [dict(id="NIT-6", status="open")]
        official = [dict(invitation="NIT-6", id="BOQ-2", kind="boq_revision",
                         published_at="2026-10-09T04:30:00Z", raw="Revised BOQ · issue 2") for _ in register]
    else:
        label = "Footbridge"
        register = [dict(id="D4", status="closed", closed_at="2026-09-30T23:00:00+05:30")]
        export = [dict(id="D4", status="closed", closed_at="2026-09-30T17:30:00Z")]
        official = [dict(invitation="D4", id="AW-1", kind="award",
                         published_at="2026-10-01T00:00:00+05:30", raw="Award · D4")]
        captured = [dict(invitation="D4", id="AW-1", kind="award",
                         published_at="2026-09-30T18:30:00Z", raw="Award · D4")]
    window = _sample("orchard", "district site", label, "2026-10-01", "2026-10-31", register, export)
    window["reference"]["events"] = official
    window["collector"]["events"] = captured
    return dict(lifecycles=[window])


def _document_fixture(number):
    if number == 11:
        window = _sample("ridge", "municipality", "Park paths", "2026-11-01", "2026-11-07",
                         [dict(id="P3", lots=["01", "02"])], ["P3"])
        window["reference"]["files"] = [
            dict(invitation="P3", id="Annexure A", kind="annexure", status="public"),
            dict(invitation="P3", lot="02", id="Annexure B", kind="annexure", status="public"),
        ]
        window["collector"]["files"] = [
            dict(invitation="P3", id="Annexure A", kind="annexure", status="public"),
        ]
    else:
        window = _sample("ridge", "municipality", "Reading room", "2026-11-08", "2026-11-14",
                         [dict(id="L9")], ["L9"])
        window["reference"]["files"] = [
            dict(invitation="L9", id="Plan-4", kind="drawing", status="bidder_only"),
        ]
        window["collector"]["files"] = [
            dict(invitation="L9", id="Plan-4", kind="drawing", status="bidder_only"),
        ]
    return dict(documents=[window])


def _snapshot_fixture(number):
    total = observed = bulletin = None
    if number == 13:
        day, label = "2026-11-16", "Active notices"
        register, export = [dict(id="H1"), dict(id="H2")], ["H1"]
        total = dict(scope="active_notices", count=12)
    elif number == 14:
        day, label = "2026-11-17", "Morning register"
        register, export = [dict(id="H3"), dict(id="H4")], ["H4"]
        observed = "2026-11-17T11:07:00+05:30"
    else:
        day, label = "2026-11-18", "Harbour improvements"
        register, export = [dict(id="H5"), dict(id="H6")], ["H5"]
        bulletin = dict(id="Harbour official bulletin 47", page=4)
    window = _sample("harbour", "municipality", label, day, day, register, export)
    window["reference"].update(citation=f"Harbour register {day}", issuer_stated_total=total,
                               observed_at=observed, bulletin=bulletin)
    return dict(snapshots=[window])


def _transcription_fixture(number):
    def pair(row, first, second, decision=None):
        return dict(page=3, row=row, readings=[dict(transcriber="t1", id=first), dict(transcriber="t2", id=second)],
                    decision=decision)

    if number == 16:
        day, label = "2026-11-19", "Flood gates"
        entries = [pair(1, "NIT-0017", "NIT-0019"), pair(2, "NIT-0022", "NIT-0022"),
                   pair(3, "NIT-0026", "NIT-0026")]
        export = ["NIT-0017", "NIT-0022"]
    else:
        day, label = "2026-11-20", "Canal banks"
        decision = dict(adjudicator="a3", id="NIT  0043", reason="Printed NIT ends in 43 on the signed page")
        entries = [pair(1, "NIT  0034", "NIT  0043", decision), pair(2, "NIT-0046", "NIT-0046")]
        export = ["NIT  0034", "NIT-0046"]
    window = _sample("marsh", "municipality", label, day, day, None, export)
    window["reference"] = dict(origin="manual", citation=f"Marsh register {day}", rows=entries)
    return dict(transcriptions=[window])


def _diagnostic_fixture(number):
    if number == 18:
        window = _sample("mill", "district site", "Weir repairs", "2026-11-21", "2026-11-21",
                         [dict(id="W8", row_id="p2r1"), dict(id="W9", row_id="p2r2"),
                          dict(id="W10", row_id="p2r3")], ["W8"])
        window["reference"]["files"] = None
        window["collector"].update(files=None, row_traces=[
            dict(row_id="p2r3", fetched=False, id_parse=None),
            dict(row_id="p2r2", fetched=True, id_parse="failed"),
        ])
    else:
        window = _sample("mill", "district site", "Sluice gates", "2026-11-22", "2026-11-22",
                         [dict(id="G4", row_id="p3r1", lots=["01", "02"])], ["G4"])
        window["reference"]["files"] = [
            dict(invitation="G4", lot="01", id="Rates", kind="boq", status="public", http_status=404),
            dict(invitation="G4", lot="02", id="Rates", kind="boq", status="public"),
        ]
        window["collector"].update(row_traces=None, files=[
            dict(invitation="G4", lot="02", id="Rates", kind="boq", status="public"),
        ])
    return dict(diagnostics=[window])


def _measurement(day, label, invitations, collected):
    window = _sample("terrace", "municipality", label, day, day, invitations, collected)
    window["reference"].update(amendments=None, files=None)
    window["collector"].update(amendments=None, found_files=None)
    return window


def _measurement_fixture(number):
    if number == 20:
        window = _measurement("2026-11-23", "Water works", [dict(id=f"N{i:02}") for i in range(1, 21)],
                              [f"N{i:02}" for i in range(18, 0, -1)] + ["N02", "N30"])
    elif number == 21:
        def amendment(i):
            return dict(invitation="T4", id=f"M{i}", kind="amendment",
                        published_at=f"2026-11-24T0{i}:00:00Z", raw=f"Change order {i}")

        window = _measurement("2026-11-24", "Supply contracts", [dict(id="T4")], ["T4"])
        window["reference"]["amendments"] = [amendment(i) for i in range(1, 9)]
        window["collector"]["amendments"] = [amendment(i) for i in (2, 3, 1, 4, 5, 6, 6)]
    elif number == 22:
        def schedule(key):
            return dict(invitation="T6", id=key, lot="01", kind="boq", status="public")

        window = _measurement("2026-11-25", "Pump schedules", [dict(id="T6", lots=["01"])], ["T6"])
        listed = [dict(schedule(key), accessible=True) for key in "ABCDEF"]
        listed.extend([dict(schedule("G"), accessible=False), dict(schedule("H"), status="bidder_only"),
                       dict(schedule("I"), accessible=None)])
        window["reference"]["files"] = listed
        window["collector"]["found_files"] = [schedule(key) for key in "DBAECA"]
    elif number == 23:
        window = _measurement("2026-11-26", "Culverts", [dict(id=k) for k in ("K1", "K2", "K3")], ["K3", "K1"])
    elif number == 24:
        window = _sample("terrace", "municipality", "Night shift", "2026-11-27", "2026-11-27", None, ["V6"])
        window["collector"].update(amendments=None, found_files=None)
        window["gap_reason"] = "Archive unavailable during register check"
    else:
        window = _measurement("2026-11-28", "Village roads", [dict(id="V8"), dict(id="V7")], ["V9", "V7"])
        window["reference"]["files"] = [
            dict(invitation="V7", id="Works", kind="boq", status="public", accessible=True),
            dict(invitation="V7", id="Rates", kind="boq", status="public", accessible=True),
        ]
        window["collector"]["found_files"] = [dict(invitation="V7", id="Works", kind="boq", status="public")]
        return dict(measurements=[window], export=True)
    return dict(measurements=[window])


def _release_fixture():
    def release(key, predecessor, stamp, reason, invitation):
        row = _measurement("2026-11-29", "Reservoir", [dict(id=invitation)], ["R12"])
        review = dict(reviewer="auditor-b", approved=True, reviewed_at=stamp, reason=reason)
        return dict(id=key, predecessor=predecessor, prepared_by="clerk-a", review=review,
                    panel=dict(measurements=[row]))

    return dict(read="r1", releases=[
        release("r1", None, "2026-11-30T09:00:00Z", "Checked against register copy", "R12"),
        release("r2", "r1", "2026-12-01T09:00:00Z", "Signed page confirms transposition to R21", "R21"),
    ])
