"""B28 synthetic fixtures. Every value is invented; references only mimic the shape of real notices."""
from copy import deepcopy

SYNTHETIC = True
WINDOW = {"id": "AW-B28-2026-11", "start": "2026-11-02", "end": "2026-11-27"}

# ================================================================ group 1: Manipur
MN_STATE = "https://mn-state-tenders.invalid"
MN_PHED = "https://mn-phed-board.invalid"
MN_PWD = "https://mn-pwd-board.invalid"
MN_DISTRICT = "https://mn-district-board.invalid"


def mn_routes(state="available"):
    """B28.01 Route checks in the audit window; `state` sets only the statewide endpoint's result."""
    return deepcopy([
        {"route": "MN-STATE", "kind": "statewide", "url": MN_STATE + "/active", "window": WINDOW["id"],
         "checked_at": "2026-11-10T11:00", "status": state},
        {"route": "MN-PHED", "kind": "department", "url": MN_PHED + "/tenders", "window": WINDOW["id"],
         "checked_at": "2026-11-10T11:05", "status": "available"},
        {"route": "MN-PWD", "kind": "department", "url": MN_PWD + "/notices", "window": WINDOW["id"],
         "checked_at": "2026-11-10T11:09", "status": "available"}])


def mn_department_records():
    """B28.01 Department records; each carries the evidence link it was verified on (N3 only on the state list)."""
    return deepcopy([
        {"id": "MN-N1", "department": "SYN-MN-PHED", "ref": "SYN-PHED/MN/EE-IW/T-07/2026-27",
         "evidence": {"route": "MN-PHED", "url": MN_PHED + "/tenders/t-07.pdf", "verified": True,
                      "observed_at": "2026-11-09T10:20"}},
        {"id": "MN-N2", "department": "SYN-MN-PWD", "ref": "SYN-PWD/MN/BD-II/NIT-31/2026-27",
         "evidence": {"route": "MN-PWD", "url": MN_PWD + "/notices/nit-31.pdf", "verified": True,
                      "observed_at": "2026-11-09T10:40"}},
        {"id": "MN-N3", "department": "SYN-MN-PWD", "ref": "SYN-PWD/MN/BD-II/NIT-32/2026-27",
         "evidence": {"route": "MN-STATE", "url": MN_STATE + "/active/row-32", "verified": False,
                      "observed_at": "2026-11-09T10:45"}}])


def mn_works_invitation(header=None):
    """B28.02 A permitted public works invitation: division in the header, sites in the schedule."""
    return deepcopy({
        "ref": "SYN-PWD/MN/BD-II/NIT-31/2026-27",
        "header": header if header is not None else
        "Office of the Executive Engineer, SYN Building Division No. II, Public Works Department, Manipur",
        "schedule": [{"sl": 1, "work": "Construction of boundary wall",
                      "site": "SYN Government Higher Secondary School, Moirang", "district": "Bishnupur"},
                     {"sl": 2, "work": "Repair of approach road",
                      "site": "SYN Primary Health Sub-Centre, Kumbi", "district": "Bishnupur"}],
        "source": {"url": MN_PWD + "/notices/nit-31.pdf", "issued_on": "2026-11-05",
                   "observed_at": "2026-11-09T10:40", "local": True}})


def mn_state_lookup():
    """B28.02 The statewide lookup response for the same invitation (absent during an outage)."""
    return {"ref": "SYN-PWD/MN/BD-II/NIT-31/2026-27", "state_tender_id": "SYN-2026_MNPWD_31207_1",
            "division": "SYN Building Division No. II"}


MN_OFFICES = {
    "SYN-MN-PHED-EE-IW": {"name": "SYN Executive Engineer, Imphal West Water Supply Division", "dept_code": "PHED"},
    "SYN-MN-PHED-EE-TB": {"name": "SYN Executive Engineer, Thoubal Water Supply Division", "dept_code": "PHED"},
    "SYN-MN-HFW-DHS": {"name": "SYN Directorate of Health Services", "dept_code": "HFW"},
}


def mn_health_orders(clinical=False):
    """B28.03 Engineering and health orders; `clinical` adds a medicine order with a public-health heading."""
    rows = [{"id": "MN-O1", "office": "SYN-MN-PHED-EE-IW", "ref": "SYN-PHED/MN/EE-IW/T-07/2026-27",
             "heading": "Public Health Engineering Department: augmentation of water supply scheme, Lamphel",
             "service": "Laying of distribution pipeline and pump house for water supply"},
            {"id": "MN-O2", "office": "SYN-MN-PHED-EE-TB", "ref": "SYN-PHED/MN/EE-TB/T-11/2026-27",
             "heading": "Public Health Engineering Department: overhead tank, Wangjing",
             "service": "Construction of overhead tank for rural water supply"}]
    if clinical:
        rows.append({"id": "MN-O3", "office": "SYN-MN-HFW-DHS", "ref": "SYN-DHS/MN/PUR/22/2026-27",
                     "heading": "Public Health: supply for district public health programme",
                     "service": "Supply of essential medicines and surgical consumables"})
    return deepcopy(rows)


