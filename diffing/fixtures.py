"""Fictional issued files, reviewed copies and orders for offline demonstrations."""
from base64 import b64decode, b64encode
from hashlib import sha256

from boq.fixtures import HEAD, _xml, book, line
from ingestion.fixtures import example, joint
from ingestion.packages import SPREADSHEET
from inspection.fixtures import pdf as protected
from linking.fixtures import request as amendment
from pdftext.fixtures import pdf
from transfers import binding
from workbook.fixtures import package, sheet

from .evidence import packet_hash


def request(before, after, **options):
    old = dict(complete=True, citation="Issue register, earlier packet", files=before)
    new = dict(complete=True, citation="Issue register, later packet", files=after)
    return dict(old=old, new=new, old_hash=packet_hash(old), new_hash=packet_hash(new), **options)


def bill(rows, **options):
    saved = book(rows, **options)
    return dict(sha256=saved["sha256"], source=saved["workbook"])


def _pdf(pages, footer=None):
    leaves = []
    for lines in pages:
        runs = [(40, 680-16*i, text) for i, text in enumerate(lines)]
        if footer:
            runs.append((40, footer, "Printed 12 April 2025"))
        leaves.append(dict(runs=runs))
    return pdf(leaves)


def _saved(file, data, *, moved=False, june=False):
    transfer = file["transfer"]
    if moved:
        locator = transfer["locator"]
        capture = locator["history"][0]["detail"]["capture"]
        body = b64decode(capture["body_b64"]).replace(b"docs/form1", b"moved/form1")
        capture.update(body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
        locator["public_paths"][1] = locator["public_paths"][1].replace("docs/form1", "moved/form1")
        transfer["steps"][0]["binding"] = transfer["grant"]["binding"] = binding(locator, 1)
    if june:
        transfer["grant"]["expires"] = "2026-06-04T00:00:00Z"
    workbook = data.startswith(b"PK")
    if workbook:
        file["declared_mime"] = SPREADSHEET + "sheet"
    source = example(file, readers=["workbook"] if workbook else ["pdf", "review"])
    if june:
        source["manifest"]["as_of"] = "2026-06-03T13:00:00Z"
        source["manifest"]["grants"][0]["expires"] = transfer["grant"]["expires"]
    return dict(sha256=sha256(data).hexdigest(), source=source)


def document(*pages, name="SBD.pdf", label="SBD", role="sbd", footer=None, encrypted=False, **options):
    data = protected(encrypted=True) if encrypted else _pdf(pages, footer)
    file, = joint([(label, role, data, name, None)])
    return _saved(file, data, **options)


def _files(revised, many=False):
    sbd = _pdf([["1 Eligibility minimum 4 years." if revised else "1 Eligibility minimum 2 years."]])
    entries = [("SBD", "sbd", sbd, "SBD.pdf", None)]
    if many:
        for i in range(1, 8):
            body = _pdf([[f"Annexure {i}: Map."]])
            entries.append((f"Annexure {i}", "annexure", body, f"Map-{i}.pdf", None))
    else:
        xml = _xml(HEAD, 1, None) + _xml(line(qty=9 if revised else 7), 2, None)
        body = package([("BOQ", "visible", sheet(xml))])
        entries.append(("BOQ", "boq", body, "BOQ.xlsx", None))
    files = [_saved(file, row[2]) for file, row in zip(joint(entries), entries, strict=True)]
    return files[::-1] if revised else files


def _order(panel, june=False, **terms):
    source = panel["new"]["files"][0]["source"]
    parent = source["manifest"]["checklist"]["invitation"]
    options = dict(payload=dict(old_hash=panel["old_hash"], new_hash=panel["new_hash"], **terms))
    if june:
        options.update(issued_on="2026-06-01", observed_at="2026-06-03T10:12:00Z")
    panel["order"] = amendment(parent, ("1",), **options)
    return panel


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown example")
    if n in (1, 25):
        return request(_files(False, n == 25), _files(True, n == 25))
    if n == 2:
        def annex(code):
            label = "Annexure " + code
            return document([label + ": Plans."], role="annexure", name="Plans.pdf", label=label)
        return _order(request([annex("II")], [annex("III")]),
                      replaces=dict(before="Annexure II", after="Annexure III"))
    if n == 3:
        return request([document(["1 Signature."])], [document(["1 Signature."], moved=True)])
    if n == 4:
        return request([document(["1 Signature."], name="R1.pdf")],
                       [document(["1 Signature."], name="R2.pdf")])
    if n in (5, 16):
        def leaf(p):
            return document(*[[f"{i} Drawing."] for i in range(10, 10+p-1)],
                            ["4.2 Lodge bond." if n == 5 else "6 Check site."])
        a, b = (9, 11) if n == 5 else (7, 8)
        return request([leaf(a)], [leaf(b)])
    if n in (6, 17):
        key = "R5" if n == 6 else "R9"
        return request([bill([line(code=key, qty=3)], start=11)],
                       [bill([line(code=key, qty=3 if n == 6 else 5)], start=13)])
    if n == 7:
        pages = [[f"{i} Site plan."] for i in range(1, 6)]
        drawings = [["6 Drawing A."], ["7 Drawing B."]]
        return request([document(*pages)], [document(*pages[:2], *drawings, *pages[2:])])
    if n == 8:
        return request([document(["Schedule A: Works.", "Schedule D: Tolls."])],
                       [document(["Schedule A: Works."])])
    if n == 13:
        pages = [["1 Bonds."], ["2 Fees."], ["3 Addresses."]]
        return request([document(*pages, footer=22)], [document(*pages, footer=28)])
    if n == 18:
        return request([document(["4 Eligibility: bridges.", "4 Eligibility: roads."])],
                       [document(["4 Eligibility: dams.", "4 Eligibility: substations."])])
    if n == 19:
        return request([document(["3 Qualification."])], [document(encrypted=True)])
    if n == 20:
        panel = request([document(["1 Old conditions."], june=True)],
                        [document(["1 Revised conditions."], june=True)])
        return _order(panel, june=True, effective_on="2026-06-01")
    if n == 21:
        return request([document(["1 Due 2026-05-28.", "2 A B.", "3 C D.", "4 E F."])],
                       [document(["1 Due 2026-06-02.", "2 A  B.", "3 C   D.", "4 E  F."])])
    old, new = {
        9: ("₹10 lakh", "₹1 crore"),
        10: ("3-year experience", "5-year experience"),
        11: ("offline submission", "portal submission"),
        12: ("Submit the forms.", "Submit   the forms."),
        14: ("Roads and/or bridges.", "Roads and bridges."),
        15: ("INR 5000", "INR 8000"),
        22: ("₹12 lakh", "₹10 lakh"),
        23: ("Eligibility minimum 2 years.", "Eligibility minimum 8 years."),
        24: ("INR 1000", "INR 3500"),
        26: ("Due 2026-05-01.", "Due 2026-05-11."),
    }[n]
    panel = request([document(["4 "+old])], [document(["4 "+new])])
    if n == 24:
        from .compare import replay
        panel["previous"] = replay(dict(panel, version="v1"))
    return panel
