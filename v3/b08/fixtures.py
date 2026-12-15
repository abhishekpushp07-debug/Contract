"""B08 synthetic fixtures modelled on the phase spec's examples; nothing here was observed on a live source."""
from copy import deepcopy

SYNTHETIC = True
ETENDERS = "https://etenders.invalid"

# ---------------------------------------------------------------- group 1: road authority map
AGENCIES = {"AG-NHIDCL": "National Highways and Infrastructure Development Corporation (synthetic row)",
            "AG-NHAI": "National Highways Authority of India (synthetic row)"}
MORTH_OFFICES = {"MORTH-HQ": "Ministry headquarters (synthetic row)",
                 "MORTH-RO-GHY": "Ministry regional office, Guwahati (synthetic row)"}
DELEGATIONS = [{"office": "MORTH-RO-GHY", "agency": "AG-NHIDCL", "from": "2025-04-01", "to": None,
                "citation": "synthetic delegation order D-14/2025 para 2"}]


def morth_notices(ministry_board_only=False):
    """B08.01 Three synthetic notices; the change lists the agency-signed contract only on the ministry board."""
    return [{"id": "N-01", "road": "NH-702", "signed_by": "AG-NHIDCL", "date": "2026-10-05",
             "clause": "synthetic agreement clause 1.1 names NHIDCL as the Authority",
             "board": "board:MoRTH" if ministry_board_only else "board:NHIDCL"},
            {"id": "N-02", "road": "NH-48", "signed_by": "MORTH-HQ", "date": "2026-10-07",
             "clause": "synthetic consultancy RFP clause 1.2", "board": "board:MoRTH"},
            {"id": "N-03", "road": "NH-27", "signed_by": None, "date": "2026-10-09",
             "clause": None, "board": "board:MoRTH"}]


NHAI_OFFICES = {"NHAI-HQ": {"kind": "HQ", "parent": None}, "NHAI-RO-LKO": {"kind": "RO", "parent": "NHAI-HQ"},
                "NHAI-PIU-AGR": {"kind": "PIU", "parent": "NHAI-RO-LKO"},
                "NHAI-PIU-KNP": {"kind": "PIU", "parent": "NHAI-RO-LKO"}}
CORRIDOR = "COR-NH19-AE"
ROLE_DATES = ["2025-01-15", "2026-01-15"]


def corridor_links(switch=False):
    """B08.02 Dated corridor roles; `switch` hands the concession from CONC-A to CONC-B on 1 July 2025."""
    links = [{"corridor": CORRIDOR, "party": "NHAI-PIU-AGR", "role": "project-office", "from": "2023-01-01",
              "to": None, "citation": "synthetic PIU roster row 4"},
             {"corridor": CORRIDOR, "party": "SUB-IHMCL", "role": "subsidiary", "from": "2024-04-01", "to": None,
              "citation": "synthetic fee-plaza assignment letter"},
             {"corridor": CORRIDOR, "party": "CONC-A", "role": "concessionaire", "from": "2023-01-01",
              "to": "2025-06-30" if switch else None, "citation": "synthetic concession agreement CA-1"},
             {"corridor": "COR-NH27-KJ", "party": "NHAI-PIU-KNP", "role": "project-office", "from": "2022-05-01",
              "to": None, "citation": "synthetic PIU roster row 7"}]
    if switch:
        links.append({"corridor": CORRIDOR, "party": "CONC-B", "role": "concessionaire", "from": "2025-07-01",
                      "to": None, "citation": "synthetic substitution agreement SA-1"})
    return links


LISTING_PAGE = "synthetic shared portal listing page, organisation filter"


def portal_routes(drop_nhidcl_correction_filter=False):
    """B08.03 One shared portal carries NHIDCL and NHAI routes; the change unfilters NHIDCL corrections."""
    rows = []
    for agency in ("NHIDCL", "NHAI"):
        for event in ("invitation", "corrigendum", "result"):
            rows.append({"id": "r-%s-%s" % (agency.lower(), event[:3]), "portal": ETENDERS, "event": event,
                         "org_filter": agency, "reachable": True, "listing_citation": LISTING_PAGE})
    if drop_nhidcl_correction_filter:
        rows[1] = dict(rows[1], org_filter=None)
    return rows