MN_MUNICIPALITIES = {"SYN Moirang Municipal Council": "SYN-MN-ULB-MOIRANG",
                     "SYN Bishnupur Municipal Council": "SYN-MN-ULB-BISHNUPUR",
                     "SYN Thoubal Municipal Council": "SYN-MN-ULB-THOUBAL"}


def mn_civic_notices():
    """B28.04 Civic notices hosted on a district board; the signature names the municipality that issued them."""
    return deepcopy([
        {"id": "MN-C1", "board": "district:Bishnupur", "url": MN_DISTRICT + "/bishnupur/civic/14",
         "ref": "SYN-MMC/ENG/14/2026-27", "verified_on_board": True, "verified_at": "2026-11-12T09:30",
         "signature": {"office": "SYN Moirang Municipal Council", "designation": "Executive Officer"}},
        {"id": "MN-C2", "board": "district:Bishnupur", "url": MN_DISTRICT + "/bishnupur/civic/03",
         "ref": "SYN-BMC/ENG/03/2026-27", "verified_on_board": True, "verified_at": "2026-11-12T09:34",
         "signature": {"office": "SYN Bishnupur Municipal Council", "designation": "Executive Officer"}},
        {"id": "MN-C3", "board": "district:Bishnupur", "url": MN_DISTRICT + "/bishnupur/civic/x1",
         "ref": "SYN-NP/ENG/01/2026-27", "verified_on_board": True, "verified_at": "2026-11-12T09:36",
         "signature": {"office": "SYN Kumbi Nagar Panchayat", "designation": "Executive Officer"}}])


def mn_checks(state_register="ok"):
    """B28.04 Availability checks kept apart from the notice index; only the state register result varies."""
    return {"state_register": {"status": state_register, "checked_at": "2026-11-12T10:00"},
            "district_board:Bishnupur": {"status": "ok", "checked_at": "2026-11-12T09:25"}}


def mn_district_bids():
    """B28.05 District invitations; two councils print the same bid number in different districts."""
    return deepcopy([
        {"district": "Bishnupur", "issuer": "SYN-MN-ULB-MOIRANG", "bid_no": "SYN-MC/ENG/14/2026-27",
         "deadline": "2026-11-20T15:00", "source": MN_DISTRICT + "/bishnupur/civic/14"},
        {"district": "Thoubal", "issuer": "SYN-MN-ULB-THOUBAL", "bid_no": "SYN-MC/ENG/14/2026-27",
         "deadline": "2026-11-21T15:00", "source": MN_DISTRICT + "/thoubal/civic/14"}])


def mn_extensions(local=False):
    """B28.05 Extensions observed; `local` adds the Bishnupur district board's extension."""
    rows = []
    if local:
        rows.append({"id": "MN-EXT-1", "district": "Bishnupur", "issuer": "SYN-MN-ULB-MOIRANG",
                     "bid_no": "SYN-MC / ENG / 14 / 2026-27", "new_deadline": "2026-11-27T15:00",
                     "issued_on": "2026-11-18", "channel": "district-board",
                     "url": MN_DISTRICT + "/bishnupur/civic/14-ext-1"})
    return deepcopy(rows)


def mn_state_feed(status="unavailable"):
    """B28.05 The statewide amendment feed's check in the window."""
    return {"route": "MN-STATE-AMEND", "status": status, "checked_at": "2026-11-18T12:00"}


def mn_group(state_gap=False):
    """B28-1 Group inputs; `state_gap` takes down every statewide route, lookup, register check and feed at once."""
    return {"window": WINDOW["id"], "routes": mn_routes("unavailable" if state_gap else "available"),
            "records": mn_department_records(), "invitation": mn_works_invitation(),
            "state_lookup": None if state_gap else mn_state_lookup(), "civic": mn_civic_notices(),
            "municipalities": dict(MN_MUNICIPALITIES), "checks": mn_checks("interrupted" if state_gap else "ok"),
            "bids": mn_district_bids(), "extensions": mn_extensions(local=True),
            "state_feed": mn_state_feed("unavailable" if state_gap else "available")}


# ================================================================ group 2: Mizoram
MZ_DEPT = "https://mz-dept-board.invalid"
MZ_DISTRICT = "https://mz-district-board.invalid"
MZ_COUNCIL = "https://mz-council-board.invalid"
MZ_T19 = "SYN-EE/AWD/T-19/2026-27"
MZ_SUP04 = "SYN-DHS/MZ/SUP-04/2026-27"


