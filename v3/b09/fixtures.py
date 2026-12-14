"""B09 synthetic fixtures modelled on the phase spec's examples; no value here was observed on a real portal."""
from copy import deepcopy

SYNTHETIC = True
AS_OF = "2026-12-10"
AT = "2026-12-10T10:00:00Z"

# ---------- group 1: enterprise ownership ----------
CIN_CIL = "L99999ZZ1973GOI000101"
CIN_NMDC = "L99999ZZ1958GOI000202"
CIN_NTPC = "L99999ZZ1975GOI000303"


def directories(spelling="Coal India Limited"):
    """B09.01 Two dated synthetic enterprise directories; the change respells one row but keeps its number."""
    return [{"source": "DIR-PE", "label": "synthetic public enterprise survey list", "edition": "2026-03-31",
             "rows": [{"name": "Coal India Limited", "cin": CIN_CIL}, {"name": "NMDC Limited", "cin": CIN_NMDC},
                      {"name": "Heavy Engineering Unit (synthetic, no number printed)", "cin": None}]},
            {"source": "DIR-REG", "label": "synthetic company register extract", "edition": "2026-05-15",
             "rows": [{"name": spelling, "cin": CIN_CIL}, {"name": "NTPC Limited", "cin": CIN_NTPC},
                      {"name": "Steel Unit (synthetic)", "cin": "U9999"}]}]


PARENT = {"id": "PSU-CIL", "route": {"page": "https://cil.invalid/tenders/", "status": "verified",
                                     "observed": "2026-12-01"}}


def ownership(joint_venture=False):
    """B09.02 Dated ownership rows; the variant appends a 50 percent venture that has no route record."""
    rows = [{"entity": "SUB-MCL", "parent": "PSU-CIL", "kind": "subsidiary", "share": "100",
             "record": "synthetic annual return 2025-26 schedule 4 row 2", "date": "2026-03-31"},
            {"entity": "SUB-NCL", "parent": "PSU-CIL", "kind": "subsidiary", "share": "100",
             "record": "synthetic annual return 2025-26 schedule 4 row 5", "date": "2026-03-31"}]
    if joint_venture:
        rows.append({"entity": "JV-CIL-NTPC", "parent": "PSU-CIL", "kind": "joint-venture", "share": "50",
                     "record": "synthetic annual return 2025-26 schedule 5 row 1", "date": "2026-03-31"})
    return rows


ROUTE_CHECKS = {"SUB-MCL": {"page": "https://mcl.invalid/tenders/", "status": "verified", "observed": "2026-12-02"},
                "SUB-NCL": {"page": "https://cil.invalid/tenders/", "status": "verified", "observed": "2026-12-02"}}


def enterprises(moved=False):
    """B09.03 A state company, a central company and an undisclosed one; the change lists the state company centrally."""
    state = ("https://central-eproc.invalid/", "central") if moved else ("https://state-eproc.invalid/", "state")
    return [{"id": "SPSU-MDC", "listed_on": state[0], "portal_scope": state[1]},
            {"id": "PSU-CIL", "listed_on": "https://central-eproc.invalid/", "portal_scope": "central"},
            {"id": "SPSU-POW", "listed_on": "https://central-eproc.invalid/", "portal_scope": "central"}]


DISCLOSURES = [
    {"enterprise": "SPSU-MDC", "controlling_government": "state:ST-A", "share": "100",
     "source": "synthetic state enterprise statement table 7", "date": "2025-07-01"},
    {"enterprise": "SPSU-MDC", "controlling_government": "state:ST-A", "share": "100",
     "source": "synthetic state enterprise statement table 7", "date": "2026-07-01"},
    {"enterprise": "PSU-CIL", "controlling_government": "central", "share": "63",
     "source": "synthetic shareholding disclosure Q2", "date": "2026-09-30"},
    {"enterprise": "SPSU-MDC", "controlling_government": "central", "share": "51",
     "source": "synthetic future disclosure after the as-of date", "date": "2027-01-15"}]


