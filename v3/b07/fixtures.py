"""B07 synthetic fixtures modelled on the phase examples; every ID, date, host and clause here is invented."""
# The reference 71265093, the 2 December 13:10-13:30 window and the zone and division names come from the phase
# spec; the copies, bulletin, rosters and digests built from them here are synthetic replicas, never observed.
from copy import deepcopy

SYNTHETIC = True
AS_OF = "2026-11-15"

# ---------------------------------------------------------------- group 1: rail directory
ORGS = [{"id": "RB", "kind": "board", "name": "Railway Board"},
        {"id": "ZN-CR", "kind": "zone", "name": "Central Railway"},
        {"id": "ZN-WR", "kind": "zone", "name": "Western Railway"}]
OFFICES = [{"id": "OF-CR-PCE", "org": "ZN-CR", "name": "Principal Chief Engineer, Central Railway", "city": "Mumbai"},
           {"id": "OF-WR-PCMM", "org": "ZN-WR", "name": "Principal Chief Materials Manager, Western Railway",
            "city": "Mumbai"},
           {"id": "OF-RB-ED", "org": "RB", "name": "Executive Director Works, Railway Board", "city": "New Delhi"}]


def copies(board_mirror=False):
    rows = [
        {"copy": "CP-1", "ref": "CR-HQ-W-14-2026", "host": "cr.rail.invalid", "masthead": "Central Railway",
         "issuer_line": "Invited by the Principal Chief Engineer, Central Railway, for and on behalf of the President"},
        {"copy": "CP-2", "ref": "CR-HQ-W-14-2026", "host": "rb.rail.invalid", "masthead": "Railway Board",
         "issuer_line": "Principal Chief Engineer, Central Railway invites open tenders"},
        {"copy": "CP-3", "ref": "CR-HQ-W-14-2026", "host": "mirror.rail.invalid", "masthead": "Central Railway",
         "issuer_line": "Principal Chief Engineer, Central Railway invites open tenders"},
        {"copy": "CP-4", "ref": "WR-HQ-S-03-2026", "host": "wr.rail.invalid", "masthead": "Western Railway",
         "issuer_line": "Principal Chief Materials Manager, Western Railway invites e-tenders"}]
    if board_mirror:
        rows[2]["masthead"] = "Railway Board"
    return rows


def charts(new_division=False):
    rows = [{"zone": "ZN-CR", "chart": "SYN-CR-ORG-2026-04", "date": "2026-04-01",
             "divisions": [("DIV-CR-BB", "Mumbai"), ("DIV-CR-PA", "Pune"), ("DIV-CR-BSL", "Bhusawal"),
                           ("DIV-CR-NGP", "Nagpur"), ("DIV-CR-SUR", "Solapur")]},
            {"zone": "ZN-WR", "chart": "SYN-WR-ORG-2026-04", "date": "2026-04-01",
             "divisions": [("DIV-WR-BCT", "Mumbai Central"), ("DIV-WR-ADI", "Ahmedabad")]}]
    if new_division:
        later = deepcopy(rows[0])
        later.update(chart="SYN-CR-ORG-2026-10", date="2026-10-01")
        later["divisions"].append(("DIV-CR-NEW", "Synthetic New Division"))
        rows.append(later)
    return rows


TENDER_INDEX = [{"ref": "BB-ENGG-01-2026", "office": "DIV-CR-BB"}, {"ref": "BB-ENGG-02-2026", "office": "DIV-CR-BB"},
                {"ref": "PA-SIG-07-2026", "office": "DIV-CR-PA"}, {"ref": "BSL-ELEC-11-2026", "office": "DIV-CR-BSL"},
                {"ref": "NGP-ENGG-05-2026", "office": "DIV-CR-NGP"}, {"ref": "BCT-ENGG-03-2026", "office": "DIV-WR-BCT"},
                {"ref": "XX-STR-99-2026", "office": "DIV-XX-UNKNOWN"}]