def mz_notices(circular=False):
    """B28.06 Mizoram notices; `circular` inserts an administrative circular that cites tender T-19."""
    rows = [{"id": "MZ-1", "url": MZ_DEPT + "/pwd/t-19",
             "text": "The Executive Engineer, SYN Aizawl West Division, PWD invites sealed tenders from registered "
                     "contractors for resurfacing of the SYN Chanmari link road. Ref: " + MZ_T19 + ". Last date of "
                     "submission: 24.11.2026 up to 2:00 PM."},
            {"id": "MZ-2", "url": MZ_DEPT + "/dhs/sup-04",
             "text": "Online bids are invited by the SYN Director of Health Services for supply of hospital "
                     "consumables. Ref: " + MZ_SUP04 + ". Bid submission end date: 26/11/2026 15:00."},
            {"id": "MZ-3", "url": MZ_DEPT + "/it/eoi-02",
             "text": "Expression of interest is invited from agencies for a district data survey. "
                     "Ref: SYN-ICT/MZ/EOI-02/2026-27. Details will follow."}]
    if circular:
        rows.append({"id": "MZ-CIRC-1", "url": MZ_DEPT + "/pwd/circular-41",
                     "text": "CIRCULAR. All divisional officers are informed that tender " + MZ_T19 + " shall be "
                             "processed only through the e-procurement system. Officers shall ensure that bids are "
                             "not accepted after the last date of submission, 24.11.2026."})
    return deepcopy(rows)


def mz_supply(line2=("150", "boxes")):
    """B28.07 A supply invitation: quantity and unit per line, one estimate in the summary."""
    return deepcopy({"ref": MZ_SUP04, "summary": "Estimated cost: ₹ 18,50,000 (inclusive of taxes)",
                     "lines": [{"sl": 1, "item": "Disposable syringe 5 ml", "qty": "200", "unit": "boxes"},
                               {"sl": 2, "item": "Surgical gloves, medium", "qty": line2[0], "unit": line2[1]},
                               {"sl": 3, "item": "Digital thermometer", "qty": "60", "unit": "pieces"}]})


MZ_DIRECTORY = {
    "SYN-MZ-PWD-RD-AIZN": {"agency": "SYN-MZ-PWD", "office": "SYN Aizawl North Roads Division"},
    "SYN-MZ-PWD-RD-LUN": {"agency": "SYN-MZ-PWD", "office": "SYN Lunglei Roads Division"},
    "SYN-MZ-PED-STORES": {"agency": "SYN-MZ-PED", "office": "SYN Power and Electricity Department, Stores Division"},
}
MZ_POWER = "SYN Power and Electricity Department, Mizoram"
MZ_UTILITIES = {MZ_POWER: "SYN-MZ-PED"}


def mz_orders(shared_provider=False):
    """B28.08 Roads division orders; `shared_provider` makes the second division buy power from the same provider."""
    second = ({"name": MZ_POWER, "role_on_order": "supplier", "supplies": "electricity"} if shared_provider else
              {"name": "SYN Highland Bitumen Traders", "role_on_order": "supplier", "supplies": "bitumen"})
    return deepcopy([
        {"id": "MZ-O1", "office_code": "SYN-MZ-PWD-RD-AIZN", "item": "HT power connection for hot-mix plant",
         "supplier": {"name": MZ_POWER, "role_on_order": "supplier", "supplies": "electricity"}},
        {"id": "MZ-O2", "office_code": "SYN-MZ-PWD-RD-LUN",
         "item": "Power supply for road crusher unit" if shared_provider else "Bitumen VG-30, 40 drums",
         "supplier": second},
        {"id": "MZ-O3", "office_code": "SYN-MZ-PED-STORES", "item": "Distribution transformers 63 kVA",
         "supplier": {"name": "SYN Northeast Transformer Works", "role_on_order": "supplier", "supplies": "equipment"}}])


MZ_COUNCILS = {"SYN Lai Autonomous District Council": "SYN-MZ-LADC-ENGG",
               "SYN Mara Autonomous District Council": "SYN-MZ-MADC-ENGG"}
MZ_COUNCIL_ALIASES = {"SYN LADC": "SYN Lai Autonomous District Council",
                      "SYN MADC": "SYN Mara Autonomous District Council"}


def mz_council_originals():
    """B28.09 Autonomous council originals with their signing office, issue date and reference."""
    return deepcopy([
        {"id": "MZ-ADC-1", "signing_office": "SYN Lai Autonomous District Council", "ref": "SYN-LADC/ENGG/T-08/2026-27",
         "issued_on": "2026-11-06", "url": MZ_COUNCIL + "/ladc/t-08"},
        {"id": "MZ-ADC-2", "signing_office": "SYN Mara Autonomous District Council", "ref": "SYN-MADC/ENGG/T-03/2026-27",
         "issued_on": "2026-11-07", "url": MZ_COUNCIL + "/madc/t-03"}])


def mz_district_copies(short_name=False):
    """B28.09 District copies; `short_name` adds a Lawngtlai copy printed under the council's short name."""
    rows = [{"id": "MZ-DC-2", "signing_office": "SYN Mara Autonomous District Council",
             "ref": "SYN-MADC / ENGG / T-03 / 2026-27", "issued_on": "2026-11-07", "url": MZ_DISTRICT + "/siaha/t-03"}]
    if short_name:
        rows.append({"id": "MZ-DC-1", "signing_office": "SYN LADC", "ref": "SYN-LADC/ENGG/T-08/2026-27",
                     "issued_on": "2026-11-06", "url": MZ_DISTRICT + "/lawngtlai/t-08"})
    return deepcopy(rows)


