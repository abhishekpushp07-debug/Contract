"""Fictional source files reproducing quantities and coordinates cited in the archive."""
from hashlib import sha256

from boq.fixtures import _source
from diffing.fixtures import bill, request
from pdftext.fixtures import pdf
from tables.fixtures import grid


def academic(reference):
    before = bill([["1", "C1", "M25 footings", "Cum", 560, None, None]],
                  name="Civil + Structure BOQ", start=205, reference=reference)
    after = bill([["1", "C1", "M25 footings", 590, "Cum", None]],
                 header=["Serial", "Code", "Description", "Qty", "Unit", "Rate"],
                 name="BOQ TO SEND", start=199, reference=reference)
    return request([before], [after])


def walkway(reference):
    table = grid([["Serial", "Code", "Description", "Qty", "Unit", "Rate"],
                  ["6", "SS-6.10", "Structural steel", "8", "MT", None]],
                 widths=[64, 78, 149, 69, 52, 68])
    regions = [dict(page=3, box=table.pop("box"))]
    saved = pdf([dict(runs=[(60, 680, "Request for quotation")]),
                 dict(runs=[(60, 680, "Annexure 1")]), table])
    source = _source(saved, "Annexure.pdf", "A", reference, ["pdf", "review"])
    before = dict(source=source, sha256=sha256(saved).hexdigest(), regions=regions)
    after = bill([["6", "SS-6.10", "Structural steel", "MT", None, None, 17, None]],
                 header=["Serial", "Code", "Description", "Unit", "GST", "Amount", "Qty", "Rate"],
                 name="BOQ", start=62, reference=reference)
    return request([before], [after])