AMENDMENT_RULES = {"NHIDCL": {"route": "r-nhidcl-cor", "citation": "synthetic NHIDCL NIT clause 5.3 (corrigenda)"},
                   "NHAI": {"route": "r-nhai-cor", "citation": "synthetic NHAI RFP clause 2.4 (addenda)"}}

PWD_PARTY = "Executive Engineer, Road Division-2, Public Works Department, State A"
PWD_BUYERS = {PWD_PARTY: "PWD-STA-RD2",
              "Executive Engineer, Road Division-5, Public Works Department, State A": "PWD-STA-RD5"}


def pwd_nits(road="SH-12", party=PWD_PARTY):
    """B08.04 Two synthetic PWD NITs; the change re-designates only the first road."""
    first = "Name of work: strengthening, km 10.000 to km 24.000\nRoad No.: %s\n" % road
    if party:
        first += "Contracting party: %s\n" % party
    return [{"id": "PWD-NIT-17", "text": first},
            {"id": "PWD-NIT-18", "text": "Name of work: drain repairs\nRoad No.: MDR-41\nContracting party: "
                                          "Executive Engineer, Road Division-5, Public Works Department, State A\n"}]


BID_NOTICES = [{"id": "AN-III", "issuer": "NHAI-PIU-AGR", "package": "Package-III", "road": "NH-19",
                "scope": "six-laning km 120.000 to km 150.000"},
               {"id": "AN-II", "issuer": "NHAI-PIU-AGR", "package": "Package-II", "road": "NH-19",
                "scope": "six-laning km 90.000 to km 120.000"}]


def bid_target(package="Package-III"):
    """B08.05 The detail record behind the authority's bid link; `package` IV is the neighbouring stretch."""
    rows = {"Package-III": ("900301", "six-laning km 120.000 to km 150.000"),
            "Package-IV": ("900302", "six-laning km 150.000 to km 180.000")}
    number, scope = rows[package]
    return {"kind": "detail", "url": ETENDERS + "/detail/" + number, "tender_id": "2026_NHAI_%s_1" % number,
            "issuer": "NHAI-PIU-AGR", "package": package, "road": "NH-19", "scope": scope}


HOMEPAGE = {"kind": "homepage", "url": ETENDERS + "/"}
PORTAL_ROW = {"id": "PR-44", "road": "NH-44", "title": "NH-44 widening (synthetic portal row, no signature)"}

# ---------------------------------------------------------------- group 2: NHAI invitations
IHMCL = "https://ihmcl.invalid"
NHAI_SIGN = "Project Director, PIU Agra, National Highways Authority of India"
IHMCL_SIGN = "General Manager (Tolling), Indian Highways Management Company Limited"
EDITION = {"legal_buyers": [{"id": "LEGAL-NHAI", "name": "National Highways Authority of India",
                             "evidence": "synthetic statute citation"},
                            {"id": "LEGAL-IHMCL", "name": "Indian Highways Management Company Limited",
                             "evidence": "synthetic company registration row"}],
           "offices": [{"id": "NHAI-PIU-AGR", "name": "PIU Agra", "buyer_id": "LEGAL-NHAI",
                        "evidence": "synthetic PIU roster row 4"},
                       {"id": "IHMCL-HO", "name": "IHMCL head office", "buyer_id": "LEGAL-IHMCL",
                        "evidence": "synthetic IHMCL contact page row"}]}
SIGNATURES = {NHAI_SIGN: "NHAI-PIU-AGR", IHMCL_SIGN: "IHMCL-HO"}


def issuer_nits(ihmcl_prefix=None, ihmcl_signed=True):
    """B08.06 A direct NHAI NIT and an IHMCL package; the change gives IHMCL the NHAI prefix and drops its signature."""
    return [{"id": "NIT-NHAI-1", "portal_id": "2026_NHAI_900301_1", "signature": NHAI_SIGN, "source": "etenders"},
            {"id": "NIT-IHMCL-1", "portal_id": ihmcl_prefix or "IHMCL/TOLL/2026/41",
             "signature": IHMCL_SIGN if ihmcl_signed else None, "source": "ihmcl-board"}]