def units(shared_address=False):
    rows = [{"id": "PU-LOCO", "kind": "production-unit", "parent": None, "address": "Admin Building, Loco Works Campus",
             "purchase_officer": "CMM/Loco Works", "delegation": {"independent": True}},
            {"id": "WS-LOCO-A", "kind": "workshop", "parent": "PU-LOCO", "address": "Block A, Loco Works Campus",
             "purchase_officer": "Dy. CMM/Bogie Shop", "delegation": {"independent": True}},
            {"id": "WS-LOCO-B", "kind": "workshop", "parent": "PU-LOCO", "address": "Block B, Loco Works Campus",
             "purchase_officer": "Dy. CMM/Traction Shop", "delegation": {"independent": True}},
            {"id": "WS-LOCO-C", "kind": "workshop", "parent": "PU-LOCO", "address": "Block C, Loco Works Campus",
             "purchase_officer": "Dy. CMM/Paint Shop", "delegation": {"independent": False}}]
    if shared_address:
        rows[1]["address"] = rows[2]["address"] = "Main Gate, Loco Works Campus"
    return rows


def unit_notices(shared_address=False):
    a = "Main Gate, Loco Works Campus" if shared_address else "Block A, Loco Works Campus"
    b = "Main Gate, Loco Works Campus" if shared_address else "Block B, Loco Works Campus"
    return [{"ref": "LOCO-A/ST/101/2026", "signatory": "Dy. CMM/Bogie Shop", "address": a},
            {"ref": "LOCO-A/ST/102/2026", "signatory": "Dy. CMM/Bogie Shop", "address": a},
            {"ref": "LOCO-B/ST/201/2026", "signatory": "Dy. CMM/Traction Shop", "address": b},
            {"ref": "LOCO/ST/301/2026", "signatory": "Dy. CMM/Paint Shop", "address": "Block C, Loco Works Campus"},
            {"ref": "LOCO/HQ/401/2026", "signatory": "CMM/Loco Works", "address": "Admin Building, Loco Works Campus"}]


ENTITIES = [{"id": "PSU-SRIC", "kind": "railway-psu", "legal_name": "Synthetic Rail Infrastructure Corporation Limited",
             "entity_id": "SYN-CIN-0001", "charter": "synthetic company under the railway ministry", "city": "Mumbai"},
            {"id": "METRO-SMRC", "kind": "metro", "legal_name": "Synthetic Metro Rail Corporation Limited",
             "entity_id": "SYN-CIN-0002", "charter": "synthetic centre-state joint venture", "city": "Mumbai"}]


def buyer_notices(same_depot=False):
    return [{"ref": "SRIC/DEPOT/11/2026", "legal_name": ENTITIES[0]["legal_name"], "entity_id": "SYN-CIN-0001",
             "project": "SYN-DEPOT-1"},
            {"ref": "SRIC/TRACK/12/2026", "legal_name": ENTITIES[0]["legal_name"], "entity_id": "SYN-CIN-0001",
             "project": "SYN-TRACK-4"},
            {"ref": "SMRC/CIVIL/07/2026", "legal_name": ENTITIES[1]["legal_name"], "entity_id": "SYN-CIN-0002",
             "project": "SYN-DEPOT-1" if same_depot else "SYN-METRO-DEPOT-2"}]


def leads(backdate=False):
    return [{"lead": "L-HOSP", "unit": "HOSP-CR-BY", "kind": "hospital", "ref": "BYH/MED/88/2026",
             "source_date": "2026-11-05" if backdate else "2026-11-20", "url": "https://cr.rail.invalid/hospital/88"},
            {"lead": "L-WS", "unit": "WS-CR-PL", "kind": "workshop", "ref": "PL/WS/34/2026", "source_date": "2026-11-18",
             "url": "https://cr.rail.invalid/workshop/34"},
            {"lead": "L-ZONE", "unit": "ZN-CR", "kind": "zonal", "ref": "CR-HQ-W-14-2026", "source_date": "2026-11-10",
             "url": "https://cr.rail.invalid/zone/14"}]


def _windows():
    rows = []
    for unit in ("HOSP-CR-BY", "WS-CR-PL", "ZN-CR"):
        rows.append({"unit": unit, "window": unit + "/W1", "from": "2026-11-01", "to": "2026-11-15"})
        rows.append({"unit": unit, "window": unit + "/W2", "from": "2026-11-16", "to": "2026-11-30"})
    return rows


IREPS_WINDOWS = _windows()
IREPS_INDEX = {"WS-CR-PL/W2": ["PL/WS/34/2026"], "ZN-CR/W1": ["CR-HQ-W-14-2026"],
               "HOSP-CR-BY/W1": ["BYH/MED/77/2026"], "HOSP-CR-BY/W2": []}


