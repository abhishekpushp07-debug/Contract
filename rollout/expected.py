"""Independent projections of evidence and positions in each public example."""


def _row(source="oak", rank=1, revision="a", selected=True, **facts):
    return dict(revision=revision, selected=selected, source=source, rank=rank,
                coverage="unknown", activation_allowed=False, **facts)


def _backlog():
    return [
        _row("district", new_count=3, credited_ids=["D01", "D02", "D03"], score=1.5, previous_rank=None),
        _row("coast", 2, score=0.5, previous_rank=None),
        _row("municipality", 3, sample_size=1, new_count=0, score=0.0, previous_rank=None),
        _row("coast", 1, "b", False, previous_rank=2, score=0.5),
        _row("district", 2, "b", False, previous_rank=1, cadence_days=4, score=0.375),
        _row("municipality", 3, "b", False, new_count=0, score=0.0, previous_rank=3),
        _row("coast", 1, "c", False, previous_rank=1, score=0.5),
        _row("municipality", 2, "c", False, new_count=0, score=0.0, previous_rank=3),
        _row("district", 3, "c", False, previous_rank=2, holds=["access_review"],
             credited_ids=[], score=0.0, potential_score=0.375),
    ]


def expected(n):
    if n == 26:
        return _backlog()
    if n == 10:
        return [
            _row(archive=dict(start="2026-01-01", end="2026-01-15", citation="Archive index 2026-01-15")),
            _row(revision="b", selected=False, predecessor="a",
                 archive=dict(start="2026-01-01", end="2026-02-15", citation="Archive index 2026-02-15")),
        ]
    if n == 21:
        groups = {"host-review": ["oak", "pine"]}
        return [_row("pine", dependency_groups=groups, holds=["dependency"], credited_ids=[]),
                _row("oak", 2, dependency_groups=groups, holds=["dependency"], credited_ids=[])]
    if n == 23:
        return [_row(name, rank, region=region, omitted_regions=["north", "west"])
                for rank, (name, region) in enumerate(
                    [("ash", "east"), ("fir", "east"), ("elm", "east"), ("bay", "north")], 1)]
    values = {
        1: dict(sample_size=10, new_count=8, new_ids=["N03", "N04", "N05", "N06", "N07", "N08", "N09", "N10"]),
        2: dict(sample_size=10, overlap_ids=["N01", "N02", "N03", "N04", "N05", "N06"], new_count=4),
        3: dict(new_count=0, amendment_count=2, new_amendments=[
            dict(invitation="N01", id="R1", kind="extension"), dict(invitation="N01", id="R2", kind="extension")]),
        4: dict(lot_count=40, sample_size=10, lots_per_invitation=4.0),
        5: dict(document_access="9/12"),
        6: dict(district_yield="7/10"),
        7: dict(maintenance=dict(repair_frequency="3/30", changes="0/30", repairs_per_month=3.0,
                                 stability=1.0), effort=5.0, score=0.2),
        8: dict(maintenance=dict(repair_frequency="0/28", changes="4/28", repairs_per_month=0.0,
                                 stability=0.5), score=0.25),
        9: dict(rights=None, holds=["access_review"], access_review=True, score=0.0),
        11: dict(languages=["en", "hi"], language_cost=2, effort=4.0),
        12: dict(demand={"bridges": dict(count=3, requests=[dict(id="r1", citation="ledger 1"),
                                                            dict(id="r2", citation="ledger 2"),
                                                            dict(id="r3", citation="ledger 3")])}),
        13: dict(buyer_gaps=[dict(id="roads", kind="state", state="Hills")]),
        14: dict(buyer_gaps=[dict(id="town", kind="urban", state="Hills")]),
        15: dict(sample_size=100, sector_percent={"water": 80.0, "roads": 20.0}),
        16: dict(sample_size=28, new_count=8, score=4.0,
                 credited_ids=["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08"]),
        17: dict(sample_size=5, new_count=1, uncertainty="small"),
        18: dict(tier="pilot", holds=["pilot_validation"], potential_score=10.0, score=0.0),
        19: dict(tier="national_anchor", buyer_reach=12, sample_size=24),
        20: dict(tier="long_tail", new_count=0, amendment_count=2, score=0.5,
                 credited_amendments=[["N01", "R1"], ["N01", "R2"]]),
        22: dict(tier="pilot", holds=["boq_target"], boq_complete="8/10",
                 pilot=dict(validated=True, target_percent=90, target_met=False), score=0.0),
        24: dict(review_due=True, holds=["deferred"]),
        25: dict(deferred=dict(reason="No indexed archive  beyond current notices", review_on="2026-01-15")),
    }
    return [_row(**values[n])]