def mz_labels(english=False):
    """B28.10 Amendment labels (synthetic Mizo wording); `english` adds an English label for Mizo revision 1."""
    rows = [{"id": "MZ-L1", "issuer": "SYN-MZ-PWD-AWD", "invitation": MZ_T19, "lang": "lus",
             "label": "Tihdanglamna No. 1", "url": MZ_DEPT + "/pwd/t-19/lus-1"},
            {"id": "MZ-L2", "issuer": "SYN-MZ-PWD-AWD", "invitation": MZ_T19, "lang": "lus",
             "label": "Tihdanglamna No. 2", "url": MZ_DEPT + "/pwd/t-19/lus-2"},
            {"id": "MZ-L3", "issuer": "SYN-MZ-DHS", "invitation": MZ_SUP04, "lang": "en",
             "label": "Corrigendum No. 1", "url": MZ_DEPT + "/dhs/sup-04/en-1"}]
    if english:
        rows.append({"id": "MZ-L4", "issuer": "SYN-MZ-PWD-AWD", "invitation": "SYN-EE / AWD / T-19 / 2026-27",
                     "lang": "en", "label": "Corrigendum-1", "url": MZ_DEPT + "/pwd/t-19/en-1"})
    return deepcopy(rows)


def mz_group(circular=False):
    """B28-2 Group inputs; `circular` inserts the administrative circular and a label citing it."""
    labels = mz_labels(english=True)
    if circular:
        labels.append({"id": "MZ-L9", "issuer": "SYN-MZ-PWD-AWD", "invitation": "SYN-PWD/CIRC-41/2026",
                       "lang": "en", "label": "Corrigendum No. 1", "url": MZ_DEPT + "/pwd/circular-41/en-1"})
    return {"notices": mz_notices(circular), "labels": labels, "supply": mz_supply()}


# ================================================================ group 3: Nagaland
NL_PWD = "https://nl-pwd-board.invalid"
NL_POWER = "https://nl-power-board.invalid"
NL_UDD = "https://nl-udd-board.invalid"
NL_T22 = "SYN-PWD/NL/KOH/T-22/2026-27"


def nl_boards(scans=False):
    """B28.11 Department boards; `scans` replaces the PWD board's searchable rows with dated scan links."""
    pwd = ([{"kind": "scan", "url": NL_PWD + "/tenders/scan-1104.pdf", "dated": "2026-11-04"},
            {"kind": "scan", "url": NL_PWD + "/tenders/scan-1106.pdf", "dated": "2026-11-06"}] if scans else
           [{"kind": "row", "tender_no": NL_T22, "dated": "2026-11-04"},
            {"kind": "row", "tender_no": "SYN-PWD/NL/KOH/T-23/2026-27", "dated": "2026-11-06"}])
    return deepcopy([
        {"id": "NL-B1", "department": "SYN-NL-PWD", "page": NL_PWD + "/tenders", "items": pwd},
        {"id": "NL-B2", "department": "SYN-NL-POWER", "page": NL_POWER + "/notices",
         "items": [{"kind": "row", "tender_no": "SYN-DOP/NL/WD-KOH/T-05/2026-27", "dated": "2026-11-05"}]},
        {"id": "NL-B3", "department": "SYN-NL-UDD", "page": NL_UDD + "/notices",
         "items": [{"kind": "scan", "url": NL_UDD + "/notices/nit-07.pdf", "dated": "2026-11-08"}]}])


def nl_scans(obscure=False):
    """B28.12 Permitted scans with a transcribed printed reference; `obscure` makes one character unreadable."""
    return deepcopy([
        {"id": "NL-S1", "permitted": True, "source_page": NL_UDD + "/notices", "file": NL_UDD + "/notices/nit-07.pdf",
         "page_no": 1, "office_code": "SYN-NL-UDD-DMP",
         "printed_ref": "SYN-UDD/NL/DMP/NIT-0�/2026-27" if obscure else "SYN-UDD/NL/DMP/NIT-07/2026-27"},
        {"id": "NL-S2", "permitted": True, "source_page": NL_PWD + "/tenders", "file": NL_PWD + "/tenders/scan-1106.pdf",
         "page_no": 2, "office_code": "SYN-NL-PWD-WD-KOH", "printed_ref": "SYN-PWD/NL/KOH/T-23/2026-27"}])


