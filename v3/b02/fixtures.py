"""B02 synthetic fixtures modelled on the phase examples; every host is a reserved .invalid name."""
from copy import deepcopy

SYNTHETIC = True

CENTRAL = "https://etenders.central.invalid"
STATE = "https://eproc.state.invalid"
MIRROR = "https://cppp.mirror.invalid"
THIRD = "https://files.thirdparty.invalid"
T0 = "2026-01-01T00:00:00Z"
T1 = "2027-04-01T00:00:00Z"
AT = "2026-12-10T10:00:00Z"
# Public reference formats quoted in the spec, used here as labelled synthetic replicas only.
CENTRAL_REF = "2026_NHAI_295749_1"
GEM_REF = "GEM/2026/B/7987573"
STATE_REF = "RCD/PTN/2026-27/045"


# ---------------------------------------------------------------- group 1: fetch safeguards
def rule(rid, action, path="/tenders/", owner="Road Board", cls="notice", start=T0, end=T1, **extra):
    row = {"id": rid, "action": action, "path": path, "owner": owner, "class": cls, "effect": "allow",
           "start": start, "end": end}
    row.update(extra)
    return row


def snapshot(sid, origin, rules):
    return {"id": sid, "origin": origin, "url": origin + "/terms", "observed_at": T0,
            "evidence": "synthetic terms page", "robots": {"url": origin + "/robots.txt", "disallow": []},
            "rules": rules}


def gate_terms():
    """B02.01 Dated terms for one state host: notices fully covered, the register export has no processing grant."""
    rules = [rule("r-list", "listing", min_minutes=60), rule("r-get", "retrieve"), rule("r-ext", "extract"),
             rule("r-keep", "retain", days=30), rule("r-title", "display_title"),
             rule("r-att", "retrieve", path="/files/", cls="attachment"),
             rule("r-list-reg", "listing", cls="register", min_minutes=60),
             rule("r-get-reg", "retrieve", cls="register")]
    resources = [
        {"id": "n1", "url": STATE + "/tenders/RCD-045", "owner": "Road Board", "class": "notice",
         "captured_at": AT, "title": "Strengthening of district road, package 07A"},
        {"id": "a1", "url": STATE + "/files/RCD-045-boq.pdf", "owner": "Road Board", "class": "attachment",
         "captured_at": AT},
        {"id": "n2", "url": STATE + "/tenders/register-2026-12", "owner": "Road Board", "class": "register",
         "captured_at": AT, "title": "Tender register December"}]
    return {"snapshots": [snapshot("v1", STATE, rules)], "resources": resources}


FIELD_SCOPES = {"r-ext": ["reference", "title", "closing", "price"]}
TITLE_ONLY_SCOPES = {"r-ext": ["title"]}


def gate_request(resource="n1", fields=("reference", "title", "closing"), attachments=("a1",)):
    return {"resource": resource, "at": AT, "interval_minutes": 60, "fields": list(fields),
            "attachments": list(attachments)}


LISTING_HTML = (b"<html><body><h2>Active Tenders</h2><table><tr><th>Tender ID</th><th>Title</th></tr>"
                b"<tr><td>2026_NHAI_295749_1</td><td>Four-laning package 3 <a href=\"/docs/2026_NHAI_295749_1/nit.pdf\">"
                b"NIT</a> <a href=\"https://files.thirdparty.invalid/nit/2026_NHAI_295749_1.pdf\">copy</a></td></tr>"
                b"</table></body></html>")
STATE_HTML = b"<html><body><h2>Tenders by Organisation</h2><p>synthetic state listing page 1</p></body></html>"


def worker_routes():
    return {"central-listing": CENTRAL + "/tenders/active", "state-listing": STATE + "/tenders/active"}


def worker_grants():
    return [{"id": "central", "origin": CENTRAL, "path": "/tenders/"},
            {"id": "central-docs", "origin": CENTRAL, "path": "/docs/"},
            {"id": "state", "origin": STATE, "path": "/tenders/"}]