def placed_notices(drop_site=False):
    rows = [{"ref": "CR-HQ-W-14-2026", "site_clause": {"clause": "NIT para 2 (location of work)",
                                                       "place": "Jalgaon yard", "division": "DIV-CR-BSL"}},
            {"ref": "WR-HQ-S-03-2026", "site_clause": {"clause": "Schedule consignee column",
                                                       "place": "Ahmedabad stores depot", "division": "DIV-WR-ADI"}},
            {"ref": "LOCO-B/ST/201/2026", "posting_city": "Synthetic Loco Town",
             "site_clause": {"clause": "Delivery clause", "place": "Traction Motor Shop, Block B", "division": None}},
            {"ref": "SMRC/CIVIL/07/2026", "site_clause": {"clause": "Scope para 1", "place": "Synthetic metro depot site",
                                                          "division": None}},
            {"ref": "BYH/MED/88/2026", "posting_city": "Mumbai"}]
    if drop_site:
        del rows[0]["site_clause"]
    return rows

# ---------------------------------------------------------------- group 2: IREPS collection
CRIS = "https://ireps.rail.invalid"
CRIS_OWNER = "CRIS synthetic terms owner"
RIGHTS_AT = "2026-12-01T09:00:00Z"
ASSETS = {"facts": {"url": CRIS + "/facts/works", "owner": CRIS_OWNER, "class": "fact"},
          "links": {"url": CRIS + "/notice/view", "owner": CRIS_OWNER, "class": "link"},
          "documents": {"url": CRIS + "/docs/nit", "owner": CRIS_OWNER, "class": "document"},
          "feed": {"url": CRIS + "/feed/works", "owner": CRIS_OWNER, "class": "feed"}}


def _term(rid, action, path, cls, clause, end="2027-10-01T00:00:00Z"):
    return {"id": rid, "action": action, "path": path, "owner": CRIS_OWNER, "class": cls, "effect": "allow",
            "start": "2026-10-01T00:00:00Z", "end": end, "contract": clause}


def cris_terms(feed_expired=False):
    feed_end = "2026-11-30T00:00:00Z" if feed_expired else "2027-03-31T00:00:00Z"
    return {"snapshots": [{"id": "cris-terms-1", "origin": CRIS, "url": CRIS + "/terms",
                           "observed_at": "2026-10-01T00:00:00Z", "evidence": "Synthetic CRIS terms page section 3",
                           "rules": [_term("R-FACT", "metadata", "/facts/", "fact", "synthetic clause 3.1 facts"),
                                     _term("R-LINK", "link", "/notice/", "link", "synthetic clause 3.2 public links"),
                                     _term("R-FEED", "derivative", "/feed/", "feed", "synthetic clause 3.4 feed",
                                           end=feed_end)]}]}


UNIT_REGISTER = {"register": "SYN-UNIT-REG-2026-10", "date": "2026-10-01",
                 "units": {"DIV-CR-BB": ["works", "stores", "services"], "WS-CR-PL": ["works", "stores"]}}


def samples(drop_stores=False):
    rows = [{"id": "S1", "unit": "DIV-CR-BB", "stratum": "works", "ref": "BB-ENGG-01-2026", "observed": "2026-11-02"},
            {"id": "S2", "unit": "DIV-CR-BB", "stratum": "works", "ref": "BB-ENGG-02-2026", "observed": "2026-11-03"},
            {"id": "S3", "unit": "DIV-CR-BB", "stratum": "stores", "ref": "BB-STR-21-2026", "observed": "2026-11-03"},
            {"id": "S4", "unit": "DIV-CR-BB", "stratum": "services", "ref": "BB-SRV-05-2026", "observed": "2026-11-04"},
            {"id": "S5", "unit": "WS-CR-PL", "stratum": "works", "ref": "PL/WS/34/2026", "observed": "2026-11-05"},
            {"id": "S6", "unit": "WS-CR-PL", "stratum": "stores", "ref": "PL/ST/12/2026", "observed": "2026-11-05"}]
    return [r for r in rows if not (drop_stores and r["unit"] == "DIV-CR-BB" and r["stratum"] == "stores")]


