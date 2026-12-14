"""Shared offline fixtures for the L02 GePNIC tests. All titles, ids and organisations are
invented; only the field names and value formats follow the public portal."""
from contextlib import ExitStack
import json
from unittest import TestCase
from unittest.mock import patch

ORIGIN = "https://etenders.demo.example"
SOURCE_KEY = "gepnic:demo"
TENANT = "demo"
SERVICE = "nggepnic_home_service"

_TRIPWIRE = ("socket.socket.connect", "socket.socket.connect_ex", "socket.socket.sendto",
             "socket.create_connection", "socket.getaddrinfo")


def tripwire():
    """Make every outbound network step raise. The socket constructor is left alone."""
    stack = ExitStack()
    for target in _TRIPWIRE:
        stack.enter_context(patch(target, side_effect=AssertionError(f"network used: {target}")))
    return stack


class Offline(TestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(tripwire())


def home_page(*names, extra=""):
    """A synthetic Vue-era home page that declares warName in each of its script blocks."""
    blocks = "".join(f'<script>\nvar ipAddress = window.location.host;\nvar uiWarName = "";\n'
                     f'var warName = "{name}";\nvar domainName = protocol +ipAddress + \'/\'+warName;\n'
                     f'</script>\n' for name in names)
    return (f"<!DOCTYPE html><html><head><title>eProcurement System Demo State</title></head>"
            f"<body>\n{blocks}{extra}</body></html>").encode()


HOME = home_page(SERVICE + "/", SERVICE + "/", SERVICE + "/")
EXPIRED = (b"<html><body><p>Your session in the client area has expired.</p>"
           b"<a href=\"/nicgep/app\">Home</a></body></html>")


def encode(doc):
    return json.dumps(doc, ensure_ascii=False).encode()


def portal_content(portal_url=ORIGIN + "/", code="demo"):
    return encode({"multistatePortal": False, "multistateDelimit": "", "defaultLanguage": "en",
                   "defaultColour": "saffron", "portalUrl": portal_url, "code": code,
                   "subDomainName": None, "enableGuidedTour": True,
                   "addressbar": "eProcurement System Demo State"})


def work_id(n):
    return f"DemoWorkItem{n:010d}"


def feed_row(n, **changes):
    row = {"tenderTitle": f"Resurfacing of Lakeview Link Road Section {n}",
           "referenceNo": f"DEMO/RD/{n:03d}/2026-27", "id": work_id(n),
           "closingDate": "22-Dec-2026 09:00 AM", "BidOpeningDate": "23-Dec-2026 09:00 AM"}
    row.update(changes)
    return {k: v for k, v in row.items() if v is not DROP}


DROP = object()


def feed(rows):
    corrigenda = [{"corrigendumType": "Date", "referenceNo": "DEMO/CR/001", "corrigendumTitle": "Date1",
                   "id": "DemoCorrigendum0000001", "closingDate": "15-Dec-2026 06:55 PM",
                   "BidOpeningDate": "16-Dec-2026 11:00 AM"}]
    return encode({"latestTenders": {"latestTendersList": rows, "isEnable": True, "isViewMore": True},
                   "latestCorregendum": {"latestCorregendumList": corrigenda, "isEnable": True,
                                         "isViewMore": True}})


def tender_id(n):
    return f"2026_DEMO_{100000 + n}_1"


def detail(n, details=None, dates=None):
    """A synthetic home/tender-details answer for work item n."""
    info = {"id": work_id(n), "tenderId": tender_id(n), "tenderRefNo": f"DEMO/RD/{n:03d}/2026-27",
            "tenderTitle": f"Resurfacing of Lakeview Link Road Section {n}",
            "orgChain": "Demo Water Board||North Circle||Works Division",
            "tenderBasicId": f"DemoBasic{n:013d}", "tenderStage": "To_be_Opened",
            "formOfContract": "Percentage", "packetNumber": 2, "boTypeId": 3,
            "tenderStatus": "Published", "enableTemplateDetail": "Yes", "twoStageTender": False}
    critical = {"mediaPublishDate": None, "tenderBulletinDate": None,
                "publishDate": "14-Dec-2026 06:55 PM", "docSaleStartDate": "14-Dec-2026 06:55 PM",
                "docSaleEndDate": "22-Dec-2026 09:00 AM", "clarificationStartDate": "NA",
                "clarificationEndDate": "NA", "bidSubStartDate": "14-Dec-2026 06:55 PM",
                "bidSubEndDate": "22-Dec-2026 09:00 AM", "bidOpeningDate": "23-Dec-2026 09:00 AM",
                "finBidOpeningDate": None, "ndaBidSubClosingDate": "NA", "isNdaTender": False,
                "tenderStatus": None, "preBidMeetingDate": None, "publishedDate": None}
    info.update(details or {})
    critical.update(dates or {})
    other = {"tenderBasicDetails": {"tenderType": "Open Tender", "tenderCategory": "Works",
                                    "noOfCovers": 2, "publishDate": "01-Jan-2026 01:00 AM"},
             "tenderWorkItemDetails": {"workDescription": "Lakeview link road resurfacing. " * 120,
                                       "tenderValue": "12,34,567", "pincode": 400001},
             "tenderCriticalDates": {k: v for k, v in critical.items() if v is not DROP},
             "nitDocuments": [], "tenderCorrigendums": []}
    return encode({"tenderDetails": {k: v for k, v in info.items() if v is not DROP},
                   "tenderOtherInfo": other})


ORG = "Demo Water Board"


def org_row(n, org=ORG, **changes):
    row = {"serialNumber": 0, "publishDate": "14-Dec-2026 06:55 PM", "closingDate": "22-Dec-2026 09:00 AM",
           "openingDate": "23-Dec-2026 09:00 AM", "tenderTitle": f"Desilting of Storm Water Drain Reach {n}",
           "tenderRefNo": f"DWB/SWD/{n:03d}/2026-27", "tenderId": tender_id(n), "tenderDetails": None,
           "orgDept": f"{org}||North Circle||Works Division", "view": None,
           "tenderBasicId": f"DemoBasic{n:013d}", "workItemId": work_id(n), "path": None,
           "corrigendums": None, "id": None, "tenderValue": None, "tenderStatus": None,
           "tenderCount": None, "sno": n}
    row.update(changes)
    return {k: v for k, v in row.items() if v is not DROP}


def org_page(rows, count):
    return encode({"frontEndLatestActiveTendersList": rows, "tendersCount": count})


def answer(request, tenders, count=None):
    """What a consistent portal returns for an orgwise request over `tenders` (row dicts)."""
    params = dict(request.params)
    chunk = tenders[params["offset"]:params["offset"] + params["limit"]]
    return 200, org_page(chunk, len(tenders) if count is None else count)


def drive(listing, respond, *, budget=20, now=1000.0, pace=None):
    """A test job runner: send each planned page at its planned time and fold the answer in."""
    from live import gepnic as g
    pace = pace or g.Pace()
    for _ in range(1000):
        request = g.next_page(pace, listing, now=now, budget=budget)
        if request is None:
            return listing, pace
        pace, now = pace.record(request, request.not_before), request.not_before
        status, body = respond(request)
        listing = listing.add(g.read_page(request, status, body, source_key=SOURCE_KEY, tenant=TENANT))
    raise AssertionError("planner did not stop")