def chainage_text(start="0+000", end="10+000", length="10.0"):
    """B08.07 Two synthetic sections; the change moves section 1 to start at km 42 with the same 10 km length."""
    return ("Section 1: from Km %s to Km %s (length %s km); Section 2: from Km 52+000 to Km 61+500 (length 9.5 km)"
            % (start, end, length))


DDE_SPANS = [{"id": "DDE-S1", "from_km": "0.000", "to_km": "31.600", "citation": "synthetic span schedule row 1"},
             {"id": "DDE-S2", "from_km": "31.600", "to_km": "149.600", "citation": "synthetic span schedule row 2"},
             {"id": "DDE-S3", "from_km": "149.600", "to_km": "189.600", "citation": "synthetic span schedule row 3"}]
CORRIDORS = {"DDE": {"name": "Delhi-Dehradun corridor (synthetic spans)", "spans": DDE_SPANS},
             "JK": {"name": "Jammu and Kashmir packages (synthetic)", "spans": []}}


def corridor_notices(same_title=False):
    """B08.08 Delhi-Dehradun span notices and two JK packages; the change gives JK-01 and JK-02 one title and date."""
    jk2 = ("Tunnel approach works, package JK-01 (synthetic)", "2026-12-20") if same_title else \
        ("Viaduct works, package JK-02 (synthetic)", "2026-12-22")
    return [{"id": "DDE-N1", "corridor": "DDE", "package": "DDE-01", "title": "Elevated section (synthetic)",
             "opening": "2026-11-30", "span": "DDE-S1"},
            {"id": "DDE-N2", "corridor": "DDE", "package": "DDE-02", "title": "Greenfield section (synthetic)",
             "opening": "2026-11-30", "span": "DDE-S2"},
            {"id": "JK-N1", "corridor": "JK", "package": "JK-01",
             "title": "Tunnel approach works, package JK-01 (synthetic)", "opening": "2026-12-20"},
            {"id": "JK-N2", "corridor": "JK", "package": "JK-02", "title": jk2[0], "opening": jk2[1]}]


def road_contracts(add_operations=False):
    """B08.09 A HAM road and an EPC road; the change adds an operations-only call on the HAM road."""
    rows = [{"id": "C-R1-2019", "road": "R1", "year": 2019,
             "payment": "40% of bid project cost paid during construction; balance as semi-annual annuities",
             "responsibility": "design, construct, operate and maintain the highway"},
            {"id": "C-R2-2021", "road": "R2", "year": 2021,
             "payment": "fixed lump-sum contract price in stage payments",
             "responsibility": "design and construction with defect liability"}]
    if add_operations:
        rows.append({"id": "C-R1-2026", "road": "R1", "year": 2026, "payment": "fixed monthly fee for services",
                     "responsibility": "operation and maintenance of the completed highway"})
    return rows


CLAUSE = "6.7(b)"
CHANNELS = {"IHMCL website": "ihmcl.invalid", "eTenders portal": "etenders.invalid"}
DL05_RFP = {"package": "DL-05", "issuer": "LEGAL-IHMCL", "clause": CLAUSE, "clauses": {
    CLAUSE: "Synthetic wording. Any amendment or addendum to this RFP shall be published only on the IHMCL website. "
            "Bids shall be submitted online on the eTenders portal only.",
    "6.8": "Synthetic wording. Bid validity is 120 days."}}


def dl05_postings(ihmcl_change=False):
    """B08.10 Saved channel postings for DL-05; the change posts a clause change on IHMCL only."""
    rows = [{"id": "L-DL05", "host": "etenders.invalid", "package": "DL-05", "kind": "listing", "date": "2026-11-04",
             "digest": "listing-dl05-v1"},
            {"id": "L-DL06", "host": "etenders.invalid", "package": "DL-06", "kind": "listing", "date": "2026-11-04",
             "digest": "listing-dl06-v1"}]
    if ihmcl_change:
        rows.append({"id": "ADD-1", "host": "ihmcl.invalid", "package": "DL-05", "kind": "amendment",
                     "date": "2026-11-18", "digest": "addendum-1"})
    return rows