def invitations(same_officer=False):
    """B09.04 Three invitations from two plants of one steel buyer; the change gives both plants one officer name."""
    second = "Officer K (synthetic)" if same_officer else "Officer M (synthetic)"
    return [{"id": "INV-1", "company": "PSU-STL", "cover": "NIT SYN/MM/P1/2026/041 | Ordering office: Materials "
             "Management P1, Plant Code P-ONE, Office Code MM-P1-07 | Purchasing officer: Officer K (synthetic)"},
            {"id": "INV-2", "company": "PSU-STL", "cover": "NIT SYN/MM/P1/2026/044 | Ordering office: Materials "
             "Management P1, Plant Code P-ONE, Office Code MM-P1-07 | Purchasing officer: Officer K (synthetic)"},
            {"id": "INV-3", "company": "PSU-STL", "cover": "NIT SYN/MM/P2/2026/112 | Ordering office: Materials "
             "Management P2, Plant Code P-TWO, Office Code MM-P2-03 | Purchasing officer: " + second}]


UNITS = ["PSU-STL/MM-P1-07", "PSU-STL/MM-P2-03"]


def unit_pages(drop_correction=False):
    """B09.05 Separate dated invitation and correction pages per unit; the change removes one correction link."""
    pages = {"PSU-STL/MM-P1-07": {
                 "invitation": {"url": "https://stl.invalid/p1/tenders/", "permitted": True, "observed": "2026-12-04"},
                 "correction": {"url": "https://stl.invalid/p1/corrigenda/", "permitted": True,
                                "observed": "2026-12-04"}},
             "PSU-STL/MM-P2-03": {
                 "invitation": {"url": "https://stl.invalid/p2/tenders/", "permitted": True, "observed": "2026-12-05"},
                 "correction": {"url": "https://stl.invalid/p2/corrigenda/", "permitted": True,
                                "observed": "2026-12-05"}}}
    if drop_correction:
        del pages["PSU-STL/MM-P1-07"]["correction"]
    return pages


def group1_ownership():
    """B09-1 Ownership rows for the group view, the venture included."""
    return ownership(True)


def group1_checks(drop_mcl=False):
    checks = deepcopy(ROUTE_CHECKS)
    if drop_mcl:
        del checks["SUB-MCL"]
    return checks


def group1_invitations():
    rows = invitations()
    for r in rows:
        r["company"] = "SUB-MCL"
        r["cover"] = r["cover"].replace("P1", "A1").replace("P2", "A2").replace("P-ONE", "A-ONE").replace(
            "P-TWO", "A-TWO")
    return rows


def group1_pages(drop_correction=False):
    out = {}
    for unit, links in unit_pages(drop_correction).items():
        out[unit.replace("PSU-STL", "SUB-MCL").replace("P1", "A1").replace("P2", "A2")] = links
    return out


# ---------- group 2: mining and metals ----------
def _rule(rid, action, path, owner, start="2026-11-01T00:00:00Z", effect="allow"):
    return {"id": rid, "action": action, "path": path, "owner": owner, "class": "notice", "effect": effect,
            "start": start, "end": "2027-11-01T00:00:00Z"}


def _snapshot(sid, host, rules, observed="2026-11-01T00:00:00Z"):
    origin = "https://" + host
    return {"id": sid, "origin": origin, "url": origin + "/terms", "observed_at": observed,
            "evidence": "synthetic terms page", "rules": rules}


def group_register(omit=False):
    """B09.06 Synthetic Coal India group register; the change omits one subsidiary package (MCL lot 2)."""
    rows = [{"issuer": "MCL", "reference": "MCL / SYN / 2026 / 0012", "lot": "1"},
            {"issuer": "MCL", "reference": "MCL / SYN / 2026 / 0019", "lot": "1"},
            {"issuer": "MCL", "reference": "MCL / SYN / 2026 / 0019", "lot": "2"},
            {"issuer": "NCL", "reference": "NCL/SYN/2026/0301", "lot": "1"},
            {"issuer": "CIL", "reference": "CIL/HQ/SYN/2026/0003", "lot": "1"}]
    if omit:
        rows = [r for r in rows if not (r["reference"].endswith("0019") and r["lot"] == "2")]
    return {"issuer": "CIL", "date": "2026-12-05", "label": "synthetic group tender register", "rows": rows}