def responses(state_second=None, overrides=None):
    """B02.02 Synthetic wire: the state listing redirects once inside /tenders/ before answering 200."""
    table = {
        CENTRAL + "/tenders/active": {"status": 200, "body": LISTING_HTML},
        CENTRAL + "/docs/2026_NHAI_295749_1/nit.pdf": {"status": 200, "body": b"%PDF-1.7 synthetic NIT"},
        THIRD + "/nit/2026_NHAI_295749_1.pdf": {"status": 200, "body": b"%PDF-1.7 third-party copy"},
        STATE + "/tenders/active": {"status": 302, "location": "/tenders/list?page=1"},
        STATE + "/tenders/list?page=1": {"status": 200, "body": STATE_HTML},
        STATE + "/sso/login?next=list": {"status": 200, "body": b"<form id=login></form>"},
    }
    if state_second is not None:
        table[STATE + "/tenders/list?page=1"] = state_second
    table.update(overrides or {})
    return table


class FakeTransport:
    """B02.02 In-memory wire: records every URL it receives and never follows redirects itself."""

    def __init__(self, table):
        self.table = deepcopy(table)
        self.seen = []

    def __call__(self, request):
        self.seen.append(request["url"])
        return deepcopy(self.table.get(request["url"], {"status": 404, "body": b""}))


CAPS = {"max_bytes": 65536, "max_ms": 60000, "stall_ms": 10000}


def listing_stream():
    return [(bytes([65 + i]) * 4096, 100 * (i + 1)) for i in range(3)]


def oversize_stream():
    """B02.04 Six 16 KiB chunks with no length header: 96 KiB against a 64 KiB cap."""
    return [(b"x" * 16384, 100 * (i + 1)) for i in range(6)]


def stalled_stream():
    """B02.04 Two chunks, then a 30 s silence against a 10 s stall cap."""
    return [(b"y" * 2048, 100), (b"y" * 2048, 200), (b"y" * 2048, 30200)]


def route_board():
    return {"routes": {
        "state-direct": {"target": "state-listing", "resource": "r-state", "state": "open",
                         "last_good": "2026-12-10T09:00:00Z", "interval_minutes": 60},
        "cppp-mirror": {"target": "state-listing", "resource": "r-mirror", "state": "open",
                        "last_good": "2026-12-10T09:05:00Z", "interval_minutes": 60},
        "central-direct": {"target": "central-listing", "resource": "r-central", "state": "open",
                           "last_good": "2026-12-10T09:30:00Z", "interval_minutes": 60}},
        "due": {"state-listing": AT, "central-listing": "2026-12-10T10:30:00Z"}, "queue": [], "reviews": []}


def route_terms(shared=False):
    """B02.05 State terms ended on 1 December; the mirror has its own current terms unless `shared` is set."""
    expired = "2026-12-01T00:00:00Z"
    state = snapshot("s1", STATE, [rule("st-list", "listing", path="/", owner="State Board", start=T0, end=expired,
                                        min_minutes=60)])
    mirror = snapshot("m1", MIRROR, [rule("mi-list", "listing", path="/state/", owner="State Board",
                                          min_minutes=30)])
    central = snapshot("c1", CENTRAL, [rule("ce-list", "listing", owner="Highway Authority", min_minutes=60)])
    mirror_url = (STATE + "/mirror/tenders/active") if shared else (MIRROR + "/state/tenders/active")
    resources = [
        {"id": "r-state", "url": STATE + "/tenders/active", "owner": "State Board", "class": "notice"},
        {"id": "r-mirror", "url": mirror_url, "owner": "State Board", "class": "notice"},
        {"id": "r-central", "url": CENTRAL + "/tenders/active", "owner": "Highway Authority", "class": "notice"}]
    return {"snapshots": [state, mirror, central], "resources": resources}