def separation_nits():
    """B08-2 Two records that share the NHAI portal code: a direct NHAI NIT and the IHMCL DL-05 package."""
    return [{"id": "NIT-NHAI-1", "portal_id": "2026_NHAI_900301_1", "signature": NHAI_SIGN, "source": "etenders"},
            {"id": "NIT-DL05", "portal_id": "2026_NHAI_900411_1", "signature": IHMCL_SIGN, "source": "etenders"}]

# ---------------------------------------------------------------- group 3: cross-state projects
def dde_project(office_state="Uttar Pradesh"):
    """B08.11 Three corridor stretches; the change moves the project office outside every documented work state."""
    address = {"Uttar Pradesh": "synthetic project office, Meerut",
               "Haryana": "synthetic project office, Gurugram"}[office_state]
    return {"id": "DDE", "office": {"address": address, "state": office_state}, "stretches": [
        {"id": "DDE-S1", "schedule_states": ["Delhi", "Uttar Pradesh"], "citation": "synthetic route schedule row 1",
         "endpoints": []},
        {"id": "DDE-S2", "schedule_states": ["Uttar Pradesh"], "citation": "synthetic route schedule row 2",
         "endpoints": [{"name": "uncited roadside marker", "state": "Haryana", "citation": None}]},
        {"id": "DDE-S3", "schedule_states": [], "citation": None, "endpoints": [
            {"name": "corridor end point A", "state": "Uttar Pradesh", "citation": "synthetic endpoint table row 5"},
            {"name": "corridor end point B", "state": "Uttarakhand", "citation": "synthetic endpoint table row 6"}]}]}


JK_ORIGIN = "https://nhai.invalid"
JK_INVITATION = {"origin": JK_ORIGIN, "reference": "NHAI/JK/2026/07 (synthetic)", "issued_on": "2026-11-01",
                 "packages": [{"code": "JK-01", "deadline": "2026-12-01T15:00", "citation": "synthetic NIT row 1"},
                              {"code": "JK-02", "deadline": "2026-12-01T15:00", "citation": "synthetic NIT row 2"}]}
JK_COR1 = {"id": "COR-1", "issued_on": "2026-11-10",
           "text": "Corrigendum 1 (synthetic): bid due date for Package JK-01 extended to 08.12.2026 15:00 hrs."}
JK_COR2 = {"id": "COR-2", "issued_on": "2026-11-14",
           "text": "Corrigendum 2 (synthetic): bid due date for Package JK-02 extended to 11.12.2026 15:00 hrs."}


def jk_delivery():
    """B08.12 A synthetic listing delivery on a reserved host, shaped for the identity and lots readers."""
    from base64 import b64encode
    from sources.onboarding import evaluate
    url = JK_ORIGIN + "/jk/list"
    scope = {"buyer": "nhai", "source_id": "nhai-board", "tenant": "jk", "selector": "jk", "url": url}
    profile = dict(scope, evidence={"kind": "official", "observed_at": "2026-11-02T10:00:00Z",
                                    "source": "synthetic directory row"})
    ident = evaluate({"candidates": [dict(scope, display_name="NHAI JK packages")], "links": [profile]})
    values = {"title": "JK packages (synthetic)", "reference": JK_INVITATION["reference"]}
    body = "\n".join("%s = %s" % kv for kv in values.items()).encode("utf-8")
    clock = "2026-11-03T11:00:00Z"
    observation = {"sequence": 1, "source_key": ident["profiles"][0]["source_key"], "url": url, "observed_at": clock,
                   "fetched_at": clock, "processed_at": clock, "parser_version": "b08-1",
                   "normalization_version": "b08-1", "body_b64": b64encode(body).decode(),
                   "fields": [{"name": k, "raw": v, "kind": "text"} for k, v in values.items()]}
    return {"profile": profile, "record": "jk-1", "kind": "listing", "envelope": "fetch-1", "observation": observation}


