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
    if type(number) is not int or number not in (1, 2, 3, 4):
        raise ValueError("Unknown baseline case")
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
    return dict(windows=[
        _sample("river", "municipality", "Quiet month", "2026-07-01", "2026-07-31", [], [], zero=True),
        _sample("river", "municipality", "Unreviewed month", "2026-08-01", "2026-08-31", None, []),
    ])
