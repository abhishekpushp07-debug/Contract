"""Fixed facts and case-specific controls independent of the fixture writer."""
from copy import deepcopy

from .inspection import inspect
from .notices import canonicalize, confidence, invitation_results


BOARD = "boards.0."
NOTICE = BOARD + "notices.0."
ITEM = NOTICE + "appearances.0."
OTHER = NOTICE + "appearances.1."
SECOND = BOARD + "notices.1.appearances.0."
FILE = ITEM + "files.0."
CLASS = ITEM + "classification."
PDF = "b5c747d7dca94fbdbc6b3eaa2e5df03b34ba846b6904dfd7505eac0496f34a81"
DISTRICT = "src-5a4b121dbda85ad0eacf320c0a9d49d381a840915adf95fd8bc5e6456d30f8e6"
CITATION = dict(kind="official", source="Sample district directory", page=2, observed_at="2026-05-01T09:00:00Z")


FACTS = {
    4: {"boards.length": 2, "boards.1.channel": "municipal",
        "boards.1.source_key": "src-26bd1d9701975e1bb0d1e581a0d8a6439c0f38a70f3f1c23a1621076bd380750",
        "boards.1.pages.0.url": "https://city.example/procurement/",
        "boards.1.notices.0.appearances.0.titles.0.raw": "NIT 13/26 - drainage",
        ITEM + "titles.0.raw": "NIT 13/26 - footpaths", "boards.1.invitations.length": 1},
    5: {FILE + "citation": CITATION, FILE + "host": "cdn.s3waas.gov.in",
        FILE + "url": "https://cdn.s3waas.gov.in/s30123456789abcdef0123456789abcdef/uploads/2026/04/notice.pdf",
        FILE + "ordinal": 1, FILE + "page": 1, FILE + "column": 2, FILE + "basis": "directory"},
    6: {ITEM + "titles.0.raw": "दरभंगा अल्पकालीन निविदा.", ITEM + "titles.0.language": "hi",
        ITEM + "fields.0.raw": "दरभंगा अल्पकालीन निविदा."},
    7: {ITEM + "titles.1.raw": "Darbhanga short-term tender", ITEM + "titles.1.language": "en",
        ITEM + "titles.0.raw": "दरभंगा अल्पकालीन निविदा.", ITEM + "titles.0.language": "hi",
        ITEM + "titles.length": 2, BOARD + "notices.length": 1},
    8: {CLASS + "kind": "quotation", CLASS + "invitation": True, BOARD + "invitations.length": 1},
    9: {CLASS + "kind": "disposal", CLASS + "invitation": False, BOARD + "invitations": []},
    10: {BOARD + "invitations": [], CLASS + "kind": "recruitment", CLASS + "invitation": False,
         ITEM + "titles.0.raw": "Interview shortlist recruitment notice."},
    11: {SECOND + "classification.kind": "result", CLASS + "kind": "quotation",
         SECOND + "classification.invitation": False, CLASS + "invitation": True,
         BOARD + "invitations": ["54043c0a90dae7bd4d363ad5dda192c894387477a8edeefc28d3351280b24752"]},
    12: {CLASS + "kind": "short_term_tender", CLASS + "invitation": True,
         ITEM + "titles.0.raw": "अल्पकालीन निविदा आमंत्रण.", BOARD + "invitations.length": 1},
    13: {FILE + "ordinal": 1, FILE + "url": "https://valley.example/north/notice.pdf", FILE + "page": 1,
         FILE + "table": 1, FILE + "column": 2, FILE + "row": 2, FILE + "label": "View",
         ITEM + "file_state": "references_only", ITEM + "files_complete": False},
    14: {ITEM + "details.0.citation": CITATION, ITEM + "details.0.url": "https://valley.example/north/notice/46/",
         ITEM + "details.0.page": 1, ITEM + "details.0.ordinal": 1, ITEM + "details.0.target_page": None,
         BOARD + "warnings.0.code": "detail_not_supplied", ITEM + "files": []},
    15: {ITEM + "files.length": 3, FILE + "url": "https://valley.example/north/notice.pdf",
         ITEM + "files.1.url": "https://valley.example/north/tenders/cost.pdf",
         ITEM + "files.2.url": "https://valley.example/north/tenders/plan.pdf",
         FILE + "ordinal": 1, ITEM + "files.1.ordinal": 2, ITEM + "files.2.ordinal": 3},
    16: {ITEM + "start": "03 November", ITEM + "fields.1.label": "Start Date", ITEM + "fields.1.raw": "03 November"},
    17: {ITEM + "end": "30 November", ITEM + "fields.2.label": "End Date", ITEM + "fields.2.raw": "30 November"},
    18: {ITEM + "deadline": None, ITEM + "start": "03 November", ITEM + "end": "30 November",
         ITEM + "fields.1.label": "From", ITEM + "fields.2.label": "To"},
    19: {ITEM + "issuer.value": "District Social Security Cell", ITEM + "issuer.page": 1,
         ITEM + "issuer.kind": "cover", ITEM + "issuer.sha256": PDF, FILE + "sha256": PDF},
    20: {ITEM + "nit.page": 2, ITEM + "nit.value": "04/26", ITEM + "nit.kind": "scan",
         ITEM + "nit.raw": "NIT 04/26", ITEM + "nit.sha256": PDF, FILE + "sha256": PDF,
         ITEM + "nit.transcript_sha256": "8796c3efb342db4de3d4bb2aff4ff243f51100249e6d20fdd10a6aab778c37a7"},
    21: {NOTICE + "appearances.length": 2, BOARD + "notices.length": 1,
         NOTICE + "confirmation": dict(kind="identical_notice_bytes", sha256=PDF),
         ITEM + "titles.0.language": "hi", OTHER + "titles.0.language": "en",
         ITEM + "titles.0.raw": "दरभंगा अल्पकालीन निविदा.", OTHER + "titles.0.raw": "Darbhanga short-term tender",
         ITEM + "page": 1, OTHER + "page": 2, FILE + "sha256": PDF, OTHER + "files.0.sha256": PDF},
    22: {BOARD + "notices.length": 1, NOTICE + "appearances.length": 2,
         NOTICE + "movement.at": "2026-05-07T08:00:00Z", NOTICE + "confirmation.sha256": PDF,
         NOTICE + "movement.previous": "265911dac70f8e1ef33d7888026dc372e9d965fda3c452ea2ac89ce54f63f831",
         NOTICE + "movement.archived": "8f9485c38890d4b138caa18e12dfb96156aa334690de0ca3e7a3fc7a072096fe",
         ITEM + "route": "current", OTHER + "route": "archive",
         FILE + "sha256": PDF, OTHER + "files.0.sha256": PDF, BOARD + "invitations.length": 1},
    23: {ITEM + "files.1.role": "annexure", ITEM + "files.1.url": "https://valley.example/north/notice/46/annex.pdf",
         ITEM + "files.1.page": 2, ITEM + "files.1.table": 1, ITEM + "files.1.row": 2,
         ITEM + "files.1.column": 2, ITEM + "details.0.target_page": 2, ITEM + "files.length": 2},
    24: {ITEM + "files_complete": False, ITEM + "file_state": "pending",
         ITEM + "files": [], ITEM + "details": [], ITEM + "titles.0.raw": "Tender notice for road repair"},
    25: {BOARD + "audit.1.reference": None, BOARD + "audit.1.state": "missing", BOARD + "audit.1.id": "audit-18",
         BOARD + "audit.0.state": "matched", BOARD + "audit.0.id": "audit-17"},
    26: {BOARD + "confidence.pending": 2, BOARD + "confidence.total": 10, BOARD + "confidence.classified": 8,
         BOARD + "confidence.counts": {"pending": 2, "tender": 8}, BOARD + "invitations.length": 8,
         BOARD + "notices.8.appearances.0.classification.kind": None,
         BOARD + "notices.9.appearances.0.classification.kind": None},
}