def subsidiary_registers():
    return [{"issuer": "MCL", "date": "2026-12-06", "rows": [
                {"issuer": "MCL", "reference": "MCL/SYN/2026/0012", "lot": "1"},
                {"issuer": "MCL", "reference": "MCL/SYN/2026/0019", "lot": "1"},
                {"issuer": "MCL", "reference": "MCL/SYN/2026/0019", "lot": "2"}]},
            {"issuer": "NCL", "date": "2026-12-06", "rows": [
                {"issuer": "NCL", "reference": "NCL/SYN/2026/0301", "lot": "1"},
                {"issuer": "NCL", "reference": "NCL/SYN/2026/0307", "lot": "1"}]}]


BOARDS = [{"id": "BRD-NMDC", "enterprise": "NMDC", "sector": "mining", "url": "https://nmdc.invalid/tenders/",
           "owner": "NMDC"},
          {"id": "BRD-STL1", "enterprise": "STEEL-1", "sector": "steel", "url": "https://steel-one.invalid/tenders/",
           "owner": "STEEL-1"},
          {"id": "BRD-STL2", "enterprise": "STEEL-2", "sector": "steel", "url": "https://steel-two.invalid/tenders/",
           "owner": "STEEL-2"}]
BOARD_TERMS = {"snapshots": [_snapshot("nmdc-terms", "nmdc.invalid", [_rule("nmdc-meta", "metadata", "/tenders/", "NMDC")]),
                             _snapshot("stl1-terms", "steel-one.invalid",
                                       [_rule("stl1-meta", "metadata", "/tenders/", "STEEL-1")]),
                             _snapshot("stl2-terms", "steel-two.invalid", [])]}


def board_register(steel_down=False):
    """B09.07 Availability flags per board; the variant switches STEEL-1 off."""
    return {"BRD-NMDC": {"available": True}, "BRD-STL1": {"available": not steel_down},
            "BRD-STL2": {"available": True}}


BOARD_SAMPLES = {"BRD-NMDC": {"date": "2026-12-06", "listings": [{"ref": "NMDC/SYN/26/101", "issuer": "NMDC"},
                                                                 {"ref": "NMDC/SYN/26/102", "issuer": "NMDC"}]},
                 "BRD-STL1": {"date": "2026-12-07", "listings": [{"ref": "STL1/SYN/26/007", "issuer": "STEEL-1"}]},
                 "BRD-STL2": {"date": "2026-12-07", "listings": [{"ref": "STL2/SYN/26/044", "issuer": "STEEL-2"}]}}

ROAD_SCOPE = "Repair and maintenance of haul road from pit to crusher at Mine Alpha (synthetic)"
SALE_SCOPE = "Sale of washed coal by e-auction from Siding Beta (synthetic)"
PAY_WORKS = {"payer": "enterprise", "clause": "synthetic NIT clause 7.2: the company pays for measured work"}
PAY_SALE = {"payer": "bidder", "clause": "synthetic auction term 4: the bidder pays the company before lifting"}


def mining_notices(sale=False):
    """B09.08 A road works notice listed beside a mineral sale; the change turns the road scope into a sale."""
    first = {"id": "MCL-NIT-0012", "listed_on": "sales-and-tenders", "scope": SALE_SCOPE if sale else ROAD_SCOPE,
             "payment": PAY_SALE if sale else PAY_WORKS}
    return [first,
            {"id": "MCL-EA-0040", "listed_on": "sales-and-tenders", "scope": SALE_SCOPE, "payment": PAY_SALE},
            {"id": "NCL-NIT-0301", "listed_on": "tenders", "scope": "Construction of approach road to Mine Gamma "
             "(synthetic)", "payment": PAY_WORKS}]