def nl_hierarchy(renamed=False):
    """B28.13 The official office hierarchy; `renamed` gives the power works division the PWD office's name."""
    return deepcopy({
        "agencies": {"SYN-NL-PWD": "SYN Public Works Department, Nagaland", "SYN-NL-POWER": "SYN Department of Power",
                     "SYN-NL-UDD": "SYN Urban Development Department"},
        "offices": {"SYN-NL-PWD-WD-KOH": {"name": "SYN Works Division, Kohima", "parent": "SYN-NL-PWD"},
                    "SYN-NL-PWR-WD-KOH": {"name": "SYN Works Division, Kohima" if renamed else
                                          "SYN Power Works Division, Kohima", "parent": "SYN-NL-POWER"},
                    "SYN-NL-UDD-DMP": {"name": "SYN Urban Development Division, Dimapur", "parent": "SYN-NL-UDD"}}})


def nl_works_notices(renamed=False):
    """B28.13 Works notices with the printed office and the office code from the signature block."""
    return deepcopy([
        {"id": "NL-W1", "office_code": "SYN-NL-PWD-WD-KOH", "printed_office": "SYN Works Division, Kohima"},
        {"id": "NL-W2", "office_code": "SYN-NL-PWR-WD-KOH",
         "printed_office": "SYN Works Division, Kohima" if renamed else "SYN Power Works Division, Kohima"}])


NL_DISTRICT_REGISTER = {"SYN-NL-DC-DMP": {"buyer": "SYN Deputy Commissioner's Office, Dimapur"}}
NL_URBAN_REGISTER = {"SYN-NL-ULB-DMP": {"buyer": "SYN Dimapur Municipal Council"}}


def nl_invitations(same_title=False):
    """B28.14 A district office and an urban council invitation; `same_title` gives both one resurfacing title."""
    return deepcopy([
        {"id": "NL-I1", "title": "Road resurfacing works, Dimapur" if same_title else
         "Road resurfacing, SYN Dimapur bypass link road",
         "signature": {"designation": "Deputy Commissioner", "register_code": "SYN-NL-DC-DMP"}},
        {"id": "NL-I2", "title": "Road resurfacing works, Dimapur" if same_title else
         "Road resurfacing, SYN ward 9 town roads",
         "signature": {"designation": "Administrator", "register_code": "SYN-NL-ULB-DMP"}}])


NL_BID = {"ref": NL_T22, "issued_on": "2026-11-04",
          "clauses": {"eligibility": "Class II contractors registered with SYN PWD Nagaland",
                      "completion": "6 (six) months"}}


def nl_corrections(replaced=False):
    """B28.15 Permitted correction files; `replaced` adds a replacement of correction 1 with a revised eligibility clause."""
    rows = [{"id": "NL-CR-1", "link": NL_PWD + "/tenders/t-22/corr-1.pdf", "issued_on": "2026-11-10", "permitted": True,
             "clauses": {"eligibility": "Class II contractors registered with SYN PWD Nagaland",
                         "completion": "8 (eight) months"}}]
    if replaced:
        rows.append({"id": "NL-CR-1", "link": NL_PWD + "/tenders/t-22/corr-1-rev.pdf", "issued_on": "2026-11-14",
                     "permitted": True,
                     "clauses": {"eligibility": "Class I or Class II contractors registered with SYN PWD Nagaland",
                                 "completion": "8 (eight) months"}})
    return deepcopy(rows)


def nl_group(obscure=False):
    """B28-3 Group inputs; `obscure` makes the scanned urban invitation's printed reference unreadable."""
    return {"boards": nl_boards(scans=True), "scans": nl_scans(obscure), "hierarchy": nl_hierarchy()}


# ================================================================ group 4: Tripura
TR_PORTAL = "https://tr-tenders.invalid"
TR_DISTRICT = "https://tr-district-board.invalid"
TR_COUNCIL = "https://tr-council-board.invalid"
TR_AT = "2026-11-15T12:00"
TR_REFS = {"TR-T1": "SYN-EE/PWD-AGT/DNIT-41/2026-27", "TR-T2": "SYN-EE/DWS-KLS/NIT-06/2026-27",
           "TR-T3": "SYN-EE/RD-BLN/NIT-13/2026-27"}


def tr_hits(keep_withdrawn=False):
    """B28.16 Search hits shown as active; `keep_withdrawn` leaves the withdrawn T3 in the results."""
    ids = ["TR-T1", "TR-T2"] + (["TR-T3"] if keep_withdrawn else [])
    return [{"id": i, "ref": TR_REFS[i], "search_status": "active", "url": TR_PORTAL + "/search/" + i.lower()}
            for i in ids]


def tr_events(t3_withdrawn=True):
    """B28.16 Official lifecycle events; the T2 withdrawal is unverified, the T3 withdrawal is verified."""
    rows = [{"bid": "TR-T1", "type": "published", "effective": "2026-11-03T10:00", "deadline": "2026-11-24T15:00",
             "verified": True},
            {"bid": "TR-T2", "type": "published", "effective": "2026-11-04T10:00", "deadline": "2026-11-26T15:00",
             "verified": True},
            {"bid": "TR-T2", "type": "withdrawn", "effective": "2026-11-13T10:00", "verified": False},
            {"bid": "TR-T3", "type": "published", "effective": "2026-11-05T10:00", "deadline": "2026-11-28T15:00",
             "verified": True}]
    if t3_withdrawn:
        rows.append({"bid": "TR-T3", "type": "withdrawn", "effective": "2026-11-12T17:00", "verified": True})
    return deepcopy(rows)