def mutate(n, panel, decision):
    """Re-exercise the input path or alter one publication decision on a private copy."""
    report = deepcopy(decision)
    board = report["boards"][0]
    notices = board["notices"]
    appearances = notices[0]["appearances"]
    item = appearances[0]
    if n == 4:
        notices.extend(report["boards"].pop()["notices"])
        action = "Folded municipal records into the district board"
    elif n in (5, 14):
        altered = deepcopy(panel)
        altered["boards"][0]["pages"][0]["identity"]["links"].pop()
        target = "files" if n == 5 else "details"
        uncited = inspect(altered)["boards"][0]["notices"][0]["appearances"][0]
        if uncited[target]:
            raise AssertionError("Uncited target survived replay")
        # Now try to retain the original URL in the report without its evidence.
        del item[target][0]["citation"]
        action = "Detached the official CDN citation" if n == 5 else "Detached the official detail citation"
    elif n == 6:
        item["titles"][0]["raw"] = ""
        action = "Cleared the printed Hindi title"
    elif n == 7:
        item["titles"].pop()
        action = "Removed the English alternate"
    elif n in (8, 9, 12):
        action = "Removed classification " + item["classification"].pop("kind")
    elif n == 10:
        item["classification"]["invitation"] = True
        board["invitations"] = invitation_results(notices)
        action = "Admitted recruitment in the invitation results"
    elif n == 11:
        notices[1]["appearances"][0]["classification"] = item["classification"]
        board["invitations"] = invitation_results(notices)
        action = "Gave the award result the quotation invitation role"
    elif n == 13:
        del item["files"][0]["ordinal"]
        action = "Detached the View anchor from the PDF reference"
    elif n == 15:
        item["files"][1]["label"] += " / " + item["files"].pop()["label"]
        action = "Collapsed the estimate and drawing into one reference"
    elif n in (16, 17):
        field = "start" if n == 16 else "end"
        item[field] = ""
        action = "Cleared printed " + field
    elif n == 18:
        item["fields"].pop()
        item["deadline"] = item["end"]
        action = "Detached the To column and asserted a deadline"
    elif n == 19:
        del item["issuer"]
        action = "Dropped the office named on the cover"
    elif n == 20:
        del item["nit"]["page"]
        action = "Detached the scan page from the NIT number"
    elif n == 21:
        item["titles"].extend(appearances.pop()["titles"])
        action = "Combined both language editions into a single observation"
    elif n == 22:
        # Incorrectly index each appearance in isolation. Keep both cited
        # PDFs and original observations, so only the joint identity is lost.
        notices[:] = [canonicalize([entry], board["source_key"], [])[0] for entry in appearances]
        board["invitations"] = invitation_results(notices)
        board["confidence"] = confidence(notices)
        action = "Split current and archived appearances into duplicate canonical notices"
    elif n == 23:
        item["files"].pop()
        action = "Dropped the annexure from the detail table"
    elif n == 24:
        del item["fields"]
        item.update(files_complete=True, file_state="complete")
        action = "Detached title-only row evidence and asserted complete files"
    elif n == 25:
        board["audit"][1].update(state="matched", reference=board["audit"][0]["reference"])
        action = "Reused the first observation for the missing sample"
    elif n == 26:
        notices[-2]["appearances"].extend(notices.pop()["appearances"])
        board["confidence"] = confidence(notices)
        action = "Counted both pending classifications as one"
    else:
        raise ValueError("Unknown table example")
    return report, action