def mining_contract(second_mine=False):
    """B09.09 Annexure with one mine and one washery; the variant appends a mine in District L."""
    annexure = ["Site 1 | Mine | Mine Alpha OCP (synthetic) | District K",
                "Site 2 | Plant | Washery Delta (synthetic) | District K"]
    if second_mine:
        annexure.append("Site 3 | Mine | Mine Epsilon UG (synthetic) | District L")
    return {"id": "MCL-NIT-0012", "hq": {"address": "Corporate office, City H (synthetic)", "district": "District H"},
            "annexure": annexure}


def auctions(ore_sale=False):
    """B09.10 Three auctions; the variant flips who pays on the lumps auction."""
    ore = PAY_SALE if ore_sale else {"payer": "enterprise", "clause": "synthetic reverse auction term 3: the company "
                                     "pays the supplier"}
    return [{"id": "EA-FINES", "goods": "iron ore fines", "terms": PAY_SALE},
            {"id": "EA-LUMPS", "goods": "iron ore lumps", "terms": ore},
            {"id": "RA-BELTS", "goods": "conveyor belts", "terms": {"payer": "enterprise", "clause": "synthetic "
                                                                    "reverse auction term 2: the company pays"}}]


# ---------- group 3: electricity and renewables ----------
def _co(cid, host):
    return {"id": cid, "routes": {"invitation": {"url": "https://%s/tenders/" % host},
                                  "amendment": {"url": "https://%s/corrigenda/" % host}}}


POWER_COMPANIES = [_co("NTPC", "ntpc.invalid"), _co("NHPC", "nhpc.invalid"), _co("POWERGRID", "pgrid.invalid")]
POWER_TERMS = {"snapshots": [
    _snapshot("ntpc-terms", "ntpc.invalid", [_rule("ntpc-meta", "metadata", "/", "NTPC"),
                                             _rule("ntpc-ext", "extract", "/tenders/", "NTPC")]),
    _snapshot("nhpc-terms", "nhpc.invalid", [_rule("nhpc-meta", "metadata", "/", "NHPC")]),
    _snapshot("pg-terms", "pgrid.invalid", [_rule("pg-meta", "metadata", "/", "POWERGRID"),
                                            _rule("pg-ext", "extract", "/tenders/", "POWERGRID")])]}


def power_observations(drop_nhpc_amendment=False):
    """B09.11 Six dated route looks; the variant drops OBS-NHPC-AMD."""
    rows = []
    for n, cid in enumerate(("NTPC", "NHPC", "POWERGRID")):
        rows.append({"id": "OBS-%s-INV" % cid, "company": cid, "route": "invitation", "date": "2026-12-0%d" % (n + 2)})
        rows.append({"id": "OBS-%s-AMD" % cid, "company": cid, "route": "amendment", "date": "2026-12-0%d" % (n + 2)})
    if drop_nhpc_amendment:
        rows = [r for r in rows if r["id"] != "OBS-NHPC-AMD"]
    return rows


def solicitations(developer="Developer Alpha Renewables (synthetic)"):
    """B09.12 Two power solicitations; the change names a new developer and keeps the inviting authority."""
    return [{"id": "RFS-SYN-2026-07", "text": "Request for Selection of solar power developers (synthetic) | "
             "Inviting authority: REIA-ONE (synthetic implementing agency) | Award signatory: REIA-ONE (synthetic "
             "implementing agency) | Project developer: " + developer},
            {"id": "RFS-SYN-2026-09", "text": "Request for Selection of wind capacity (synthetic) | Inviting authority: "
             "UTIL-TWO (synthetic) | Award signatory: UTIL-TWO (synthetic) | Project developer: Developer Beta "
             "(synthetic)"}]


