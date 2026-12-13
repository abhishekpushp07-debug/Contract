"""Construct original source files and blind reviewer observations for offline examples."""
from copy import deepcopy
from hashlib import sha256

from boq.fixtures import book, edition, line, schedule
from budget.model import digest
from clauses.fixtures import sample
from inspection.fixtures import archive, panel, pdf
from ingestion import replay as route
from ingestion.fixtures import example, joint
from ocr.fixtures import scan
from pdftext.fixtures import pdf as pdf_bytes
from workbook.fixtures import _legacy, num, package, reviewed, row, sheet
from .evidence import reopen
from .grading import extract
from .report import review_key

CLOSE = "30/11/2026 15:00 IST"
LATE = "30/11/2026 15:30 IST"
HINDI = "३०/११/२०२६ १५:०० IST"


def label(key, field, locator, value):
    return dict(key=key, field=field, locator=locator, version="v2",
                readings=dict(Anu=value, Bala=value))


def _item(name, kind, route, request, labels, *, language="en", quality="native", packet=None):
    if route == "archive":
        transfer = request["transfer"]
        sha = transfer["steps"][-1]["response"]["expected_sha256"]
    else:
        if route == "boq":
            source = request["editions"][0]["files"][0]["workbook"]
        elif route == "workbook":
            source = request
        else:
            source = request.get("page_image", request)["source"]
        sha = source["manifest"]["grants"][0]["sha256"]
        transfer = source["file"]["transfer"]
    invitation = transfer["locator"]["manifest"]["invitation"]
    scope = invitation["events"][0]["scope"]
    doc = dict(id=name, packet=packet or name, kind=kind, tender_id=scope["tender_id"],
               sha256=sha, route=route, quality=quality, language=language, request=request,
               labels=labels)
    return doc, dict(source_key=scope["source_key"], tenant=invitation["delivery"]["profile"]["tenant"],
                     family="harbour-board")


def _capture(pages, name, kind="nit", language=None):
    if language:
        pages, layouts = zip(*pages)
    body = pdf_bytes(pages)
    entry, = joint([(kind.upper(), kind, body, name+".pdf", None)])
    source = example(entry, readers=["pdf", "review", "ocr"])
    source["manifest"]["terminal"] = [
        dict(job_id=job["job_id"], outcome="done", at="2026-04-07T12:30:00Z",
             citation="Manual page review, sample "+name)
        for job in route(source)["jobs"] if job["reader"] == "review"]
    saved = dict(source=source, hash=sha256(body).hexdigest())
    if language:
        saved["pages"] = [dict(layout, page=i) for i, layout in enumerate(layouts, 1)]
        return dict(page_image=saved, locale=language+"-IN")
    return saved