def jk_binding(delivery):
    from lots import scope
    return scope(delivery)


def highway_notices(security="₹ 2.50 crore"):
    """B08.13 A fee-and-security-only notice and a sibling quoting its project cost; the change inflates the security."""
    return [{"id": "HW-1", "rows": [["Cost of RFP document", "₹ 25,000"], ["Bid Security", security]]},
            {"id": "HW-2", "rows": [["Estimated Project Cost", "₹ 1,250 crore"], ["Cost of RFP document", "₹ 50,000"],
                                    ["Bid Security", "₹ 12.50 crore"], ["Period of concession", "15 years"]]}]


ANNULLED = "2025_NHAI_244273_1"
ARCHIVE = [{"tender_id": ANNULLED, "date": "2025-07-10", "kind": "published", "citation": "synthetic archive row 1"},
           {"tender_id": ANNULLED, "date": "2025-07-24", "kind": "clarification", "citation": "synthetic archive row 2"},
           {"tender_id": ANNULLED, "date": "2025-07-31", "kind": "clause-revision", "citation": "synthetic archive row 3"},
           {"tender_id": ANNULLED, "date": "2025-08-13", "kind": "close", "citation": "synthetic archive row 4"},
           {"tender_id": ANNULLED, "date": "2025-08-20", "kind": "annulment", "citation": "synthetic archive row 5"},
           {"tender_id": "2025_NHAI_900512_1", "date": "2025-07-15", "kind": "published",
            "citation": "synthetic archive row 6"},
           {"tender_id": "2025_NHAI_900512_1", "date": "2025-08-14", "kind": "close",
            "citation": "synthetic archive row 7"},
           {"tender_id": "2025_NHAI_900512_1", "date": "2025-09-05", "kind": "award", "citation": "synthetic archive row 8"}]

CHANGED = "2026_NHAI_295749_1"
PORTAL_RECORD = {"tender_id": CHANGED, "package": "Package 1 (synthetic)", "submission_end": "2026-12-10T17:00+05:30",
                 "source": "portal listing (synthetic replica)", "observed_at": "2026-11-25"}
CORRIGENDUM_1 = {"tender_id": CHANGED, "package": "Package 1 (synthetic)", "issuer": "LEGAL-IHMCL",
                 "title": "IHMCL Corrigendum 1 (synthetic replica)", "issued_on": "2026-12-04",
                 "before": "2026-12-10T17:00+05:30", "after": "2026-12-17T17:00+05:30"}


def portal_copies(replay_original=False):
    """B08.15 Portal listings seen after the record; the change replays the original 10 December listing."""
    rows = [{"observed_at": "2026-11-28", "submission_end": "2026-12-10T17:00+05:30"}]
    if replay_original:
        rows.append({"observed_at": "2026-12-06", "submission_end": "2026-12-10T17:00+05:30"})
    return rows

# ---------------------------------------------------------------- group 4: air and water transport
AIR_REGISTRY = {"LEGAL-AAI": "Airports Authority of India (synthetic row)",
                "LEGAL-OPX": "Airport operator X, a concession company (synthetic row)"}


def airport_boards(operator_runway=False):
    """B08.16 Two dated boards; the change posts a runway job similar to AAI's on the operator board alone."""
    opx = [{"ref": "OPX/2026/07", "title": "Terminal HVAC upkeep (synthetic)", "date": "2026-11-03"}]
    if operator_runway:
        opx.append({"ref": "OPX/2026/11", "title": "Recarpeting of runway 09/27 (synthetic)", "date": "2026-11-20"})
    return [{"id": "board-aai", "issuer": "LEGAL-AAI", "host": "aai.invalid", "records": [
                {"ref": "AAI/ENGG/2026/31", "title": "Recarpeting of runway 09/27 at airport Y (synthetic)",
                 "date": "2026-11-12"},
                {"ref": "AAI/ENGG/2026/35", "title": "Perimeter road repairs (synthetic)", "date": "2026-11-15"}]},
            {"id": "board-opx", "issuer": "LEGAL-OPX", "host": "opx-airport.invalid", "records": opx}]