def power_notices(other_substation=False, located=True):
    """B09.13 A signed substation maintenance notice; the change moves the work to another substation."""
    site = (("Substation Lambda 220/132 kV (synthetic)", "District T", "synthetic work schedule row 1")
            if other_substation else ("Substation Kappa 400/220 kV (synthetic)", "District S",
                                      "synthetic work schedule row 1"))
    row = {"item": "1", "work": "Annual maintenance of substation equipment"}
    if located:
        row.update(substation=site[0], district=site[1], citation=site[2])
    return [{"id": "PG-NIT-118", "reference": "SYN/PG/SR2/2026/118", "url": "https://pgrid.invalid/tenders/118",
             "owner": "POWERGRID", "signed_by": "POWERGRID", "hq": {"address": "Corporate centre (synthetic)",
                                                                    "district": "District Q"},
             "schedule": [row]},
            {"id": "NTPC-NIT-221", "reference": "SYN/NTPC/WR/2026/221", "url": "https://ntpc.invalid/tenders/221",
             "owner": "NTPC", "signed_by": "NTPC", "hq": {"address": "Head office (synthetic)", "district": "District R"},
             "schedule": [{"item": "1", "work": "Switchyard maintenance", "substation": "Switchyard Mu (synthetic)",
                           "district": "District U", "citation": "synthetic work schedule row 1"}]}]


def power_projects(line=False):
    """B09.14 A line connected to a plant and a turbine job; the change swaps the turbine for a transmission line."""
    second = ("Stringing of 220 kV transmission line (synthetic)" if line else
              "Installation of steam turbine unit 2 (synthetic)")
    return [{"id": "PRJ-LINE", "items": ["Supply and erection of 400 kV transmission line towers (synthetic)"],
             "connects": ["Generating Station G (synthetic)", "Substation Kappa (synthetic)"]},
            {"id": "PRJ-UNIT2", "items": [second, "Civil foundations (synthetic)"],
             "connects": ["Generating Station G unit 2 (synthetic)"] if line else []}]


def power_packages(reuse=False):
    """B09.15 Comparable packages at two plants; the change reuses one package number at the other plant."""
    return [{"unit": "NTPC-WR", "plant": "Plant Sigma", "package": "PKG-07", "close": "2026-12-20"},
            {"unit": "NTPC-WR", "plant": "Plant Tau", "package": "PKG-07" if reuse else "PKG-09",
             "close": "2026-12-20"}]


EXTENSIONS = [{"ref": "SYN-CORR-1", "unit": "NTPC-WR", "plant": "Plant Sigma", "package": "PKG-07",
               "new_close": "2027-01-05", "date": "2026-12-12"}]


# ---------- group 4: oil, gas and manufacturing ----------
OIL_COMPANIES = [{"id": "ONGC", "url": "https://ongc.invalid/tenders/", "owner": "ONGC"},
                 {"id": "IOC", "url": "https://ioc.invalid/tenders/", "owner": "IOC"},
                 {"id": "BPCL", "url": "https://bpcl.invalid/tenders/", "owner": "BPCL"},
                 {"id": "GAIL", "url": "https://gail.invalid/tenders/", "owner": "GAIL"}]


def oil_terms(bpcl_pending=False):
    """B09.16 Per-company dated terms; the change leaves BPCL's terms without a grant (decision pending)."""
    bpcl = [] if bpcl_pending else [_rule("bpcl-meta", "metadata", "/tenders/", "BPCL")]
    return {"snapshots": [_snapshot("ongc-terms", "ongc.invalid", [_rule("ongc-meta", "metadata", "/tenders/", "ONGC")]),
                          _snapshot("ioc-terms", "ioc.invalid", [_rule("ioc-meta", "metadata", "/tenders/", "IOC")]),
                          _snapshot("bpcl-terms", "bpcl.invalid", bpcl),
                          _snapshot("gail-terms", "gail.invalid", [_rule("gail-meta", "metadata", "/tenders/",
                                                                         "GAIL")])]}


OIL_CHECKS = {"ONGC": {"last_success": "2026-12-07"}, "IOC": {"last_success": "2026-12-08"},
              "BPCL": {"last_success": "2026-12-08"}}