def tr_department_notice():
    """B28.17 A permitted departmental notice with its own filing instructions and a corrigendum."""
    return deepcopy({"ref": "SYN-EE/RD-KHW/NIT-09/2026-27",
                     "header": "Office of the Executive Engineer, SYN Khowai Division, Rural Development Department",
                     "filing": [{"source": "NIT", "issued_on": "2026-10-28", "last_date": "2026-11-12T15:00"},
                                {"source": "Corrigendum-1", "issued_on": "2026-11-08", "last_date": "2026-11-14T15:00"}]})


def tr_search_summary(status="closed"):
    """B28.17 The search summary row for the same notice; `status` is what the summary claims."""
    return {"ref": "SYN-EE/RD-KHW/NIT-09/2026-27", "status": status}


TR_OFFICES = {
    "SYN-TR-TSECL-ED-UDP": {"name": "SYN Electrical Division, Udaipur", "agency": "SYN-TR-TSECL"},
    "SYN-TR-RD-GOMATI": {"name": "SYN Rural Development Department, Gomati District", "agency": "SYN-TR-RD"},
}


def tr_electrification(funder_first=False):
    """B28.18 A rural electrification tender; `funder_first` names the grant provider first in the heading."""
    heading = ("SYN Rural Development Department, Gomati District: rural electrification of SYN Kakraban block, "
               "executed by SYN Tripura State Electricity Corporation" if funder_first else
               "SYN Tripura State Electricity Corporation: rural electrification of SYN Kakraban block")
    return deepcopy({"ref": "SYN-TSECL/ED-UDP/T-17/2026-27", "heading": heading,
                     "inviting_authority": {"office_code": "SYN-TR-TSECL-ED-UDP"},
                     "funding_clause": "The work is funded by SYN Rural Development Department, Gomati District, "
                                       "under the rural infrastructure scheme."})


TR_DM_SIGNATURE = {"designation": "District Magistrate and Collector", "office": "SYN Dhalai District",
                   "buyer_code": "SYN-TR-DIST-DHALAI"}


def tr_district_original():
    """B28.19 The signed district invitation naming the district as buyer."""
    return deepcopy({"ref": "SYN-DM/DHL/NIT-12/2026-27", "url": TR_DISTRICT + "/dhalai/nit-12.pdf",
                     "signature": TR_DM_SIGNATURE})


def tr_council_repost(cover=False):
    """B28.19 The council's repost; `cover` adds the council's own signed cover page in front."""
    pages = [{"kind": "body", "ref": "SYN-DM / DHL / NIT-12 / 2026-27", "signature": dict(TR_DM_SIGNATURE)}]
    if cover:
        pages.insert(0, {"kind": "cover", "text": "Forwarded for wide publicity",
                         "signature": {"designation": "Principal Officer", "office": "SYN TTAADC",
                                       "buyer_code": "SYN-TR-TTAADC"}})
    return deepcopy({"url": TR_COUNCIL + "/repost/nit-12", "council": "SYN-TR-TTAADC", "pages": pages})


TR_LISTING = {"ref": "SYN-EE/PWD-AGT/DNIT-41/2026-27", "shown_deadline": "2026-11-28T15:00"}


def tr_bid_events(cancel=False):
    """B28.20 Official events in arrival order; `cancel` appends a cancellation dated after the extension."""
    rows = [{"id": "EV2", "type": "extended", "effective": "2026-11-15T11:00", "deadline": "2026-11-28T15:00",
             "verified": True},
            {"id": "EV1", "type": "published", "effective": "2026-11-03T10:00", "deadline": "2026-11-20T15:00",
             "verified": True}]
    if cancel:
        rows.append({"id": "EV3", "type": "cancelled", "effective": "2026-11-18T16:00", "verified": True})
    return deepcopy(rows)


def tr_group(withdrawn_visible=False):
    """B28-4 Group inputs; `withdrawn_visible` withdraws T3 while it stays in the active search results."""
    return {"hits": tr_hits(keep_withdrawn=True), "events": tr_events(t3_withdrawn=withdrawn_visible), "at": TR_AT,
            "notice": tr_department_notice(), "summary": tr_search_summary("open")}


# ================================================================ group 5: India reconciliation
# Synthetic replica of a dated reference edition; codes follow the public two-letter subdivision pattern.
REF_EDITION = {"edition": "SYN-JUR-REF-2026-12-01", "dated": "2026-12-01", "synthetic": True}
STATE_CODES = {"AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam", "BR": "Bihar", "CG": "Chhattisgarh",
               "GA": "Goa", "GJ": "Gujarat", "HR": "Haryana", "HP": "Himachal Pradesh", "JH": "Jharkhand",
               "KA": "Karnataka", "KL": "Kerala", "MP": "Madhya Pradesh", "MH": "Maharashtra", "MN": "Manipur",
               "ML": "Meghalaya", "MZ": "Mizoram", "NL": "Nagaland", "OD": "Odisha", "PB": "Punjab", "RJ": "Rajasthan",
               "SK": "Sikkim", "TN": "Tamil Nadu", "TS": "Telangana", "TR": "Tripura", "UP": "Uttar Pradesh",
               "UK": "Uttarakhand", "WB": "West Bengal"}