AAI = "https://aai.invalid"
AT = "2026-12-10T10:00:00Z"
AIR_TERMS = {"snapshots": [{"id": "aai-terms-1", "origin": AAI, "url": AAI + "/terms", "observed_at": "2026-11-01T09:00:00Z",
                            "evidence": "synthetic AAI terms page", "rules": [
                                {"id": "r-extract", "action": "extract", "path": "/tenders/", "owner": "AAI",
                                 "class": "notice", "effect": "allow", "start": "2026-11-01T09:00:00Z",
                                 "end": "2027-11-01T00:00:00Z"}]}]}


def airport_notices(district=True):
    """B08.17 Darbhanga and a sibling airport notice; the change leaves only the airport name in the schedule."""
    darbhanga = {"field": "Location", "value": "Darbhanga Airport", "citation": "synthetic schedule p2 row 1"}
    if district:
        darbhanga.update(district="Darbhanga", state="Bihar")
    return [{"tender_id": "2026_AAI_270815_1", "url": AAI + "/tenders/270815", "owner": "AAI",
             "work_description": "Synthetic replica: apron strengthening and allied works at Darbhanga Airport",
             "schedule": [darbhanga]},
            {"tender_id": "2026_AAI_900877_1", "url": AAI + "/tenders/900877", "owner": "AAI",
             "work_description": "Synthetic: terminal roof repairs at Kappa Airport",
             "schedule": [{"field": "Location", "value": "Kappa Airport", "district": "Lambda",
                           "state": "State B", "citation": "synthetic schedule p3 row 2"}]}]


PORT_DIRECTORY = {"edition": "2026-10-01", "citation": "synthetic major port authority directory", "rows": [
    {"port_code": "PRT-A", "authority": "PA-ALPHA", "signatory": "Chief Engineer, Alpha Port Authority"},
    {"port_code": "PRT-B", "authority": "PA-BETA", "signatory": "Chief Engineer, Beta Port Authority"}]}
PORT_HOST = "ports-platform.invalid"


def port_records(same_title=False):
    """B08.18 Shared-platform port invitations; the change gives the two ports identical tender titles."""
    alpha = "Maintenance dredging of approach channel (synthetic)"
    return [{"id": "PP-1", "host": PORT_HOST, "title": alpha, "port_code": "PRT-A",
             "signatory": "Chief Engineer, Alpha Port Authority", "date": "2026-11-05"},
            {"id": "PP-2", "host": PORT_HOST, "title": alpha if same_title else "Repair of berth fenders (synthetic)",
             "port_code": "PRT-B", "signatory": "Chief Engineer, Beta Port Authority", "date": "2026-11-06"},
            {"id": "PP-3", "host": PORT_HOST, "title": "Navigation buoys (synthetic)", "port_code": "PRT-B",
             "signatory": "Chief Engineer, Alpha Port Authority", "date": "2026-11-07"}]


WATER_AUTHORITIES = {"Inland Waterways Authority of India": "LEGAL-IWAI"}


def waterway_notices(reach="Barh to Mokama"):
    """B08.19 Two maintenance notices; the change moves the first reach upstream with the same issuing office."""
    first = ("Issued by: Regional Office Patna, Inland Waterways Authority of India\n"
             "Scope: maintenance dredging on NW-1 (synthetic)\n")
    if reach:
        first += "Schedule: Reach from %s.\n" % reach
    return [{"id": "IW-1", "text": first},
            {"id": "IW-2", "text": "Issued by: Regional Office Guwahati, Inland Waterways Authority of India\n"
                                   "Scope: channel marking on NW-2 (synthetic)\nSchedule: Reach from Dhubri to Jogighopa.\n"}]