def notice(name, *, value=CLOSE, count=1, field="deadline", key="closing", pages=1,
           packet=None, kind="nit", closing=False):
    prefix = {"deadline": "Closing: ", "emd": "EMD: ", "fee": "Fee: ", "text": ""}[field]
    specs, labels = [], []
    for p in range(max(pages, (count+24)//25)):
        runs = []
        for j in range(min(count-25*p, 25)):
            runs.append((40, 700-22*j, prefix+value))
            key_id = key if count == 1 else key+str(25*p+j+1)
            labels.append(label(key_id, field, f"p{p+1}.s{j+1}", value))
        if closing and p == 0:
            runs.append((40, 120, "Closing: "+CLOSE))
            labels.append(label("closing", "deadline", f"p1.s{len(runs)}", CLOSE))
        runs.append((40, 80, f"File {name} part {p+1}"))
        specs.append(dict(runs=runs))
    return _item(name, kind, "pdftext", _capture(specs, name, kind), labels, packet=packet)


def hindi_notice(name="H"):
    page = scan(["अंतिम दिनांक "+HINDI, name], kinds=["deadline", "paragraph"], width=440)
    return _item(name, "nit", "scan", _capture([page], name, language="hi"), [label("closing", "deadline", "p1.r1", HINDI)],
                 language="hi", quality="clean")


def _scan(name, poor):
    request = _capture([scan([name], width=90, ink=205 if poor else 0)], name, language="en")
    return _item(name, "nit", "scan", request, [label("name", "text", "p1.r1", name)],
                 quality="poor" if poor else "clean")


def _series(language):
    labels, pages = [], []
    for p in range(2):
        lines = []
        for i in range(1, 26):
            raw = str(100+25*p+i)
            if language == "hi":
                raw = raw.translate(str.maketrans("0123456789", "०१२३४५६७८९"))
            lines.append(raw)
            labels.append(label("line"+str(25*p+i), "text", f"p{p+1}.r{i}", raw))
        pages.append(scan(lines, width=90))
    request = _capture(pages, language, "annexure", language)
    return _item(language, "annexure", "scan", request, labels, language=language, quality="clean")


def _book(name, *, packet=None, value=25):
    body = package([("Work", "visible", sheet(row(2, num("A2", value))))])
    return _item(name, "boq", "workbook", reviewed(body),
                 [label("rate", "text", "Work!A2", str(value))], packet=packet)


def _clause(name, packet=None):
    wording = "9 Average turnover INR 500000."
    return _item(name, "sbd", "clause", sample(["Terms", wording]),
                 [label("turnover", "clause", "section2", wording)], packet=packet)


def _archive(name):
    saved = panel(archive([("north/layout.pdf", pdf())]), "sheets.zip", verify="all")
    return _item(name, "drawing", "archive", saved,
                 [label("drawing", "member", "member1", "north/layout.pdf")])


def _candidate(specimen, source, targets):
    """Simulate a reader given only field tasks and evidence, without the answer sheet."""
    scan = reopen(specimen, source)
    return {key: dict(value=extract(scan.anchors[address], field), locator=address, confidence="normal")
            for key, field, address in targets}


def _make(items):
    docs = [d for d, _ in items]
    source = items[0][1]
    assert all(s == source for _, s in items)
    ids = sorted({d["tender_id"] for d in docs})
    register = dict(start="2026-04-01", end="2026-04-07", reference=dict(
        origin="manual", citation="Sample ledger 17", invitations=[dict(id=x) for x in ids],
        files=[dict(invitation=d["tender_id"], id=d["sha256"], kind=d["kind"], status="public")
               for d in docs]))
    frozen = dict(source=source, guidelines=dict(version="v2", locked_at="2026-04-08T10:00:00Z",
                  instructions="Transcribe full terms and exact locations independently. Preserve units and times."),
                  blind=True, frozen_at="2026-04-10T11:00:00Z", train_sha256=[sha256(b"training").hexdigest()],
                  register=register, documents=docs,
                  gate=dict(min_documents=1, accuracy_bp=9900, deadline_bp=9900))
    guesses = {}
    for doc in docs:
        specimen = {k: v for k, v in doc.items() if k != "labels"}
        tasks = [(r["key"], r["field"], r["locator"]) for r in doc["labels"]]
        guesses[doc["id"]] = _candidate(specimen, source, tasks)
    run = dict(mode="candidate", parser="v2", operator="Omar", at="2026-04-11T14:00:00Z",
               citation="Candidate-batch-28", predictions=guesses)
    return dict(frozen=frozen, run=run)


def seal(batch, approved=True):
    batch["freeze_sha256"] = digest(batch["frozen"])
    if approved:
        batch["approval"] = dict(reviewer="Ravi", at="2026-04-12T15:00:00Z", citation="Review-87",
                                 approved=True, batch_sha256=review_key(batch))
    return batch


def blind_example():
    """A correct English notice and a correct Hindi scan, for caller-side perturbations."""
    return seal(_make([notice("E"), hindi_notice()]))


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown case")
    if n == 1:
        xls = reviewed(_legacy(), "Rates.xls", "legacy_workbook")
        items = [hindi_notice(), _item("X", "boq", "workbook", xls,
                                       [label("type", "format", "format", "xls")])]
    elif n == 2:
        items = [notice("A", count=3)]
    elif n == 4:
        items = [_scan(f"E{i:02}", i > 80) for i in range(1, 83)]
    elif n == 5:
        items = [notice("A", packet="Pack"), _clause("B", "Pack"), _book("C", packet="Pack")]
    elif n in (8, 13):
        items = [notice("A", field="emd", value="INR 100000", key="emd", packet="Pack", closing=n == 13)]
        if n == 13:
            items.append(notice("B", field="emd", value="INR 10000", key="emd", packet="Pack", kind="sbd", closing=True))
    elif n == 9:
        bill = book([line("1", "H/8", "Stone finish", "m²", 20, "2.50", 50)])
        items = [_item("A", "boq", "boq", schedule(edition(bill)),
                       [label("finish", "unit", "BOQ!D2", "m²")])]
    elif n == 10:
        items = [_clause("A")]
    elif n == 11:
        # Identical words recur on a later page in a non-authoritative example.
        pages = [dict(runs=[(40, 610, "Closing: "+CLOSE), (40, 540, caption)])
                 for caption in ("Official submission terms", "Illustrative receipt")]
        items = [_item("A", "nit", "pdftext", _capture(pages, "A"),
                       [label("closing", "deadline", "p1.s1", CLOSE)])]
    elif n == 12:
        items = [notice("A", field="text", key="term", value="Price schedule", count=20)]
    elif n == 15:
        items = [_series("en"), _series("hi")]
    elif n in (16, 17):
        items = [notice("A", pages=20 if n == 16 else 30)]
    elif n == 18:
        items = [notice("B"), notice("A", value=LATE)]
    elif n == 19:
        items = [notice("A", field="fee", value="INR 650", key="fee")]
    elif n == 20:
        items = [notice("A", count=50)]
    elif n == 23:
        items = [notice(f"N{i:02}") for i in range(1, 51)]
    elif n in (24, 25):
        items = [notice(name) for name in "ABC"]
    elif n == 26:
        items = [notice("N"+str(i)) for i in range(12)]
        items.extend(_book("S"+str(i), value=i+10) for i in range(11))
        items.append(_archive("D"))
    else:
        items = [notice("A")]
    batch = _make(items)
    frozen, run = batch["frozen"], batch["run"]
    docs, pred = frozen["documents"], run["predictions"]
    first = docs[0]
    if n == 3:
        frozen["train_sha256"].append(first["sha256"])
    if n == 4:
        for name in ("E81", "E82"):
            pred[name]["name"] = None
    if n == 6:
        first["labels"][0]["readings"]["Bala"] = LATE
    if n in (7, 21):
        pred["A"]["closing"]["value"] = LATE
    if n == 8:
        pred["A"]["emd"]["value"] = "INR 10000"
    if n == 9:
        pred["A"]["finish"]["value"] = "m"
    if n == 10:
        pred["A"]["turnover"]["value"] = "9 Turnover INR 500000."
    if n == 11:
        pred["A"]["closing"]["locator"] = "p2.s1"
    if n == 12:
        for key in ("term3", "term10", "term19"):
            pred["A"][key] = None
    if n == 14:
        pred["A"]["closing"].update(confidence="high", value="29/11/2026 08:00 IST")
    if n == 15:
        for lang, misses in (("en", 1), ("hi", 8)):
            for i in range(misses):
                pred[lang]["line"+str(i+1)]["value"] = "999"
    if n == 16:
        run["elapsed_ms"] = 40000
    if n == 17:
        run["cost_paise"] = 600
    if n == 18:
        run["old_index"] = [d["sha256"] for d in reversed(docs)]
        run["links"] = [dict(sha256=docs[1]["sha256"], locator="p1.s1", text="Closing: "+LATE)]
    if n == 19:
        run["history"] = dict(files=dict(A=dict(parser="v1", sha256=first["sha256"],
                                                predictions=deepcopy(pred["A"]))))
        pred["A"]["fee"]["value"] = "INR 6500"
    if n == 20:
        pred["A"]["closing17"]["value"] = LATE
        frozen["gate"]["accuracy_bp"] = 9500
    if n == 21:
        run.update(mode="shadow", public=dict(A=dict(closing=CLOSE)))
    if n == 23:
        run["mode"] = "monitor"
        for name in ("N01", "N47"):
            pred[name]["closing"]["value"] = LATE
    if n in (24, 25):
        files = {}
        for d in docs:
            name = d["id"]
            old = deepcopy(pred[name])
            if name != "B":
                old["closing"]["value"] = LATE
            files[name] = dict(parser="V6" if name == "B" else "V7", sha256=d["sha256"], predictions=old)
        run.update(parser="V8", history=dict(files=files, faulty_parser="V7", repair=n == 25))
    return seal(batch, approved=n != 22)