UT_CODES = {"AN": "Andaman and Nicobar Islands", "CH": "Chandigarh",
            "DH": "Dadra and Nagar Haveli and Daman and Diu", "DL": "Delhi", "JK": "Jammu and Kashmir", "LA": "Ladakh",
            "LD": "Lakshadweep", "PY": "Puducherry"}
MERGER_ORDERS = [{"id": "SYN-MERGER-ORDER-2019", "effective": "2020-01-26", "into": "DH",
                  "predecessors": ["Dadra and Nagar Haveli", "Daman and Diu"]}]


def state_reference():
    """B28.21 The dated 28-state reference set (synthetic replica)."""
    return dict(REF_EDITION, codes=dict(STATE_CODES))


def ut_reference():
    """B28.22 The eight UT identifiers with the merger order (synthetic replica)."""
    return dict(REF_EDITION, codes=dict(UT_CODES), mergers=deepcopy(MERGER_ORDERS))


def state_roster(duplicate=False):
    """B28.21 A 28-row state roster; `duplicate` replaces Manipur with a second Mizoram row."""
    rows = [{"code": c, "name": n} for c, n in sorted(STATE_CODES.items())]
    if duplicate:
        rows = [{"code": "MZ", "name": "Mizoram"} if r["code"] == "MN" else r for r in rows]
    return rows


def ut_roster(second_legacy=False):
    """B28.22 Eight UT rows, the merged UT under a predecessor name; `second_legacy` puts its other name in Ladakh's row."""
    names = ["Andaman and Nicobar Islands", "Chandigarh", "Daman and Diu", "Delhi", "Jammu and Kashmir",
             "Dadra and Nagar Haveli" if second_legacy else "Ladakh", "Lakshadweep", "Puducherry"]
    return [{"name": n} for n in names]


BUYER_REGISTER = {
    "SYN-LID-MN-PWD": {"name": "SYN Public Works Department, Manipur", "tier": "state", "state": "MN"},
    "SYN-LID-MN-IMC": {"name": "SYN Imphal Municipal Corporation", "tier": "local", "state": "MN"},
    "SYN-LID-TR-RD": {"name": "SYN Rural Development Department, Tripura", "tier": "state", "state": "TR"},
    "SYN-LID-CPWD": {"name": "SYN Central Public Works Department", "tier": "central", "state": None},
    "SYN-LID-NHIDCL": {"name": "SYN National Highways Infrastructure Corporation", "tier": "central", "state": None},
}


def buyer_listings(central_local=False):
    """B28.23 Local and central listings with legal IDs; `central_local` adds a Manipur listing for a central buyer."""
    rows = [{"id": "L-MN-1", "channel": "local", "state": "MN", "legal_id": "SYN-LID-MN-PWD"},
            {"id": "L-MN-2", "channel": "local", "state": "MN", "legal_id": "SYN-LID-MN-IMC"},
            {"id": "L-TR-1", "channel": "local", "state": "TR", "legal_id": "SYN-LID-TR-RD"},
            {"id": "C-1", "channel": "central", "state": None, "legal_id": "SYN-LID-CPWD"},
            {"id": "C-2", "channel": "central", "state": None, "legal_id": "SYN-LID-NHIDCL"}]
    if central_local:
        rows.append({"id": "L-MN-3", "channel": "local", "state": "MN", "legal_id": "SYN-LID-CPWD"})
    return deepcopy(rows)


def authority_registers(switch=False):
    """B28.24 Medium and access per authority; `switch` moves the Ukhrul council from paper to a restricted digital register."""
    return deepcopy([
        {"authority": "SYN-MN-ADC-UKHRUL", "medium": "digital" if switch else "paper",
         "access": "restricted" if switch else "office-inspection"},
        {"authority": "SYN-MZ-VC-REIEK", "medium": "digital", "access": "restricted"},
        {"authority": "SYN-NL-VC-KHONOMA", "medium": "paper", "access": "office-inspection"},
        {"authority": "SYN-TR-ULB-AGT", "medium": "digital", "access": "open"}])


GAP_ISSUERS = ["SYN-MN-PWD", "SYN-MZ-PWD-AWD", "SYN-NL-PWD", "SYN-TR-PWD"]