def vessel_records(same_ship=False):
    """B08.20 A charter and a quay repair; the change makes both reference the same ship."""
    dawn = {"name": "MV Synthetic Star", "imo": "IMO 9000001"} if same_ship else \
        {"name": "MV Synthetic Dawn", "imo": "IMO 9000002"}
    return [{"id": "SH-1", "issuer": "SHIPCO-A", "ref": "SCA/CHT/2026/04",
             "scope": "time charter of an offshore supply vessel for 12 months (synthetic)",
             "vessel": {"name": "MV Synthetic Star", "imo": "IMO 9000001"}},
            {"id": "PT-1", "issuer": "PA-ALPHA", "ref": "PAA/ENG/2026/19",
             "scope": "repair of quay wall at berth 4 after a berthing incident (synthetic)", "vessel": dawn}]


# ---------------------------------------------------------------- group 5: urban and other infrastructure
METRO_EDITION = {"legal_buyers": [{"id": "LEGAL-MRC-A", "name": "Metro Rail Corporation A (synthetic)",
                                   "evidence": "synthetic company registration row"},
                                  {"id": "LEGAL-RTC-B", "name": "Rapid Transit Corporation B (synthetic)",
                                   "evidence": "synthetic company registration row"}],
                 "offices": [{"id": "MRC-A-CPM", "name": "Chief Project Manager, MRC-A", "buyer_id": "LEGAL-MRC-A",
                              "evidence": "synthetic office list"},
                             {"id": "RTC-B-GM", "name": "General Manager Contracts, RTC-B", "buyer_id": "LEGAL-RTC-B",
                              "evidence": "synthetic office list"}]}
METRO_SIGNATURES = {"For and on behalf of Metro Rail Corporation A (synthetic), Chief Project Manager": "MRC-A-CPM",
                    "For and on behalf of Rapid Transit Corporation B (synthetic), General Manager": "RTC-B-GM"}


def metro_rfps(central_lender=False):
    """B08.21 A co-funded metro package and a sibling rapid-transit package; the change swaps one funding body."""
    lender = "Government of India (central subordinate debt, synthetic)" if central_lender else "Lender X (synthetic)"
    return [{"id": "MRC-A-UG03", "package": "UG-03 (synthetic)",
             "signature": "For and on behalf of Metro Rail Corporation A (synthetic), Chief Project Manager",
             "financing": [{"body": "Government of India", "role": "equity", "share": "20%"},
                           {"body": "State A Government", "role": "equity", "share": "20%"},
                           {"body": lender, "role": "loan", "share": "60%"}]},
            {"id": "RTC-B-P2", "package": "P2 (synthetic)",
             "signature": "For and on behalf of Rapid Transit Corporation B (synthetic), General Manager",
             "financing": [{"body": "State B Government", "role": "equity", "share": "100%"}]}]


WAREHOUSE_REGISTRY = {"Public Warehousing Corporation A (synthetic)": "LEGAL-PWC-A"}


def handling_versions(replace_operator=False):
    """B08.22 A handling schedule; the change issues a later version naming a different operator."""
    base = ("Procuring entity: Public Warehousing Corporation A (synthetic)\nDepot: Depot 7, Town P (synthetic)\n"
            "Handling and transport contractor: %s\n")
    rows = [{"id": "HS-1", "schedule": base % "Operator X Logistics (synthetic), from 01.04.2026"}]
    if replace_operator:
        rows.append({"id": "HS-2", "schedule": base % "Operator Y Freight (synthetic), from 01.10.2026"})
    return rows


FIRST_EXAMPLE = {"issuer": "LEGAL-NHAI", "reference": "2026_NHAI_900301_1",
                 "body_sha256": "1f" * 32}
ISSUER_HOSTS = {"LEGAL-NHAI": ["nhai.invalid", "etenders.invalid"], "LEGAL-AAI": ["aai.invalid"]}


def second_example(mirror=False):
    """B08.23 A second transport issuer's own invitation; the change substitutes a rebranded mirror of the first."""
    if mirror:
        return {"issuer": "LEGAL-TTH", "brand": "Transport Tenders Hub (synthetic mirror)",
                "notice_date": "2026-11-12", "reference": "2026_NHAI_900301_1", "issuing_clause": "copied clause",
                "url": "https://transport-hub.invalid/t/900301", "body_sha256": "1f" * 32}
    return {"issuer": "LEGAL-AAI", "brand": "AAI", "notice_date": "2026-11-12", "reference": "2026_AAI_270815_1",
            "issuing_clause": "synthetic NIT clause 1: the Authority invites e-bids",
            "url": AAI + "/tenders/270815", "body_sha256": "2e" * 32}