def panel_docs(indicative=False):
    """B09.17 Panel EOI-12 and order PO-77; the variant adds a five crore indicative figure to the panel text."""
    text = "Empanelment of vendors for steel castings (synthetic)."
    if indicative:
        text += " Indicative value of future orders: INR 5 crore."
    return [{"id": "EOI-12", "company": "PSU-ENG", "purpose": "Empanelment of vendors for steel castings",
             "mechanism": "qualified vendors receive later limited enquiries", "text": text},
            {"id": "PO-77", "company": "PSU-ENG", "purpose": "Purchase of steel castings against panel EOI-12",
             "mechanism": "purchase order", "purchase_order": "SYN/PO/2026/77", "panel_ref": "EOI-12",
             "estimate": "INR 40,00,000", "text": ""}]


def refinery_covers(second_unit="Hydrocracker Unit"):
    """B09.18 Two turnaround covers; the variant renames the unit on COV-2 only."""
    return [{"id": "COV-1", "text": "Refinery: Refinery R1 (synthetic) | Process unit: Crude Distillation Unit | "
             "Package: TA-2027-CDU-04 | Work: Turnaround maintenance of heat exchangers"},
            {"id": "COV-2", "text": "Refinery: Refinery R1 (synthetic) | Process unit: %s | Package: TA-2027-HCU-02 | "
             "Work: Turnaround maintenance of  reactor internals" % second_unit}]


REFINERY_SCHEDULES = {"TA-2027-CDU-04": {"ref": "synthetic schedule B-04", "items": 42,
                                         "work": "Turnaround maintenance of heat exchangers"},
                      "TA-2027-HCU-02": {"ref": "synthetic schedule B-02", "items": 17,
                                         "work": "Turnaround maintenance of reactor internals"}}


def framework(minimum=True):
    """B09.19 A rate contract with ceiling and an explicit minimum; the change deletes the minimum clause."""
    clauses = ["Clause 3: total orders shall not exceed the ceiling value (synthetic).",
               "Clause 4: rates stay firm for the agreement term (synthetic)."]
    if minimum:
        clauses.append("Clause 5: the purchaser guarantees a minimum quantity of 400 units (synthetic).")
    return {"id": "RC-SYN-2026-11", "ceiling": "INR 2.5 crore", "clauses": clauses,
            "rates": [{"item": "Gate valve 50 mm", "rate": "INR 4,500", "unit": "each"},
                      {"item": "Gate valve 80 mm", "rate": "INR 6,250", "unit": "each"}]}


PLATFORM = "etender-shared.invalid"


def platform_tenants(second=False):
    """B09.20 The IOC tenant on a shared host; the variant adds a GAIL tenant with no grant."""
    rows = [{"id": "TEN-IOC", "url": "https://%s/ioc/" % PLATFORM, "owner": "IOC", "routes": ["tenders", "corrigenda"]}]
    if second:
        rows.append({"id": "TEN-GAIL", "url": "https://%s/gail/" % PLATFORM, "owner": "GAIL",
                     "routes": ["tenders", "corrigenda"]})
    return rows


PLATFORM_TERMS = {"snapshots": [_snapshot("shared-terms", PLATFORM, [_rule("ioc-tenant", "metadata", "/ioc/", "IOC")])]}
PLATFORM_OBS = [{"id": "PO-1", "platform": PLATFORM, "tenant": "TEN-IOC", "route": "tenders", "date": "2026-12-01"},
                {"id": "PO-2", "platform": PLATFORM, "tenant": "TEN-IOC", "route": "tenders", "date": "2026-12-08"},
                {"id": "PO-3", "platform": PLATFORM, "tenant": "TEN-IOC", "route": "corrigenda", "date": "2026-12-08"}]


def platform_plans(second=False):
    rows = [{"tenant": "TEN-IOC", "route": "tenders"}, {"tenant": "TEN-IOC", "route": "corrigenda"}]
    if second:
        rows.append({"tenant": "TEN-GAIL", "route": "tenders"})
    return rows