def gap_evidence(drop_mn_cancellation=False):
    """B28.25 Sampled evidence per issuer and event type; `drop_mn_cancellation` removes only Manipur's cancellation."""
    rows = [{"issuer": "SYN-MN-PWD", "event": "invitation", "sample": "S-MN-I1"},
            {"issuer": "SYN-MN-PWD", "event": "amendment", "sample": "S-MN-A1"},
            {"issuer": "SYN-MN-PWD", "event": "cancellation", "sample": "S-MN-C1"},
            {"issuer": "SYN-MZ-PWD-AWD", "event": "invitation", "sample": "S-MZ-I1"},
            {"issuer": "SYN-MZ-PWD-AWD", "event": "amendment", "sample": "S-MZ-A1"},
            {"issuer": "SYN-NL-PWD", "event": "invitation", "sample": "S-NL-I1"},
            {"issuer": "SYN-TR-PWD", "event": "invitation", "sample": "S-TR-I1"},
            {"issuer": "SYN-TR-PWD", "event": "amendment", "sample": "S-TR-A1"},
            {"issuer": "SYN-TR-PWD", "event": "cancellation", "sample": "S-TR-C1"}]
    return deepcopy([r for r in rows if not (drop_mn_cancellation and r["sample"] == "S-MN-C1")])


def master_list(twice_for_missing=False, unlisted=False):
    """B28-5 The 36-row master list; `twice_for_missing` lists Puducherry twice in Ladakh's place."""
    rows = [{"type": "State", "name": n} for _, n in sorted(STATE_CODES.items())]
    uts = [n for _, n in sorted(UT_CODES.items())]
    if twice_for_missing:
        uts = ["Puducherry" if n == "Ladakh" else n for n in uts]
    rows += [{"type": "UT", "name": n} for n in uts]
    if unlisted:
        rows.append({"type": "UT", "name": "SYN Unlisted Territory"})
    return rows


# ================================================================ exit
EXIT_AT = "2026-11-20T00:00:00Z"
_EXIT_ROUTES = {
    ("MN", "directory"): (MN_STATE, "/directory/", "departments", "SYN MN state portal owner"),
    ("MN", "local"): (MN_DISTRICT, "/bishnupur/", "civic", "SYN MN district board owner"),
    ("MZ", "directory"): ("https://mz-tenders.invalid", "/directory/", "offices", "SYN MZ state portal owner"),
    ("MZ", "local"): (MZ_DEPT, "/pwd/", "notices", "SYN MZ department board owner"),
    ("NL", "directory"): ("https://nl-tenders.invalid", "/directory/", "boards", "SYN NL state portal owner"),
    ("NL", "local"): (NL_UDD, "/notices/", "index", "SYN NL urban board owner"),
    ("TR", "directory"): (TR_PORTAL, "/directory/", "offices", "SYN TR state portal owner"),
    ("TR", "local"): (TR_DISTRICT, "/dhalai/", "notices", "SYN TR district board owner"),
}


def exit_routes():
    """B28-exit One state directory and one local channel route per state."""
    return [{"state": state, "kind": kind,
             "resource": {"id": "route-%s-%s" % (state.lower(), kind), "url": origin + path + leaf, "owner": owner,
                          "class": "listing", "public": True}}
            for (state, kind), (origin, path, leaf, owner) in sorted(_EXIT_ROUTES.items())]


def exit_terms(withdraw=()):
    """B28-exit Dated synthetic terms per origin allowing link and metadata on each listed path."""
    snaps = {}
    for (state, kind), (origin, path, _, owner) in sorted(_EXIT_ROUTES.items()):
        snap = snaps.setdefault(origin, {"id": "terms-%s-%s" % (state.lower(), kind), "origin": origin,
                                         "url": origin + "/terms", "observed_at": "2026-10-01T00:00:00Z",
                                         "evidence": "synthetic terms page", "rules": []})
        for action in ("link", "metadata"):
            rule = {"id": "%s-%s-%s" % (state.lower(), kind, action), "action": action, "path": path, "owner": owner,
                    "class": "listing", "effect": "allow", "start": "2026-10-01T00:00:00Z",
                    "end": "2027-04-01T00:00:00Z"}
            if (state, kind, action) in withdraw:
                rule["withdrawn_at"] = "2026-11-15T00:00:00Z"
            snap["rules"].append(rule)
    return [snaps[o] for o in sorted(snaps)]


def exit_fixture(withdraw=(), twice_for_missing=False, unlisted=False):
    """B28-exit Everything the offline exit needs, built from the group fixtures."""
    return {"routes": exit_routes(), "terms": exit_terms(withdraw), "at": EXIT_AT,
            "mn": {"routes": mn_routes("unavailable"), "records": mn_department_records(), "window": WINDOW["id"],
                   "civic": mn_civic_notices(), "municipalities": dict(MN_MUNICIPALITIES), "checks": mn_checks()},
            "mz": {"notices": mz_notices(circular=True)},
            "nl": {"boards": nl_boards(scans=True), "scans": nl_scans(obscure=True)},
            "tr": {"notice": tr_department_notice(), "summary": tr_search_summary(), "observed_at": TR_AT},
            "master": master_list(twice_for_missing, unlisted), "states_ref": state_reference(),
            "uts_ref": ut_reference()}