def tender_records(workshop_reuse=False):
    rows = [{"copy": "T1", "unit": "DIV-CR-BB", "year": "2026-27", "number": "ENGG/12/2026", "route": "ireps-docs"},
            {"copy": "T2", "unit": "DIV-CR-BB", "year": "2026-27", "number": "ENGG / 12/2026", "route": "zone-board"},
            {"copy": "T3", "unit": "DIV-CR-PA", "year": "2026-27", "number": "ENGG/12/2026", "route": "ireps-docs"},
            {"copy": "T4", "unit": "DIV-CR-NGP", "year": "2026-27", "number": "STR/40/2026", "route": "ireps-docs"}]
    if workshop_reuse:
        rows.append({"copy": "T5", "unit": "WS-CR-BB-PL", "year": "2026-27", "number": "ENGG/12/2026",
                     "route": "ireps-docs"})
    return rows


def delivery_clauses(posted_guarantee=False):
    rows = [{"id": "C1", "text": "Bids shall be submitted online on IREPS only, up to 15:00 hrs on 23.12.2026."},
            {"id": "C2", "text": "Scanned copies of supporting documents shall be uploaded online up to 15:00 hrs on "
                                 "23.12.2026."},
            {"id": "C9", "text": "The tender schedule may be downloaded free of cost."}]
    if posted_guarantee:
        rows.append({"id": "C3", "text": "Original bank guarantee towards EMD shall be sent by registered post to "
                                         "Office of Dy. CMM, Synthetic Depot, Block 3 to reach before 15:00 hrs on "
                                         "22.12.2026."})
    return rows


OFFICIAL_HOSTS = {"ireps.rail.invalid", "cr.rail.invalid"}
REPRESENTED = {"DIV-CR-BB", "DIV-CR-PA"}


def handoff_leads():
    return [{"lead": "H1", "unit": "DIV-CR-BB", "notice": "BB-ENGG-01-2026",
             "handoff_url": CRIS + "/docs/BB-ENGG-01.pdf"},
            {"lead": "H2", "unit": "DEPOT-CR-SYN", "notice": "DEP/ST/77/2026",
             "handoff_url": "https://cr.rail.invalid/depot/DEP-77.pdf"}]


def resolutions(expired_new_unit=False):
    out = {CRIS + "/docs/BB-ENGG-01.pdf": {"kind": "document", "state": "ok", "digest": "sha256:" + "1" * 64},
           "https://cr.rail.invalid/depot/DEP-77.pdf": {"kind": "document", "state": "ok",
                                                         "digest": "sha256:" + "7" * 64}}
    if expired_new_unit:
        out["https://cr.rail.invalid/depot/DEP-77.pdf"] = {"kind": "landing", "state": "expired", "digest": None}
    return out


ROUTES = [{"route": "ireps-docs", "asset": "documents"}, {"route": "ireps-facts", "asset": "facts"},
          {"route": "zone-board", "asset": "links"}]


def route_works(zone_down=False):
    return {"ireps-docs": True, "ireps-facts": True, "zone-board": not zone_down}

# ---------------------------------------------------------------- group 3: works and services
def civil_notice(distant_office=False, drop_section=False):
    office = ({"name": "Sr. Divisional Engineer (Co-ord), Synthetic Far Division", "city": "Guwahati"}
              if distant_office else {"name": "Sr. Divisional Engineer (Co-ord), Bhusawal", "city": "Bhusawal"})
    clauses = [{"id": "SCH-A/1", "text": "Name of work: Through rail renewal between Km 412/0 and Km 419/6 in "
                                         "Jalgaon–Bhadli section of Bhusawal division."},
               {"id": "NIT-4", "text": "Location of work: Jalgaon–Bhadli section, Km 412/0 to Km 419/6."},
               {"id": "NIT-9", "text": "Tender documents are available on the portal."}]
    if drop_section:
        clauses = [clauses[2]]
    return {"ref": "BSL-ENGG-W-31-2026", "advertising_office": office, "clauses": clauses}


def packages(shared_station=False):
    s1 = {"package": "PKG-S1", "corridor": "COR-SYN-1", "kind": "signalling",
          "items": [{"item": "1", "station": "STN-A", "component": "Electronic interlocking"},
                    {"item": "2", "station": "STN-B", "component": "Electronic interlocking"}]}
    s2 = {"package": "PKG-S2", "corridor": "COR-SYN-1", "kind": "signalling",
          "items": [{"item": "1", "station": "STN-C", "component": "Axle counter"},
                    {"item": "2", "station": "STN-D", "component": "Axle counter"}]}
    e1 = {"package": "PKG-E1", "corridor": "COR-SYN-1", "kind": "electrical",
          "items": [{"item": "1", "station": "STN-A", "component": "Overhead equipment"}]}
    if shared_station:
        s1["items"].append({"item": "3", "station": "STN-C", "component": "Electronic interlocking"})
    return [s1, s2, e1]