# ---------- group 5: sector audit ----------
def sample_registers():
    """B09.21 Frozen synthetic mining and utility registers with their dates and filters."""
    return [{"sector": "mining", "register": "REG-MIN", "date": "2026-12-01", "filters": {"status": "open",
             "issuers": ["MCL", "NCL"]}, "rows": [{"issuer": "MCL", "package": "MCL/SYN/2026/0012"},
                                                  {"issuer": "MCL", "package": "MCL/SYN/2026/0019"},
                                                  {"issuer": "NCL", "package": "NCL/SYN/2026/0301"}]},
            {"sector": "utility", "register": "REG-UTL", "date": "2026-12-02", "filters": {"status": "open",
             "issuers": ["POWERGRID", "NTPC"]}, "rows": [{"issuer": "POWERGRID", "package": "SYN/PG/SR2/2026/118"},
                                                         {"issuer": "NTPC", "package": "SYN/NTPC/WR/2026/221"}]}]


def local_sample(drop_mining=False):
    """B09.21 The product's local rows; the change drops one mining item and leaves the utility rows intact."""
    rows = [{"sector": "mining", "issuer": "MCL", "package": "MCL / SYN / 2026 / 0012"},
            {"sector": "mining", "issuer": "MCL", "package": "MCL/SYN/2026/0019"},
            {"sector": "mining", "issuer": "NCL", "package": "NCL/SYN/2026/0301"},
            {"sector": "utility", "issuer": "POWERGRID", "package": "SYN/PG/SR2/2026/118"},
            {"sector": "utility", "issuer": "NTPC", "package": "SYN/NTPC/WR/2026/221"}]
    if drop_mining:
        rows = [r for r in rows if r["package"] != "NCL/SYN/2026/0301"]
    return rows


ORIGINALS = [{"buyer": "MCL", "tender_id": "MCL/SYN/2026/0012", "lot": "1", "url": "https://mcl.invalid/tenders/0012"},
             {"buyer": "MCL", "tender_id": "MCL/SYN/2026/0019", "lot": "1", "url": "https://mcl.invalid/tenders/0019"}]


def mirrors(republish=False):
    """B09.22 Department reposts; the variant adds a repost of package 0019 on another department host."""
    rows = [{"buyer": "MCL", "tender_id": "MCL / SYN / 2026 / 0012", "lot": "1",
             "url": "https://dept-coal.invalid/notices/77"},
            {"buyer": "MCL", "tender_id": "MCL/SYN/2026/0012", "lot": "3", "url": "https://dept-coal.invalid/notices/78"}]
    if republish:
        rows.append({"buyer": "MCL", "tender_id": "MCL/SYN/2026/0019", "lot": "1",
                     "url": "https://dept-mines.invalid/repost/19"})
    return rows


ROSTER = [{"company": "MCL", "site": "Mine Alpha"}, {"company": "MCL", "site": "Washery Delta"},
          {"company": "MCL", "site": "Mine Epsilon"}, {"company": "MCL", "site": "Siding Beta"},
          {"company": "NCL", "site": "Mine Gamma"}]


def official_ids():
    rows = []
    for n, site in enumerate(["Mine Alpha"] * 5 + ["Washery Delta"] * 3 + ["Mine Epsilon"] * 2):
        rows.append({"id": "OFF-%02d" % (n + 1), "company": "MCL", "site": site, "eligible": True})
    rows.append({"id": "OFF-11", "company": "MCL", "site": "Mine Alpha", "eligible": False})
    rows.append({"id": "OFF-12", "company": "NCL", "site": "Mine Gamma", "eligible": True})
    return rows


def site_matches(drop_epsilon=False):
    """B09.23 Local matches; the change removes every match for Mine Epsilon."""
    matched = ["OFF-%02d" % n for n in range(1, 11)] + ["OFF-12"]
    if drop_epsilon:
        matched = [m for m in matched if m not in ("OFF-09", "OFF-10")]
    return matched


