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