def retrieve_terms(with_access=True):
    rules = [rule("g-list", "listing", min_minutes=60)]
    if with_access:
        rules.append(rule("g-get", "retrieve"))
    resources = [{"id": "s1", "url": STATE + "/tenders/active", "owner": "Road Board", "class": "notice"}]
    return {"snapshots": [snapshot("g1", STATE, rules)], "resources": resources}


def retrieve_plan(interval=60):
    return {"route": "state-listing", "resource": "s1", "at": AT, "interval_minutes": interval}


# ---------------------------------------------------------------- group 2: observation record
NOTICE_STATE = {"upstream_id": "pub-state-045", "published_raw": "04-12-2026 10:30 AM", "zone": "IST"}
NOTICE_CENTRAL = {"upstream_id": "pub-central-295749", "published_raw": "01-12-2026 06:00 PM", "zone": "IST"}
SEEN_STATE = "2026-12-04T06:15:00Z"
SEEN_CENTRAL = "2026-12-04T06:20:00Z"
REPLAY_NEXT_DAY = "2026-12-05T06:15:00Z"


def _sized(stem, size):
    body = stem * (size // len(stem) + 1)
    return body[:size]


REGISTER_V1 = _sized(b"<tr><td>RCD/PTN/2026-27/045</td><td>Road package 07A</td></tr>\n", 2048)
REGISTER_V2 = _sized(b"<tr><td>RCD/PTN/2026-27/045</td><td>Road package 07A (revised)</td></tr>\n", 2048)


def complete_attempt():
    return {"status": 200, "body": REGISTER_V1,
            "headers": {"content_length": 2048, "etag": '"v1-045"', "last_modified": "Thu, 04 Dec 2026 05:00:00 GMT",
                        "set_cookie": "sid=synthetic"}}


def not_modified_attempt():
    return {"status": 304, "body": b"", "headers": {"etag": '"v1-045"'}}


def truncated_attempt():
    """B02.07 New ETag and Last-Modified, but only half of the declared 2048 bytes arrived."""
    return {"status": 200, "body": REGISTER_V2[:1024],
            "headers": {"content_length": 2048, "etag": '"v2-045"', "last_modified": "Fri, 05 Dec 2026 05:00:00 GMT"}}


DETAIL_BYTES = ("<table><tr><td>RCD/PTN/2026-27/045</td><td>सड़क  निर्माण Road package 07A</td>"
                "<td>18-12-2026 03:00 PM</td></tr></table>\n").encode("utf-8")
# One whitespace byte changed: the double space inside the title cell becomes a tab.
DETAIL_BYTES_WS = DETAIL_BYTES.replace("सड़क  ".encode("utf-8"), "सड़क \t".encode("utf-8"), 1)


def _cells(body):
    import re
    return re.findall(r"<td>(.*?)</td>", body.decode("utf-8"), re.S)


def parse_table_v1(body):
    ref, title, closing = _cells(body)
    return {"reference": ref, "title": " ".join(title.split()), "closing": closing}


def parse_text_v2(body):
    import re
    text = re.sub(r"<[^>]+>", "|", body.decode("utf-8"))
    parts = [" ".join(p.split()) for p in text.split("|") if p.strip()]
    return {"reference": parts[0], "title": parts[1]}


def parse_ascii_legacy(body):
    return {"text": body.decode("ascii")}


PARSERS = [("table-v1", parse_table_v1), ("text-v2", parse_text_v2), ("ascii-legacy", parse_ascii_legacy)]


def evidence_terms():
    rules = [rule("e-link", "link", path="/links/"),
             rule("f-link", "link", path="/full/"), rule("f-keep", "retain", path="/full/", days=30),
             rule("f-ext", "extract", path="/full/")]
    resources = [{"id": "L1", "url": STATE + "/links/RCD-045", "owner": "Road Board", "class": "notice",
                  "captured_at": AT},
                 {"id": "F1", "url": STATE + "/full/RCD-046", "owner": "Road Board", "class": "notice",
                  "captured_at": AT}]
    return {"snapshots": [snapshot("ev1", STATE, rules)], "resources": resources}


BODY_TEXT = "Construction of culvert at km 12 on the Danapur link road"


def evidence_artifacts(rid, with_error=False):
    items = [{"id": rid + "-cite", "kind": "citation", "data": STATE + "/links/" + rid},
             {"id": rid + "-tmp", "kind": "raw-bytes", "data": "<html><td>" + BODY_TEXT + "</td></html>"},
             {"id": rid + "-text", "kind": "extracted-text", "data": BODY_TEXT}]
    if with_error:
        items.append({"id": rid + "-log", "kind": "log", "code": "parse-error",
                      "message": "unexpected cell near '" + BODY_TEXT + "'"})
    return items


CHAIN_ORIGINAL = [("state-direct", "run-20261204", "2026-12-04T06:15:00Z"),
                  ("state-direct", "run-20261205", "2026-12-05T06:15:00Z")]
CHAIN_SAME_MINUTE = [("cppp-mirror", "run-20261206", "2026-12-06T06:15:00Z"),
                     ("district-mirror", "run-20261206", "2026-12-06T06:15:00Z")]


# ---------------------------------------------------------------- group 3: listing parser
NIC = "https://eproc.nic-state.invalid"
PAGE_URL = NIC + "/rcd/app?page=FrontEndLatestActiveTenders"
LISTING_PROFILE = {"heading": "Latest Active Tenders", "empty_marker": "No Tenders Found", "tenant_path": "/rcd/",
                   "known_id": "2026_RCD_100_1"}
ROWS = [("2026_RCD_101_1", ["Construction of bridge over canal", "at km 4 on the district road"],
         "18-12-2026 03:00 PM", "app?component=view&id=101"),
        ("2026_RCD_102_1", ["Repair of district road"], "20-12-2026 03:00 PM", "/rcd/app?component=view&id=102"),
        ("2026_RCD_100_1", ["Supply of bitumen"], "22-12-2026 03:00 PM", "app?component=view&id=100")]


def listing_page(rows=ROWS, serial=False, wrap=False, banner=None, pager=(1, 1), heading="Latest Active Tenders",
                 hrefs=None):
    head = "<tr>" + ("<th>S.No.</th>" if serial else "") + "<th>Tender Reference No.</th><th>Title</th>" \
           "<th>Closing Date</th></tr>"
    body = []
    for i, (ref, title, closing, href) in enumerate(rows):
        href = (hrefs or {}).get(ref, href)
        joined = "<br>\n   ".join(title) if wrap else " ".join(title)
        body.append("<tr>" + (f"<td>{i + 11}</td>" if serial else "") +
                    f"<td>{ref}</td><td><a href=\"{href}\">{joined}</a></td><td>{closing}</td></tr>")
    top = f"<div class=\"alert\">{banner}</div>" if banner else ""
    return (f"<html><body>{top}<h2>{heading}</h2><table>{head}{''.join(body)}</table>"
            f"<div class=\"pager\">Page {pager[0]} of {pager[1]}</div></body></html>").encode("utf-8")


def empty_page(pager=(1, 1)):
    return ("<html><body><h2>Latest Active Tenders</h2><table><tr><th>Tender Reference No.</th><th>Title</th>"
            "<th>Closing Date</th></tr></table><div id=\"msg\">No Tenders Found</div>"
            f"<div class=\"pager\">Page {pager[0]} of {pager[1]}</div></body></html>").encode("utf-8")


def login_page():
    return (b"<html><body><h2>Bidder Login</h2><form id=\"loginForm\" action=\"/rcd/login\">"
            b"<input name=\"user\"><input type=\"password\" name=\"pass\"></form></body></html>")


def shell_page():
    return b"<html><head><script>var app={};</script></head><body><div id=\"root\"></div></body></html>"


def expired_page():
    """B02.11 A stale results table beneath an expired-session banner, still served with HTTP 200."""
    return listing_page(banner="Your session has expired. Please start again from the home page.")


TITLE_MIXED = "सड़क निर्माण कार्य सूची Road work NIT RCD/PTN/2026-27/045".encode("utf-8")
# Vowel sign E (U+0947) placed directly after the reference's leading-zero serial.
TITLE_MIXED_SIGN = "सड़क निर्माण कार्य सूची Road work NIT RCD/PTN/2026-27/045े".encode("utf-8")
TITLE_BROKEN = b"Road work \xff NIT RCD/PTN/2026-27/046"


def control_found():
    return {"session": "S1", "status": 200, "body": listing_page(rows=ROWS[2:])}


def control_timeout():
    return {"session": "S1", "error": "timeout"}


# ---------------------------------------------------------------- group 4: invitation classification
def invitation_docs():
    return [
        {"id": "W1", "heading": "Notice Inviting Tender No. RCD/PTN/2026-27/045",
         "body": "Construction of bridge over canal at km 4."},
        {"id": "G1", "heading": "e-Tender Notice 2026_HLTH_210_1",
         "body": "Supply of 40 hospital beds and allied equipment."},
        {"id": "S1", "heading": "Tender Notice for hiring of vehicles",
         "body": "Hiring of 6 vehicles on monthly rent for the district office."},
        {"id": "A1", "heading": "Letter of Acceptance for RCD/PTN/2026-27/031",
         "body": "With reference to the Notice Inviting Tender for construction of the link road, the work is "
                 "awarded to the selected bidder.", "attachments": []}]


ORIGINAL_NIT = {"name": "Original NIT RCD/PTN/2026-27/031",
                "text": "Notice Inviting Tender No. RCD/PTN/2026-27/031. Construction of the link road."}


def vehicle_docs(sale=False):
    v1 = {"id": "V1", "office": "District Transport Office", "heading": "Tender Notice: Purchase of 2 utility vehicles",
          "body": "Purchase of two utility vehicles; the lowest bidder will be awarded the supply."}
    if sale:
        v1.update(heading="Auction Notice: Sale of 2 condemned vehicles",
                  body="Two condemned vehicles of this office go by open auction to the highest bidder above the "
                       "reserve price.")
    g2 = {"id": "G2", "office": "District Transport Office", "heading": "Tender Notice: Supply of office stationery",
          "body": "Supply of stationery for the year."}
    return [v1, g2]


AS_OF = "2026-12-10"


def eoi_docs(shortlist=False):
    old = {"id": "EOI-12", "heading": "Expression of Interest for empanelment of design consultants",
           "reference": "EOI/12/2026", "response_window": {"from": "2026-11-01", "to": "2026-11-20"},
           "attachments": []}
    if shortlist:
        old["attachments"] = [{"name": "Shortlist of consultants for EOI/12/2026", "count": 3}]
        old["updated"] = "2026-12-10"
    active = {"id": "EOI-15", "heading": "Expression of Interest for third-party quality audit",
              "reference": "EOI/15/2026", "response_window": {"from": "2026-12-01", "to": "2026-12-20"},
              "attachments": []}
    return [old, active]


def package_notices():
    deadline = "2026-12-18T15:00+05:30"
    return [{"id": "N-L1", "issuer": "RCD", "year": "2026-27", "reference": STATE_REF, "lot": "L1", "deadline": deadline},
            {"id": "N-L2", "issuer": "RCD", "year": "2026-27", "reference": STATE_REF, "lot": "L2", "deadline": deadline},
            {"id": "N-BS", "issuer": "BSB", "year": "2026-27", "reference": STATE_REF, "lot": "L2", "deadline": deadline}]


def corrigendum(with_lot=True):
    return {"id": "C-1", "issuer": "RCD", "year": "2026-27",
            "reference": STATE_REF + ("/L2" if with_lot else ""), "change": {"deadline": "2026-12-24T15:00+05:30"}}


def sealed_notice(fee_link=False):
    fee = "Tender fee of Rs 5,000 by demand draft."
    if fee_link:
        fee += " The fee may also be paid online through the e-procurement portal at https://pay.invalid/rcd/045."
    return {"id": "SB-1", "published_on": "state web portal", "clauses": [
        {"no": "2", "label": "Tender fee", "text": fee},
        {"no": "4", "label": "Submission of bids",
         "text": "Bids shall be submitted in a sealed envelope addressed to the Executive Engineer, Road Division 2."}]}


def conflicting_notice():
    return {"id": "SB-2", "published_on": "state web portal", "clauses": [
        {"no": "3", "label": "Submission", "text": "Bids shall be submitted in sealed cover by hand at the division."},
        {"no": "7", "label": "Bid submission",
         "text": "Bids shall be submitted online through the e-procurement portal only."}]}


def mixed_feed():
    docs = invitation_docs()
    docs[3] = dict(docs[3], attachments=[ORIGINAL_NIT])
    docs += [{"id": "K1", "heading": "Corrigendum 1 to RCD/PTN/2026-27/045", "body": "Closing date extended."},
             {"id": "K2", "heading": "Auction Notice: Sale of scrap", "body": "Sale of scrap to the highest bidder."},
             {"id": "K3", "heading": "Result of tender RCD/PTN/2026-27/029", "body": "Construction work awarded."}]
    return docs


# ---------------------------------------------------------------- group 5: source verification (synthetic only)
def trace_cases(other_office=False):
    central = {"id": "central",
               "issuer": {"cite": "synthetic issuer board copy", "date": "2026-12-02", "reference": CENTRAL_REF,
                          "office": "PIU Synthetic-3", "package": "Package 3", "title": "Four-laning package 3"},
               "bidding": {"cite": "synthetic bidding portal record", "date": "2026-12-02", "reference": CENTRAL_REF,
                           "office": "PIU Synthetic-3", "package": "Package 3", "title": "Four-laning package 3"}}
    state = {"id": "state",
             "issuer": {"cite": "synthetic department notice", "date": "2026-12-04", "reference": STATE_REF,
                        "office": "Road Division 2", "package": "07A", "title": "Strengthening of district road"},
             "bidding": {"cite": "synthetic state portal record", "date": "2026-12-04", "reference": STATE_REF,
                         "office": "Road Division 2", "package": "07A", "title": "Strengthening of district road"}}
    if other_office:
        state["bidding"].update(reference="RCD/BHR/2026-27/045", office="Road Division Bhagalpur",
                                cite="synthetic state portal record, other office")
    return [central, state]


def office_directory():
    return [{"id": "OFF-DHS", "name": "Directorate of Health Services", "department": "Health Department",
             "role": "contracting", "from": "2026-04-01", "to": None},
            {"id": "AGT-SMSC", "name": "State Medical Services Corporation", "department": "Industries Department",
             "role": "purchasing-agent", "from": "2026-04-01", "to": None},
            {"id": "HOST-EPROC", "name": "State eProcurement Portal", "department": None, "role": "host",
             "from": "2026-01-01", "to": None},
            {"id": "OFF-RD2", "name": "Road Division 2", "department": "Road Construction Department",
             "role": "contracting", "from": "2026-04-01", "to": None}]


def department_notices(agent_letterhead=False):
    health = {"id": "HN-1", "date": "2026-12-03", "host": "State eProcurement Portal",
              "letterhead": "State Medical Services Corporation" if agent_letterhead else "Directorate of Health Services",
              "signature": {"designation": "Director", "office": "Directorate of Health Services"}}
    road = {"id": "RN-1", "date": "2026-12-04", "host": "State eProcurement Portal", "letterhead": "Road Division 2",
            "signature": {"designation": "Executive Engineer", "office": "Road Division 2"}}
    return [health, road]


def reference_pairs(lot_b=False):
    p1 = {"issuer": "RCD", "reference": "NIT-07/2026-27", "lot": "07A", "title": "Strengthening of district road"}
    p1_bid = dict(p1, lot="07B") if lot_b else dict(p1)
    p2 = {"issuer": "RCD", "reference": "NIT-08/2026-27", "lot": "01", "title": "Repair of culverts"}
    p2_bid = dict(p2, reference="NIT-8/2026-27", lot="1")
    return {"P1": (p1, p1_bid), "P2": (p2, p2_bid)}


def display_pairs(extend=False):
    invitation = {"clauses": [{"no": "4", "label": "Last date and time for submission of bids",
                               "value": "2026-12-18T15:00+05:30"}]}
    listing = {"fields": [{"label": "Title", "value": "Strengthening of district road"},
                          {"label": "Display till", "value": "2026-12-25" if extend else "2026-12-18"}]}
    other_inv = {"clauses": [{"no": "5", "label": "Bid submission end date", "value": "2026-12-22T17:00+05:30"}]}
    other_list = {"fields": [{"label": "Last date of display", "value": "2026-12-22"}]}
    return {"D-045": (listing, invitation), "D-046": (other_list, other_inv)}


def _t(name, slug, expected, scopes=None):
    return {"name": name, "slug": slug, "expected": expected, "scopes": scopes or {}}


STEPS = ["issuer", "bidding", "change"]
TARGETS = [
    _t("CPWD", "01-cpwd", STEPS), _t("NHAI direct", "02-nhai", STEPS),
    _t("Railways incl. IREPS and units", "03-railways", ["zone", "ireps-unit", "bidding", "change"],
       {"zone": "zone", "ireps-unit": "unit"}),
    _t("GeM", "04-gem", ["buyer-file", "bidding", "change"], {"buyer-file": "buyer"}),
    _t("Bihar eProc2", "05-bihar", ["issuer", "bidding", "change", "district"], {"district": "district"}),
    _t("Andhra Pradesh", "06-ap", STEPS), _t("Uttar Pradesh", "07-up", STEPS), _t("Madhya Pradesh", "08-mp", STEPS),
    _t("Delhi", "09-delhi", STEPS), _t("Maharashtra", "10-maharashtra", STEPS), _t("Gujarat", "11-gujarat", STEPS),
    _t("Karnataka", "12-karnataka", STEPS), _t("West Bengal", "13-west-bengal", STEPS)]

# Synthetic stand-ins only: which step each target has evidence for in this fixture, and with what scope.
_HAVE = {"CPWD": ["issuer", "bidding", "change"], "NHAI direct": ["issuer", "bidding", "change"],
         "Railways incl. IREPS and units": [("zone", "zone"), ("ireps-unit", "unit"), ("ireps-unit", "zone"), "bidding"],
         "GeM": ["bidding", "change"], "Bihar eProc2": ["issuer", "bidding", "change"],
         "Andhra Pradesh": ["issuer"], "Uttar Pradesh": ["issuer", "bidding", "change"],
         "Madhya Pradesh": ["issuer", "bidding"], "Delhi": ["issuer"], "Maharashtra": [("bidding", "gem-replica")],
         "Gujarat": ["bidding"], "Karnataka": ["issuer", "bidding", "change"], "West Bengal": ["issuer", "bidding"]}


def route_evidence(drop_unit=False):
    items = []
    for n, (target, steps) in enumerate(sorted(_HAVE.items())):
        for step in steps:
            step, scope = step if isinstance(step, tuple) else (step, "direct")
            if drop_unit and (step, scope) == ("ireps-unit", "unit"):
                continue
            items.append({"target": target, "step": step, "scope": scope, "date": f"2026-12-{1 + n % 9:02d}",
                          "cite": f"synthetic:{target}:{step}:{scope}"})
    return items