STATION_ALIASES = {"CSMT": "CSMT", "Bombay V.T.": "CSMT", "Byculla": "BY", "Dadar": "DR", "Dahanu Road": "DRD",
                   "Umbergaon Road": "UBR", "Vapi": "VAPI"}


def station_notice(old_name=False):
    back = "Bombay V.T." if old_name else "CSMT"
    return {"ref": "CR-BB-SIG-07-2026", "stations_text": "Outbound: CSMT - Byculla - Dadar; Return: Dadar - Byculla - "
                                                         + back}


SPANS = [{"tender": "WR-BCT-SIG-09-2026", "section": "Dahanu Road-Vapi",
          "states": [{"state": "MH", "verified": True}, {"state": "GJ", "verified": True}]},
         {"tender": "WR-ADI-ENGG-04-2026", "section": "Ahmedabad-Vadodara", "states": [{"state": "GJ", "verified": True}]},
         {"tender": "CR-BB-ENGG-02-2026", "section": "Kalyan-Kasara", "states": [{"state": "MH", "verified": True}]},
         {"tender": "WR-BCT-ENGG-15-2026", "section": "Vapi-Synthetic Spur",
          "states": [{"state": "GJ", "verified": True}, {"state": "DN", "verified": False}]}]


def service_notice(open_next_day=False):
    opening = "24.12.2026" if open_next_day else "23.12.2026"
    return {"ref": "CR-BB-SRV-05-2026", "zone": "ZN-CR",
            "clauses": [{"id": "NIT-7", "text": "Last date and time for submission of bids: 15:00 hrs on 23.12.2026."},
                        {"id": "NIT-8", "text": "Tenders will be opened at 15:30 hrs on %s." % opening}]}


def multi_station_copies(second_copy=False):
    base = {"copy": "MS-1", "ref": "WR-BCT-SIG-09-2026", "zone": "ZN-WR", "advertising_office": {"name": "Sr. DSTE, Mumbai Central",
                                                                                "city": "Mumbai"},
            "stations_text": "Outbound: Dahanu Road - Umbergaon Road - Vapi",
            "clauses": [{"id": "NIT-2", "text": "Location of work: Dahanu Road–Vapi section, Km 124/0 to Km 167/4."},
                        {"id": "NIT-6", "text": "Closing for submission of bids: 15:00 hrs on 30.12.2026."}]}
    rows = [base]
    if second_copy:
        rows.append(dict(base, copy="MS-2", ref="WR-BCT-SIG-09-2026 ", stations_text="Outbound: Vapi - Dahanu Road"))
    return rows


def corridor_packages():
    return [{"package": "PKG-WR-S1", "corridor": "COR-WR-DRD-VAPI", "kind": "signalling",
             "items": [{"item": "1", "station": "DRD", "component": "Electronic interlocking"},
                       {"item": "2", "station": "UBR", "component": "Electronic interlocking"}]},
            {"package": "PKG-WR-S2", "corridor": "COR-WR-DRD-VAPI", "kind": "signalling",
             "items": [{"item": "1", "station": "VAPI", "component": "Axle counter"}]}]

# ---------------------------------------------------------------- group 4: stores and tenders
def stores_notices(surplus_sale=False):
    rows = [{"ref": "BB-STR-21-2026", "unit": "DIV-CR-BB", "schedule": {
                "role_clause": {"id": "NIT-1", "text": "The Railway invites offers for supply of composite brake blocks "
                                                       "(spare parts) as per Schedule A."},
                "delivery_clause": {"id": "NIT-5", "text": "The supplier shall deliver the stores to the consignee "
                                                           "within 60 days."}}},
            {"ref": "PL/ST/12/2026", "unit": "WS-CR-PL", "schedule": {
                "role_clause": {"id": "NIT-1", "text": "Offers are invited for procurement of bogie spares."},
                "delivery_clause": {"id": "NIT-6", "text": "The firm shall deliver to the workshop stores."}}}]
    if surplus_sale:
        rows.append({"ref": "BB-SALE-03-2026", "unit": "DIV-CR-BB", "schedule": {
            "role_clause": {"id": "SC-1", "text": "Sale of surplus stock: offers are invited for purchase of composite "
                                                  "brake blocks (spare parts) from the Railway, as is where is."},
            "delivery_clause": {"id": "SC-4", "text": "The firm shall take delivery of the lots at the depot gate "
                                                      "within 30 days."}}})
    return rows


