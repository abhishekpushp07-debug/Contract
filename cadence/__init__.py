"""Rehearse a source's cadence locally without authorizing any collection."""
from policy.model import fields, require

from .calendar import calendar
from .core import source_key
from .history import versions
from .dispatch import dispatch, headroom, volume
from .plan import plan
from .traffic import traffic
from .measure import band, frequency, health, refresh, timing, visibility


_OPERATIONS = dict(refresh=refresh, frequency=frequency, visibility=visibility, traffic=traffic,
                   plan=plan, dispatch=dispatch, timing=timing, headroom=headroom, volume=volume,
                   versions=versions, band=band, calendar=calendar)


def simulate(panel):
    fields(panel, "source op inputs")
    key = source_key(panel["source"])
    op = panel["op"]
    if op == "health":
        result = health(panel["inputs"], panel["source"])
    else:
        require(isinstance(op, str) and op in _OPERATIONS, "Unknown cadence operation")
        result = _OPERATIONS[op](panel["inputs"])
    return dict(source_key=key, op=op, result=result)
