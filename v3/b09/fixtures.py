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
    """B09.02 Dated ownership links to the parent; the change adds a venture with no procurement link of its own."""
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
    """B09-1 The steel buyer is also recorded as a subsidiary-style entity under its own parent for the group view."""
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
    """B09.07 Test register of board availability; the change marks one steel board unavailable."""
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
    """B09.09 Scope annexure with a mine and a plant; the change adds a mine across the district boundary."""
    annexure = ["Site 1 | Mine | Mine Alpha OCP (synthetic) | District K",
                "Site 2 | Plant | Washery Delta (synthetic) | District K"]
    if second_mine:
        annexure.append("Site 3 | Mine | Mine Epsilon UG (synthetic) | District L")
    return {"id": "MCL-NIT-0012", "hq": {"address": "Corporate office, City H (synthetic)", "district": "District H"},
            "annexure": annexure}


def auctions(ore_sale=False):
    """B09.10 Three auctions; the change turns the enterprise's ore purchase into a sale by the enterprise."""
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
    """B09.11 One dated observation per company route; the change removes NHPC's amendment observation."""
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
            {"id": "PRJ-UNIT2", "items": [second, "Civil foundations (synthetic)"], "connects": []}]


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
    """B09.17 A vendor panel and a later purchase order; the change adds an indicative future order value."""
    text = "Empanelment of vendors for steel castings (synthetic)."
    if indicative:
        text += " Indicative value of future orders: INR 5 crore."
    return [{"id": "EOI-12", "company": "PSU-ENG", "purpose": "Empanelment of vendors for steel castings",
             "mechanism": "qualified vendors receive later limited enquiries", "text": text},
            {"id": "PO-77", "company": "PSU-ENG", "purpose": "Purchase of steel castings against panel EOI-12",
             "mechanism": "purchase order", "purchase_order": "SYN/PO/2026/77", "panel_ref": "EOI-12",
             "estimate": "INR 40,00,000", "text": ""}]


def refinery_covers(second_unit="Hydrocracker Unit"):
    """B09.18 Two turnaround package covers; the change alters only the second package's process unit."""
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
    """B09.20 One enterprise tenant on a shared host; the change adds a second tenant with unknown rights."""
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