def consignee_items(second_consignee=False, overallocate=False):
    rows = [{"schedule": "SCH-1", "item": "1", "line_total": 120,
             "allocations": [{"consignee": "CON-BB-DEPOT", "qty": 80}, {"consignee": "CON-PA-DEPOT", "qty": 40}]},
            {"schedule": "SCH-1", "item": "2", "line_total": 50, "allocations": [{"consignee": "CON-BB-DEPOT", "qty": 50}]},
            {"schedule": "SCH-1", "item": "3", "line_total": 60, "allocations": [{"consignee": "CON-NGP-DEPOT", "qty": 60}]}]
    if second_consignee:
        rows[2]["allocations"] = [{"consignee": "CON-NGP-DEPOT", "qty": 40},
                                  {"consignee": "CON-SUR-DEPOT", "qty": 30 if overallocate else 20}]
    return rows


RATE_CONTRACT = {"rc": "RC/CR/BB/2026/04", "valid_from": "2026-04-01", "valid_to": "2027-03-31"}


def rc_orders(different_periods=False):
    return [{"order": "PO-1001", "rc": "RC/CR/BB/2026/04", "date": "2026-06-10", "delivery_days": 60},
            {"order": "PO-1002", "rc": "RC/CR/BB/2026/04", "date": "2026-09-01",
             "delivery_days": 90 if different_periods else 60},
            {"order": "PO-1003", "rc": "RC/CR/BB/2026/04", "date": "2026-10-15"}]


def unit_feed(reusable_title=False):
    title = "Reusable stores: serviceable rails, lot 91" if reusable_title else "Sale of scrap rails, lot 91"
    return [{"id": "BB-STR-21-2026", "unit": "DIV-CR-BB", "title": "Supply of composite brake blocks",
             "catalogue": "tender", "payment": "The Railway shall pay the supplier within 30 days of receipt."},
            {"id": "AUC-BB-0091", "unit": "DIV-CR-BB", "title": title, "catalogue": "disposal",
             "payment": "The successful bidder shall pay the full sale value to the Railway before lifting."},
            {"id": "PL/ST/12/2026", "unit": "WS-CR-PL", "title": "Supply of bogie spares", "catalogue": "tender",
             "payment": "The Railway shall pay against inspected receipt."},
            {"id": "AUC-PL-0012", "unit": "WS-CR-PL", "title": "Scrap ferrous turnings", "catalogue": "e-auction",
             "payment": "Bidders pay the bid value to the Railway."}]


PACKET_NOTICES = [{"ref": "PL/ST/12/2026", "expected": ["NIT", "Schedule A - Items", "Schedule B - Consignees",
                                                        "Special conditions"]},
                  {"ref": "BB-STR-21-2026", "expected": ["NIT", "Schedule A - Items"]}]


def packet_files(login_schedule=False):
    pdf = {"kind": "pdf", "access": "public"}
    out = {"PL/ST/12/2026": {"NIT": dict(pdf), "Schedule A - Items": dict(pdf), "Schedule B - Consignees": dict(pdf),
                             "Special conditions": dict(pdf)},
           "BB-STR-21-2026": {"NIT": dict(pdf), "Schedule A - Items": dict(pdf)}}
    if login_schedule:
        out["PL/ST/12/2026"]["Schedule B - Consignees"] = {"kind": "login", "access": "login"}
    return out


def scrap_schedules():
    return {"BB-STR-21-2026": consignee_items(),
            "AUC-BB-0091": [{"schedule": "LOT", "item": "91", "line_total": 40,
                             "allocations": [{"consignee": "CON-BB-SCRAPYARD", "qty": 40}]}]}

# ---------------------------------------------------------------- group 5: rail amendments
BULLETIN = {"id": "SYN-IREPS-BUL-2026-12-02", "scope": "portal", "issued": "2026-12-02T16:00:00+05:30",
            "window": {"date": "2026-12-02", "from": "13:10", "to": "13:30"}, "conditions": {"status": "unopened"},
            "shift_days": 1}