QUAL = "Synthetic wording. The bidder shall have completed one similar work of at least 50% of the estimate."


def agency_revisions(clause_change=False):
    """B08.24 Agency board revisions for IHMCL DL-05 and an NHAI package; the change alters a qualification clause."""
    ihmcl = {"4.1": QUAL, "6.7(b)": DL05_RFP["clauses"][CLAUSE]}
    rows = [{"agency": "IHMCL", "package": "DL-05", "rev": "RFP", "date": "2026-11-01", "deadline": "2026-12-01T15:00",
             "clauses": ihmcl},
            {"agency": "IHMCL", "package": "DL-05", "rev": "Addendum 1", "date": "2026-11-12",
             "deadline": "2026-12-08T15:00", "clauses": ihmcl},
            {"agency": "NHAI", "package": "AN-III", "rev": "NIT", "date": "2026-11-02", "deadline": "2026-12-03T11:00",
             "clauses": {"3.2": "Synthetic wording. Joint ventures of up to three members are allowed."}},
            {"agency": "NHAI", "package": "AN-III", "rev": "Corrigendum 1", "date": "2026-11-16",
             "deadline": "2026-12-10T11:00",
             "clauses": {"3.2": "Synthetic wording. Joint ventures of up to three members are allowed."}}]
    if clause_change:
        rows.append({"agency": "IHMCL", "package": "DL-05", "rev": "Addendum 2", "date": "2026-11-20",
                     "deadline": "2026-12-08T15:00",
                     "clauses": dict(ihmcl, **{"4.1": QUAL.replace("50%", "40%")})})
    return rows


PORTAL_REVISIONS = [{"package": "DL-05", "date": "2026-11-13", "deadline": "2026-12-08T15:00"},
                    {"package": "AN-III", "date": "2026-11-17", "deadline": "2026-12-10T11:00"}]


def unit_roster():
    """B08.25 A dated regional unit roster with corridor and package IDs (synthetic)."""
    return {"edition": "2026-11-01", "citation": "synthetic NHAI unit roster", "units": [
        {"id": "NHAI-RO-LKO", "kind": "RO", "region": "NHAI-RO-LKO", "corridors": [], "packages": []},
        {"id": "NHAI-PIU-AGR", "kind": "PIU", "region": "NHAI-RO-LKO", "corridors": ["COR-NH19-AE"],
         "packages": ["Package-II", "Package-III"]},
        {"id": "NHAI-PIU-KNP", "kind": "PIU", "region": "NHAI-RO-LKO", "corridors": ["COR-NH27-KJ"],
         "packages": ["Package-K1"]},
        {"id": "NHAI-RO-JMU", "kind": "RO", "region": "NHAI-RO-JMU", "corridors": [], "packages": []},
        {"id": "NHAI-PIU-JMU", "kind": "PIU", "region": "NHAI-RO-JMU", "corridors": ["JK"],
         "packages": ["JK-01", "JK-02"]}]}


def unit_routes(drop_agra=False):
    """B08.25 Verified notice routes per unit; the change drops PIU Agra's last verified link but keeps its row."""
    rows = [{"unit": "NHAI-RO-LKO", "link": "https://nhai.invalid/ro-lko/notices", "verified_on": "2026-11-10"},
            {"unit": "NHAI-PIU-AGR", "link": "https://nhai.invalid/piu-agr/notices", "verified_on": "2026-11-10"},
            {"unit": "NHAI-PIU-KNP", "link": "https://nhai.invalid/piu-knp/notices", "verified_on": "2026-11-11"},
            {"unit": "NHAI-RO-JMU", "link": "https://nhai.invalid/ro-jmu/notices", "verified_on": "2026-11-12"}]
    if drop_agra:
        rows[1]["link"] = None  # the dated row stays; only its link is gone
    return rows


def clone(obj):
    return deepcopy(obj)