def service_notices(equipment_page=False):
    """B09.24 A plant housekeeping contract and an equipment supply; the change lists housekeeping on the equipment page."""
    return [{"id": "HK-2026-31", "listed_on": "equipment-and-spares" if equipment_page else "services",
             "scope": "Housekeeping and cleaning of plant control rooms and canteen (synthetic)",
             "price_schedule": [{"item": "Cleaning labour", "unit": "man-month", "qty": 120},
                                {"item": "Supervisor", "unit": "man-month", "qty": 12}]},
            {"id": "EQ-2026-08", "listed_on": "equipment-and-spares",
             "scope": "Supply of slurry pumps (synthetic)", "price_schedule": [{"item": "Slurry pump", "unit": "each",
                                                                              "qty": 4}]}]


CORRECTION_UNITS = [{"id": "CIL", "correction_route": "https://cil.invalid/corrigenda/"},
                    {"id": "MCL", "correction_route": "https://mcl.invalid/corrigenda/"},
                    {"id": "NCL", "correction_route": "https://ncl.invalid/corrigenda/"}]
CORRECTION_CHECKS = [{"unit": "CIL", "url": "https://cil.invalid/corrigenda/", "date": "2026-12-05"},
                     {"unit": "MCL", "url": "https://mcl.invalid/corrigenda/", "date": "2026-12-06"}]


def parent_correction(supplied=False):
    """B09.25 The variant gives NCL only a CIL corrigendum and a check that points at the CIL page."""
    checks = list(CORRECTION_CHECKS)
    amendments = []
    if supplied:
        checks.append({"unit": "NCL", "url": "https://cil.invalid/corrigenda/", "date": "2026-12-08"})
        amendments.append({"unit": "CIL", "ref": "CIL-CORR-9 (synthetic)", "date": "2026-12-07", "mentions": ["NCL"]})
    return checks, amendments


def group5_registers():
    """B09-5 A parent-level register that passes and NCL's own register with a notice absent locally."""
    return [{"sector": "group", "register": "REG-CIL", "date": "2026-12-01", "filters": {"status": "open"},
             "rows": [{"issuer": "MCL", "package": "MCL/SYN/2026/0012"},
                      {"issuer": "NCL", "package": "NCL/SYN/2026/0301"}]},
            {"sector": "NCL", "register": "REG-NCL", "date": "2026-12-02", "filters": {"status": "open"},
             "rows": [{"issuer": "NCL", "package": "NCL/SYN/2026/0301"},
                      {"issuer": "NCL", "package": "NCL/SYN/2026/0307"}]}]


def group5_local(drop_gamma=False):
    """B09-5 Local rows; the change loses NCL's own copy of package 0301 while the parent-level row stays."""
    rows = [{"sector": "group", "issuer": "MCL", "package": "MCL/SYN/2026/0012"},
            {"sector": "group", "issuer": "NCL", "package": "NCL/SYN/2026/0301"}]
    if not drop_gamma:
        rows.append({"sector": "NCL", "issuer": "NCL", "package": "NCL/SYN/2026/0301"})
    return rows


def group5_matches(drop_gamma=False):
    return [m for m in site_matches() if not (drop_gamma and m == "OFF-12")]


# ---------- exit ----------
EXIT_TERMS = {"snapshots": [
    _snapshot("mcl-terms", "mcl.invalid", [_rule("mcl-ext", "extract", "/tenders/", "MCL")]),
    _snapshot("pg-terms", "pgrid.invalid", [_rule("pg-ext", "extract", "/tenders/", "POWERGRID")])]}


def exit_mining_notice():
    row = dict(mining_notices()[0], url="https://mcl.invalid/tenders/0012", owner="MCL", issuer="SUB-MCL")
    return row


def exit_registers():
    group = group_register()
    subs = subsidiary_registers()
    for snap in [group] + subs:
        for r in snap["rows"]:
            r["issuer"] = "SUB-" + r["issuer"] if r["issuer"] != "CIL" else "PSU-CIL"
    for s in subs:
        s["issuer"] = "SUB-" + s["issuer"]
    return group, subs


def exit_checks(drop_mcl=False):
    return group1_checks(drop_mcl)