def outage_tenders(compare_pair=False):
    rows = [{"tender": "BB-ENGG-01-2026", "zone": "ZN-CR", "closing": "2026-12-02T13:10:00+05:30", "status": "unopened"},
            {"tender": "PA-SIG-07-2026", "zone": "ZN-CR", "closing": "2026-12-02T13:20:00+05:30", "status": "unopened"},
            {"tender": "BCT-ENGG-03-2026", "zone": "ZN-WR", "closing": "2026-12-02T08:00:00+00:00", "status": "unopened"},
            {"tender": "NGP-ENGG-05-2026", "zone": "ZN-CR", "closing": "2026-12-02T12:55:00+05:30", "status": "unopened"},
            {"tender": "BSL-ELEC-11-2026", "zone": "ZN-CR", "closing": "2026-12-01T13:20:00+05:30", "status": "unopened"}]
    if compare_pair:
        rows += [{"tender": "SUR-STR-02-2026", "zone": "ZN-CR", "closing": "2026-12-02T13:20:00+05:30",
                  "status": "opened"},
                 {"tender": "ADI-ENGG-08-2026", "zone": "ZN-WR", "closing": "2026-12-02T13:31:00+05:30",
                  "status": "unopened"}]
    return rows


def corrections(division_fix=False):
    rows = [{"id": "CORR-NGP-01", "unit": "DIV-CR-NGP", "tender": "NGP-ENGG-05-2026", "field": "emd",
             "value": "INR 1,20,000", "issued": "2026-11-28T11:00:00+05:30"}]
    if division_fix:
        rows.append({"id": "CORR-PA-02", "unit": "DIV-CR-PA", "tender": "PA-SIG-07-2026", "field": "emd",
                     "value": "INR 2,50,000", "issued": "2026-12-02T13:15:00+05:30"})
    return rows


def item_tender(repeat_number=False):
    return {"ref": "NGP-STR-40-2026", "schedules": {"SCH-1": ["1", "2", "3"],
                                                    "SCH-2": ["1", "2", "3"] if repeat_number else ["1", "3"]}}


WITHDRAWAL = [{"order": "WD-1", "withdraw": [["SCH-1", "2"]], "cancel_entire": False}]


def byculla_copies(retitled=False):
    return [{"copy": "BY-CR", "source": "central-railway", "unit": "CR-BY", "ref": "71265093",
             "title": "Pre-bid meeting notice", "meeting_date": "2026-11-26", "digest": "sha256:" + "a" * 64,
             "proceedings": None},
            {"copy": "BY-IREPS", "source": "ireps", "unit": "CR-BY", "ref": "71265093",
             "title": "Minutes of pre-bid meeting" if retitled else "Pre-bid meeting",
             "meeting_date": "2026-11-26", "digest": "sha256:" + "b" * 64, "proceedings": None}]


OFFICE_CODES = {"DIV-CR-BB": "SYN-OFF-BB", "DIV-CR-PA": "SYN-OFF-PA", "DIV-CR-BSL": "SYN-OFF-BSL",
                "DIV-CR-NGP": "SYN-OFF-NGP", "DIV-CR-SUR": "SYN-OFF-SUR", "DIV-WR-BCT": "SYN-OFF-BCT",
                "DIV-WR-ADI": "SYN-OFF-ADI"}


def route_cells(drop_bsl_services=False):
    rows = [{"division": d, "category": c, "verified": True, "route": "ireps-" + c}
            for d, cats in (("DIV-CR-BB", CAT3), ("DIV-CR-PA", ("works",)), ("DIV-CR-BSL", CAT3),
                            ("DIV-WR-BCT", ("works", "stores"))) for c in cats]
    rows.append({"division": "DIV-CR-NGP", "category": "works", "verified": False, "route": "ireps-works"})
    return [r for r in rows if not (drop_bsl_services and r["division"] == "DIV-CR-BSL" and r["category"] == "services")]


CAT3 = ("works", "services", "stores")

# ---------------------------------------------------------------- exit
def exit_routes(stores_down=False):
    return {"ireps-works": True, "ireps-stores": not stores_down, "zone-board": True}


OBSERVED_UNITS = {"DIV-CR-BSL": 1, "WS-CR-PL": 1, "DIV-CR-SUR": 0, "DIV-CR-NEW": None}
