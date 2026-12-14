"""B29 synthetic fixtures modelled on the phase spec's examples; nothing here was observed on a real source."""
from copy import deepcopy

from v3.b01 import fixtures as b01_fixtures  # reuse the B01 frame's synthetic Cabinet scan and jurisdiction edition

SYNTHETIC = True

# ================================================================ group 1: two national frames
BUDGET_EDITION = "SYN-EB-2026-27"


def cabinet_scan():
    """B29.01 The B01 synthetic 94-entry Cabinet index scan (numbered rows, one legal ID each)."""
    return b01_fixtures.cabinet_scan()


def budget_demands():
    """B29.01 102 numbered synthetic demands for grants; numbering is independent of the Cabinet index."""
    return {"edition": BUDGET_EDITION, "synthetic": True,
            "demands": [{"no": n, "title": "SYN Demand %03d" % n} for n in range(1, 103)]}


def bridge_candidates(second_line=False):
    """B29.01 115 explicit candidate pairs; `second_line` links demand 102 to entry 33 as a second line."""
    pairs = [(n, n + 2, "demand-names-department") for n in range(1, 93)]
    pairs += [(92, 95, "grant-note"), (92, 96, "grant-note")]
    pairs += [(e, d, "allocation-rule-cites-demand") for e, d in zip((10, 20, 30, 40, 50), range(97, 102))]
    pairs += [(60, 1, "grant-note"), (70, 2, "grant-note")]
    pairs += [(n, n + 3, "allocation-rule-cites-demand") for n in range(1, 15)]
    if second_line:
        pairs.append((33, 102, "demand-names-department"))
    return [{"entry": e, "demand": d, "basis": b} for e, d, b in pairs]


def source_rows(eci_beside_ministry=False):
    """B29.02 One mixed source file in row order; the change moves the Election Commission next to a ministry."""
    rows = [
        {"name": "SYN Department of Legal Affairs", "directory": "executive", "ministry": "SYN Ministry of Law and Justice"},
        {"name": "SYN Legislative Department", "directory": "executive", "ministry": "SYN Ministry of Law and Justice"},
        {"name": "SYN Department of Internal Security", "directory": "executive", "ministry": "SYN Ministry of Home Affairs"},
        {"name": "SYN Supreme Court of India", "directory": "judicial"},
        {"name": "SYN Lok Sabha Secretariat", "directory": "legislative"},
        {"name": "SYN Election Commission of India", "directory": "constitutional"},
        {"name": "SYN Rajya Sabha Secretariat", "directory": "legislative"},
        {"name": "SYN Law Commission", "directory": "commission",
         "parent_link": {"parent": "SYN Ministry of Law and Justice", "document": "SYN resolution LC/2026/1"}},
        {"name": "SYN Department of Posts", "directory": "executive", "ministry": "SYN Ministry of Communications"},
    ]
    if eci_beside_ministry:
        eci = rows.pop(5)
        rows.insert(2, eci)  # directly after the Law and Justice rows
    return deepcopy(rows)


def budget_lines(interest=False):
    """B29.03 Budget lines with spending roles; the change adds an interest charge under a public enterprise head."""
    lines = [
        {"line": "SYN-DG-041/2052-01", "head": "SYN Customs and Indirect Taxes Board", "role": "purchase",
         "authority": "SYN-TAX-CIB"},
        {"line": "SYN-DG-087/5002-03", "head": "SYN Rail Coach Enterprise", "role": "capital", "authority": "SYN-PSU-RCE"},
        {"line": "SYN-DG-087/5002-04", "head": "SYN Rail Coach Enterprise", "role": "works", "authority": "SYN-PSU-RCE"},
        {"line": "SYN-DG-062/3601-02", "head": "SYN grants to Institute of Marine Studies", "role": "transfer",
         "authority": "SYN-AUT-IMS"},
        {"line": "SYN-DG-062/3425-09", "head": "SYN Institute of Marine Studies", "role": "purchase",
         "authority": "SYN-AUT-IMS"},
        {"line": "SYN-DG-019/3601-11", "head": "SYN transfers to State Disaster Funds", "role": "transfer",
         "authority": "SYN-STATE-FUNDS"},
        {"line": "SYN-DG-033/2408-01", "head": "SYN Tea Promotion Board", "role": "purchase", "authority": "SYN-BRD-TEA"},
    ]
    if interest:
        lines.append({"line": "SYN-DG-088/6858-90", "head": "SYN Shipbuilding Enterprise", "role": "interest",
                      "authority": "SYN-PSU-SBE"})
    return deepcopy(lines)


def contracting_mandates():
    """B29.03 Documented contracting mandates; the tea board and shipbuilding enterprise have none on file."""
    return deepcopy({
        "SYN-TAX-CIB": {"kind": "tax-body", "document": "SYN delegation of financial powers TAX/2025/4"},
        "SYN-PSU-RCE": {"kind": "public-enterprise", "document": "SYN board procurement manual RCE/2024"},
        "SYN-AUT-IMS": {"kind": "autonomous-grantee", "document": "SYN society bye-laws IMS clause 14"},
    })


def state_allocations():
    """B29.04 State business allocation rows with validity windows (synthetic state)."""
    return deepcopy([
        {"dept": "SYN-PWD", "from": "2024-04-01", "to": None, "order": "SYN business rules amendment 2024/3"},
        {"dept": "SYN-RDD", "from": "2023-04-01", "to": None, "order": "SYN business rules 2023"},
        {"dept": "SYN-WRD", "from": "2023-04-01", "to": None, "order": "SYN business rules 2023"},
    ])


def treasury_heads(shared=False):
    """B29.04 Treasury demand links per department; the change ties a second department to TD-12 in the same period."""
    rows = [
        {"demand": "TD-12", "head": "SYN Roads and Bridges", "dept": "SYN-RDD", "from": "2025-04-01", "to": "2026-04-01"},
        {"demand": "TD-12", "head": "SYN Roads and Bridges", "dept": "SYN-PWD", "from": "2026-04-01", "to": None},
        {"demand": "TD-20", "head": "SYN Irrigation", "dept": "SYN-WRD", "from": "2025-04-01", "to": None},
    ]
    if shared:
        rows.append({"demand": "TD-12", "head": "SYN Roads and Bridges", "dept": "SYN-RDD", "from": "2026-04-01",
                     "to": None})
    return deepcopy(rows)


def publication_tenants():
    """B29.04 Publication tenant exports with the date each tenant began serving its department."""
    return deepcopy([
        {"tenant": "syn-pwd", "dept": "SYN-PWD", "from": "2024-06-01", "to": None},
        {"tenant": "syn-rdd", "dept": "SYN-RDD", "from": "2023-04-01", "to": None},
        {"tenant": "syn-wrd", "dept": "SYN-WRD", "from": "2025-10-01", "to": None},
    ])


def roster_before():
    """B29.05 Roster edition before the revision; O6 is an unmonitored block office."""
    return {"edition": "SYN-ROSTER-2026-06", "offices": deepcopy({
        "O1": "SYN Directorate of Fisheries", "O2": "SYN Directorate of Mines",
        "O3": "SYN Sericulture Office North", "O4": "SYN Sericulture Office South",
        "O5": "SYN Port Office", "O6": "SYN Block Office Rampur"})}


def roster_after(rename_without_order=False):
    """B29.05 Roster edition after the revision; O3 and O4 merged into O7 under an order."""
    offices = {"O1": "SYN Directorate of Fisheries", "O2": "SYN Directorate of Mines",
               "O5": "SYN Port Office", "O6": "SYN Block Office Rampur", "O7": "SYN Sericulture Directorate"}
    if rename_without_order:
        del offices["O6"]
        offices["O8"] = "SYN Block Development Office Rampur"
    return {"edition": "SYN-ROSTER-2026-12", "offices": offices}


def succession_orders():
    return deepcopy([{"order": "SYN merger order SER/2026/2", "from": ["O3", "O4"], "to": ["O7"],
                      "effective": "2026-09-01"}])


MONITORED = ("O1", "O2", "O5", "O7")


def group1(stress=False):
    """B29-1 All five group-1 inputs; `stress` applies the five changed facts together."""
    return {"scan": cabinet_scan(), "budget": budget_demands(), "candidates": bridge_candidates(stress),
            "rows": source_rows(stress), "lines": budget_lines(stress), "mandates": contracting_mandates(),
            "allocations": state_allocations(), "treasury": treasury_heads(stress), "tenants": publication_tenants(),
            "before": roster_before(), "after": roster_after(stress), "orders": succession_orders(),
            "monitored": list(MONITORED)}


# ================================================================ group 2: local authority changes
def lgd_units(new_code=False):
    """B29.06 LGD-style units; successor codes carry no start date of their own."""
    units = [
        {"code": "D-101", "level": "district", "name": "SYN Oldganj District", "from": "1990-01-01", "to": None},
        {"code": "D-145", "level": "district", "name": "SYN Newganj District", "from": None, "to": None},
        {"code": "D-146", "level": "district", "name": "SYN Westganj District", "from": None, "to": None},
        {"code": "NP-301", "level": "urban", "name": "SYN Ramnagar Nagar Panchayat", "from": "2001-01-01", "to": None},
        {"code": "M-501", "level": "urban", "name": "SYN Ramnagar Municipal Council", "from": None, "to": None},
        {"code": "GP-701", "level": "panchayat", "name": "SYN Kheri Gram Panchayat", "from": "1995-01-01", "to": None},
        {"code": "TB-901", "level": "traditional", "name": "SYN Hill Autonomous District Council", "from": "1995-01-01",
         "to": None},
    ]
    if new_code:
        units.append({"code": "D-147", "level": "district", "name": "SYN Eastganj District", "from": None, "to": None})
    return deepcopy(units)


def lgd_changes(new_code=False):
    """B29.06 Dated successor decisions with their legal notices; the change adds one with no effective date."""
    rows = [
        {"change": "CH-1", "kind": "split", "predecessors": ["D-101"], "successors": ["D-145", "D-146"],
         "effective": "2025-08-15", "notice": "SYN Gazette notification LG/2025/77"},
        {"change": "CH-2", "kind": "upgrade", "predecessors": ["NP-301"], "successors": ["M-501"],
         "effective": "2024-04-01", "notice": "SYN urban development notification UD/2024/12"},
    ]
    if new_code:
        rows.append({"change": "CH-3", "kind": "split", "predecessors": ["D-146"], "successors": ["D-147"],
                     "effective": None, "notice": "SYN district notice EG/2026/1"})
    return deepcopy(rows)


def lgd_publications():
    """B29.06 Publications citing a unit code on a date; P6 cites a code that has no dated decision."""
    return deepcopy([{"id": "P1", "code": "D-101", "date": "2025-06-01"},
                     {"id": "P2", "code": "D-101", "date": "2026-02-01"},
                     {"id": "P3", "code": "D-145", "date": "2026-03-01"},
                     {"id": "P4", "code": "NP-301", "date": "2025-01-10"},
                     {"id": "P5", "code": "TB-901", "date": "2026-05-01"},
                     {"id": "P6", "code": "D-147", "date": "2026-10-01"}])


OG_BOARD = "SYN-OG-ENGG-BOARD"
LOCAL_OFFICES = {
    "OFF-EE-PWD-OG": {"name": "SYN Executive Engineer, PWD Division Oldganj", "dept": "SYN-PWD"},
    "OFF-MS-DH-OG": {"name": "SYN Medical Superintendent, District Hospital Oldganj", "dept": "SYN-HFW"},
    "OFF-DM-OG": {"name": "SYN District Magistrate Oldganj", "dept": "SYN-REV"},
}
LOCAL_HOSTS = {OG_BOARD: {"district": "SYN Oldganj", "operator": "OFF-EE-PWD-OG", "url": "https://og-engg-board.invalid"}}


def delegations():
    """B29.07 Independent spending-authority records (delegation orders)."""
    return deepcopy([
        {"office": "OFF-EE-PWD-OG", "power": "procurement", "from": "2024-04-01", "to": None,
         "order": "SYN PWD delegation order 2024/7"},
        {"office": "OFF-MS-DH-OG", "power": "procurement", "from": "2025-04-01", "to": None,
         "order": "SYN HFW delegation order 2025/2"},
    ])


def board_notices(hospital=False):
    """B29.07 Notices on the district engineering board; the change posts a hospital invitation there."""
    rows = [{"id": "OG-N1", "host": OG_BOARD, "signed_by": "SYN Executive Engineer, PWD Division Oldganj",
             "date": "2026-10-05", "subject": "SYN resurfacing of Oldganj bypass road"}]
    if hospital:
        rows.append({"id": "OG-N2", "host": OG_BOARD, "signed_by": "SYN Medical Superintendent, District Hospital Oldganj",
                     "date": "2026-10-12", "subject": "SYN supply of medical oxygen cylinders"})
    return deepcopy(rows)


def pmgsy_rows(state_copy=False):
    """B29.08 PMGSY-style package rows from a national and a state index; the change adds the state copy of 034."""
    rows = [
        {"index": "national", "url": "https://national-rural-roads.invalid/packages/up-12-034", "package": "SYN-UP/12/034",
         "agency": "SYN-UP-PIU-OG", "sanction_year": "2025-26", "code_verified": True},
        {"index": "national", "url": "https://national-rural-roads.invalid/packages/up-12-035", "package": "SYN-UP/12/035",
         "agency": "SYN-UP-PIU-OG", "sanction_year": "2025-26", "code_verified": True},
        {"index": "state", "url": "https://state-rural-roads.invalid/tenders/up-14-007", "package": "SYN-UP/14/007",
         "agency": "SYN-UP-PIU-RG", "sanction_year": "2024-25", "code_verified": True},
    ]
    if state_copy:
        rows.append({"index": "state", "url": "https://state-rural-roads.invalid/tenders/up-12-034",
                     "package": "SYN-UP / 12 / 034", "agency": "SYN-UP-PIU-OG", "sanction_year": "2025-26",
                     "code_verified": True})
    return deepcopy(rows)


MATRIX_AS_OF = "2026-11-30"


def matrix_requirements():
    """B29.09 Required language, tender class and filing combinations with the channel that serves each."""
    rows = [("SYN-KA", "en", "works", "online", "ka-eproc-feed"), ("SYN-KA", "en", "goods", "online", "ka-eproc-feed"),
            ("SYN-KA", "en", "works", "physical", "ka-english-print"),
            ("SYN-KA", "kn", "works", "physical", "ka-kannada-print-bengaluru"),
            ("SYN-OD", "en", "works", "online", "od-eproc-feed"), ("SYN-OD", "or", "works", "physical", "od-odia-print")]
    return [{"jurisdiction": j, "language": lang, "class": c, "filing": f, "channel": ch} for j, lang, c, f, ch in rows]


def matrix_observations(drop_regional=False):
    """B29.09 Dated channel observations; the change drops the Kannada regional print edition."""
    rows = [{"channel": "ka-eproc-feed", "observed_on": "2026-11-29", "status": "healthy"},
            {"channel": "ka-english-print", "observed_on": "2026-11-28", "status": "healthy"},
            {"channel": "ka-kannada-print-bengaluru", "observed_on": "2026-11-28", "status": "healthy"},
            {"channel": "od-eproc-feed", "observed_on": "2026-11-29", "status": "healthy"},
            {"channel": "od-odia-print", "observed_on": "2026-11-27", "status": "healthy"}]
    if drop_regional:
        rows = [r for r in rows if r["channel"] != "ka-kannada-print-bengaluru"]
    return deepcopy(rows)


STATUS_AS_OF = "2026-12-01"


def prior_status():
    return deepcopy({"A1": {"status": "active", "since": "2025-12-01"},
                     "A2": {"status": "delegated", "since": "2025-04-01"},
                     "A3": {"status": "non-procuring", "since": "2024-07-01"}})


def status_evidence():
    """B29.10 Dated delegation and mandate evidence; A4 has none."""
    return deepcopy({"A2": {"kind": "delegation", "delegate": "A1", "document": "SYN delegation order DEL/2025/3",
                            "dated": "2025-04-01"},
                     "A3": {"kind": "non-procuring-mandate", "document": "SYN constitution order of advisory council",
                            "dated": "2024-07-01"}})


def authority_notices(clear_a1=False):
    """B29.10 The sampled notices per authority; the change removes every recent A1 notice."""
    rows = [{"id": "A1-N7", "authority": "A1", "date": "2026-09-14"},
            {"id": "A1-N8", "authority": "A1", "date": "2026-11-02"},
            {"id": "A1-N1", "authority": "A1", "date": "2024-03-03"}]
    if clear_a1:
        rows = [r for r in rows if r["date"] < "2025-12-01"]
    return deepcopy(rows)


def tender_listings(relisted=False):
    """B29-2 One tender issued by D-101 before its retirement, published after it, and optionally relisted under D-145."""
    rows = [{"listing": "L1", "ref": "SYN/OG/PWD/NIT-09/2025-26", "code": "D-101", "issued": "2025-08-10",
             "published": "2025-08-20", "host": OG_BOARD}]
    if relisted:
        rows.append({"listing": "L2", "ref": "SYN / OG / PWD / NIT-09 / 2025-26", "code": "D-145",
                     "issued": "2025-08-10", "published": "2025-09-01", "host": OG_BOARD})
    return deepcopy(rows)


def group2(stress=False):
    """B29-2 All group-2 inputs; `stress` applies the five changed facts and the successor relisting."""
    return {"units": lgd_units(stress), "changes": lgd_changes(stress), "publications": lgd_publications(),
            "notices": board_notices(stress), "offices": deepcopy(LOCAL_OFFICES), "hosts": deepcopy(LOCAL_HOSTS),
            "delegations": delegations(), "pmgsy": pmgsy_rows(stress), "requirements": matrix_requirements(),
            "observations": matrix_observations(stress), "prior": prior_status(), "evidence": status_evidence(),
            "authority_notices": authority_notices(stress), "listings": tender_listings(stress)}


# ================================================================ group 3: buyer-first omission scan
DRAW_SEED = "SYN-B29-DRAW-2026-11"
DRAW_CLOSED_AT = "2026-11-15T18:00"
STRATUM_QUOTAS = {"large/rural": 1, "large/urban": 1, "small/rural": 2, "small/urban": 1}


def buyer_frame():
    """B29.11 Official buyer list rows (synthetic) with size and rurality; 12 buyers in four strata."""
    shape = [("large", "urban"), ("large", "urban"), ("large", "rural"), ("large", "rural"), ("small", "urban"),
             ("small", "urban"), ("small", "urban"), ("small", "rural"), ("small", "rural"), ("small", "rural"),
             ("small", "rural"), ("large", "urban")]
    return [{"buyer": "BY-%02d" % (i + 1), "size": s, "rurality": r, "list": "SYN state buyer roster 2026-10"}
            for i, (s, r) in enumerate(shape)]


def monitored_exports():
    """B29.11 Buyers already present in monitored portal exports; they are outside the buyer-first draw."""
    return {"syn-central-portal": ["BY-12"], "syn-state-portal": ["BY-01", "BY-05", "BY-08"]}


def late_finds(new_rural=False):
    """B29.11 Buyers identified after the draw closed; the change adds a newly identified rural buyer."""
    rows = []
    if new_rural:
        rows.append({"buyer": "BY-13", "size": "small", "rurality": "rural", "found_at": "2026-11-20T10:30",
                     "source": "SYN district panchayat directory"})
    return rows


def ledger_rows(drop_basis=False):
    """B29.12 Award, payment and project ledger rows; the change removes PAY-3's direct purchase justification."""
    rows = [
        {"id": "PAY-1", "kind": "payment", "ref": "SYN/PWD/DIV-2/NIT-12/2025-26", "date": "2026-03-10"},
        {"id": "AWD-2", "kind": "award", "ref": "SYN / WRD / NIT-15 / 2025-26", "date": "2026-02-20"},
        {"id": "PAY-3", "kind": "payment", "ref": None, "date": "2026-02-02",
         "basis": {"kind": "direct-purchase", "document": "SYN purchase file DP/2026/14"}},
        {"id": "PRJ-4", "kind": "project", "ref": "SYN/RDD/NIT-31/2025-26", "date": "2026-04-01"},
        {"id": "PAY-5", "kind": "payment", "ref": "SYN/HFW/NIT-40/2025-26", "date": "2026-01-15"},
    ]
    if drop_basis:
        del rows[2]["basis"]
    return deepcopy(rows)


def tender_windows():
    """B29.12 Prior bid windows found by the collector; NIT-40 opened only after its payment."""
    return deepcopy([
        {"ref": "SYN/PWD/DIV-2/NIT-12/2025-26", "opened": "2026-01-05", "closed": "2026-01-25"},
        {"ref": "SYN/WRD/NIT-15/2025-26", "opened": "2026-01-10", "closed": "2026-02-01"},
        {"ref": "SYN/HFW/NIT-40/2025-26", "opened": "2026-02-01", "closed": "2026-02-20"},
    ])


MI_OFFICE = "SYN Executive Engineer, Minor Irrigation Division Tumakuru"
MYS_OFFICE = "SYN Commissioner, City Corporation Mysuru"


def clippings(translated=False):
    """B29.13 Dated press leads; the change adds an English translated reprint of the Kannada item."""
    rows = [
        {"id": "C1", "publisher": "SYN Kannada Daily", "edition": "Bengaluru", "language": "kn",
         "item": "KD-2026-11-04-17", "translation_of": None, "syndicated_from": None, "office": MI_OFFICE,
         "quoted_date": "2026-11-03"},
        {"id": "C2", "publisher": "SYN English Herald", "edition": "Mysuru", "language": "en",
         "item": "EH-2026-11-05-05", "translation_of": None, "syndicated_from": None, "office": MYS_OFFICE,
         "quoted_date": "2026-11-04"},
    ]
    if translated:
        rows.append({"id": "C3", "publisher": "SYN English Herald", "edition": "Bengaluru", "language": "en",
                     "item": "EH-2026-11-05-09", "translation_of": "KD-2026-11-04-17", "syndicated_from": None,
                     "office": MI_OFFICE, "quoted_date": "2026-11-03"})
    return deepcopy(rows)


def issuer_notices():
    """B29.13 Signed issuer notices the leads are traced to."""
    return deepcopy([
        {"id": "IN-1", "office": MI_OFFICE, "date": "2026-11-03", "signed": True, "ref": "SYN/MID/TMK/NIT-22/2026-27"},
        {"id": "IN-2", "office": MYS_OFFICE, "date": "2026-11-04", "signed": True, "ref": "SYN/CCM/NIT-118/2026-27"},
    ])


VENDOR = "https://vendor-compare.invalid"
VENDOR_OWNER = "SYN vendor comparison service"
VENDOR_AT = "2026-11-20T12:00:00Z"


def vendor_leads(teaser=False):
    """B29.14 Vendor comparison leads naming uncovered buyers; the change swaps V1's result for a teaser."""
    rows = [
        {"id": "V1", "buyer": "SYN Taluk Panchayat Hunsur", "route": "https://hunsur-tp.invalid/notices",
         "resource": {"id": "vr-1", "url": VENDOR + "/authorised/r1", "owner": VENDOR_OWNER, "class": "comparison"},
         "confirmation": {"check": "IC-1", "result": "confirmed"}},
        {"id": "V2", "buyer": "SYN Town Panchayat Kollegal", "route": "https://kollegal-tp.invalid/tenders",
         "resource": {"id": "vr-2", "url": VENDOR + "/authorised/r2", "owner": VENDOR_OWNER, "class": "comparison"},
         "confirmation": None},
        {"id": "V3", "buyer": "SYN Zilla Panchayat Kodagu", "route": "https://kodagu-zp.invalid/notices",
         "resource": {"id": "vr-3", "url": VENDOR + "/authorised/r3", "owner": VENDOR_OWNER, "class": "comparison"},
         "confirmation": {"check": "IC-3", "result": "confirmed"}},
    ]
    if teaser:
        rows[0]["resource"]["url"] = VENDOR + "/teaser/r1"
        rows[0]["access"] = "subscriber-only"
    return deepcopy(rows)


def vendor_terms():
    """B29.14 Dated synthetic review terms: metadata review allowed on authorised results only."""
    return [{"id": "vendor-terms-1", "origin": VENDOR, "url": VENDOR + "/terms", "observed_at": "2026-11-01T00:00:00Z",
             "evidence": "synthetic review agreement", "rules": [
                 {"id": "review-authorised", "action": "metadata", "path": "/authorised/", "owner": VENDOR_OWNER,
                  "class": "comparison", "effect": "allow", "start": "2026-11-01T00:00:00Z",
                  "end": "2027-05-01T00:00:00Z"}]}]


def department_reports(submitted_link=False):
    """B29.15 Missing-department reports; the change replaces MDR-1's official website evidence with a submitted link."""
    rows = [
        {"id": "MDR-1", "office": "SYN Directorate of Inland Fisheries", "jurisdiction": "SYN-KA",
         "submitted_urls": ["https://inland-fisheries-tenders.invalid/list"],
         "website": {"url": "https://fisheries.ka-gov.invalid/tenders", "kind": "official"}},
        {"id": "MDR-2", "office": "SYN Sugarcane Development Commissionerate", "jurisdiction": "SYN-KA",
         "submitted_urls": [], "website": {"url": "https://sugarcane.ka-gov.invalid/notices", "kind": "official"}},
    ]
    if submitted_link:
        rows[0]["website"] = {"url": "https://fisheries-ka-tenders.invalid/index", "kind": "submitted"}
    return deepcopy(rows)


def gazette_entries():
    return deepcopy([{"office": "SYN Directorate of Inland Fisheries", "jurisdiction": "SYN-KA", "dated": "2026-05-10",
                      "notification": "SYN Gazette part IV-A 2026/311"}])


def directory_entries():
    return deepcopy([
        {"office": "SYN Directorate of Inland Fisheries", "jurisdiction": "SYN-KA", "edition": "2026-10-01",
         "parent": "SYN Department of Fisheries"},
        {"office": "SYN Sugarcane Development Commissionerate", "jurisdiction": "SYN-KA", "edition": "2026-10-01",
         "parent": "SYN Department of Agriculture"}])


PARENT_SITES = {"SYN-KA": {"host": "ka-gov.invalid", "verified": "SYN state web registry 2026-09"}}


def collector_finds(late=False):
    """B29-3 Timely collector finds for sampled buyers; `late` adds recoveries found after the draw closed."""
    rows = [{"buyer": "BY-04", "notice": "SYN/BY-04/NIT-4", "found_at": "2026-11-10T09:00"},
            {"buyer": "BY-06", "notice": "SYN/BY-06/NIT-2", "found_at": "2026-11-12T11:00"}]
    if late:
        rows += [{"buyer": "BY-09", "notice": "SYN/BY-09/NIT-1", "found_at": "2026-11-22T08:00"},
                 {"buyer": "BY-10", "notice": "SYN/BY-10/NIT-6", "found_at": "2026-11-25T16:00"}]
    return deepcopy(rows)


def group3(stress=False):
    """B29-3 All group-3 inputs; `stress` adds late recoveries and the five changed facts."""
    return {"frame": buyer_frame(), "exports": monitored_exports(), "quotas": dict(STRATUM_QUOTAS), "seed": DRAW_SEED,
            "closed_at": DRAW_CLOSED_AT, "late_finds": late_finds(stress), "finds": collector_finds(stress),
            "ledger": ledger_rows(stress), "windows": tender_windows(), "clippings": clippings(stress),
            "issuer_notices": issuer_notices(), "vendor_leads": vendor_leads(stress), "vendor_terms": vendor_terms(),
            "reports": department_reports(stress), "gazette": gazette_entries(), "directory": directory_entries(),
            "parents": deepcopy(PARENT_SITES)}


# ================================================================ group 4: marginal capture
def capture_sources(relabelled=False):
    """B29.16 Source map to upstream registers; mirrors point at the state register. `relabelled` adds a renamed copy."""
    rows = {"SYN-REG-STATE": {"upstream": None}, "SYN-REG-DIST": {"upstream": None},
            "SYN-MIRROR-1": {"upstream": "SYN-REG-STATE"}, "SYN-MIRROR-2": {"upstream": "SYN-REG-STATE"},
            "SYN-MIRROR-3": {"upstream": "SYN-MIRROR-2"}}
    if relabelled:
        rows["SYN-NEWS-FEED"] = {"upstream": "SYN-REG-STATE"}
    return deepcopy(rows)


def mirror_failures(same_outage=False):
    """B29.16 Failure reports; the change gives the three mirror failures one upstream outage ID."""
    ids = ("UO-1", "UO-1", "UO-1") if same_outage else ("UO-1", "UO-2", "UO-3")
    rows = [{"source": "SYN-MIRROR-1", "outage_id": ids[0], "first_seen": "2026-11-03T10:00"},
            {"source": "SYN-MIRROR-2", "outage_id": ids[1], "first_seen": "2026-11-03T10:20" if same_outage
             else "2026-11-05T09:00"},
            {"source": "SYN-MIRROR-3", "outage_id": ids[2], "first_seen": "2026-11-03T10:45" if same_outage
             else "2026-11-08T14:00"},
            {"source": "SYN-REG-DIST", "outage_id": "UO-9", "first_seen": "2026-11-04T08:00"}]
    return deepcopy(rows)


def bid_closes():
    """B29.17 Bid closing times (issuer local time)."""
    return {"BID-1": "2026-11-10T15:00", "BID-2": "2026-11-11T15:00", "BID-3": "2026-11-12T15:00",
            "BID-4": "2026-11-12T15:00", "BID-5": "2026-11-09T15:00"}


def route_observations(late_alt=False):
    """B29.17 First observations per route; the change moves ALT's first sight of BID-4 past its close."""
    rows = [{"route": "PRIMARY", "bid": "BID-1", "first_seen": "2026-11-02T09:00", "kind": "original"},
            {"route": "PRIMARY", "bid": "BID-2", "first_seen": "2026-11-03T09:00", "kind": "original"},
            {"route": "PRIMARY", "bid": "BID-3", "first_seen": "2026-11-04T09:00", "kind": "original"},
            {"route": "ALT", "bid": "BID-4", "first_seen": "2026-11-13T08:00" if late_alt else "2026-11-08T10:00",
             "kind": "original"},
            {"route": "ALT", "bid": "BID-2", "first_seen": "2026-11-03T11:00", "kind": "copy"},
            {"route": "ALT", "bid": "BID-5", "first_seen": "2026-11-15T12:00", "kind": "backfill"},
            {"route": "DIST", "bid": "BID-3", "first_seen": "2026-11-04T12:00", "kind": "original"}]
    return deepcopy(rows)


def active_buyers():
    return deepcopy([{"buyer": "BU-1", "status": "active"}, {"buyer": "BU-2", "status": "active"},
                     {"buyer": "BU-3", "status": "active"}, {"buyer": "BU-4", "status": "dormant"}])


def buyer_routes():
    return deepcopy([{"route": "R1", "buyer": "BU-1", "channel": "primary"},
                     {"route": "R2", "buyer": "BU-1", "channel": "local"},
                     {"route": "R3", "buyer": "BU-2", "channel": "local"}])


def event_evidence(drop_correction=False):
    """B29.18 Checked event evidence per route; the change removes BU-1's corrigendum evidence only."""
    rows = [{"route": "R1", "event": "invitation", "case": "SYN/BU-1/NIT-14", "verified": True},
            {"route": "R1", "event": "corrigendum", "case": "SYN/BU-1/CORR-3", "verified": True},
            {"route": "R2", "event": "invitation", "case": "SYN/BU-1/NIT-15", "verified": True},
            {"route": "R2", "event": "extension", "case": "SYN/BU-1/EXT-1", "verified": True},
            {"route": "R2", "event": "cancellation", "case": "SYN/BU-1/CAN-2", "verified": True},
            {"route": "R3", "event": "invitation", "case": "SYN/BU-2/NIT-3", "verified": True}]
    if drop_correction:
        rows = [r for r in rows if r["event"] != "corrigendum"]
    return deepcopy(rows)


def channel_gaps(low_cancellation=False):
    """B29.19 Uncovered channels with event history; the change adds one missed cancellation to the low-volume board."""
    rows = [
        {"channel": "CH-DUP", "volume": 900, "effort": 2,
         "events": [{"type": "duplicate", "verified": True, "week": "2026-W%02d" % w} for w in range(41, 47)]},
        {"channel": "CH-MID", "volume": 120, "effort": 5,
         "events": [{"type": "missed-invitation", "verified": True, "week": "2026-W45"}]},
        {"channel": "CH-LOW", "volume": 6, "effort": 1,
         "events": [{"type": "missed-invitation", "verified": False, "week": "2026-W44"}]},
    ]
    if low_cancellation:
        rows[2]["events"].append({"type": "missed-cancellation", "verified": True, "week": "2026-W47"})
    return deepcopy(rows)


def acquisition_specs():
    """B29.20 Exact needs for two difficult publishers (synthetic)."""
    return deepcopy({
        "SYN-PUB-PRINT": {"fields": ["issuer", "reference", "closing_date", "edition", "page"],
                          "territory": ["SYN-KA"], "permitted_use": "internal discovery and link-out",
                          "licence": "written licence for metadata", "refresh": "daily by 07:00 IST"},
        "SYN-PUB-ARCHIVE": {"fields": ["issuer", "reference", "corrigendum_date"], "territory": ["SYN-OD"],
                            "permitted_use": "internal audit only", "licence": "research licence",
                            "refresh": "weekly"}})


def group4(stress=False):
    """B29-4 All group-4 inputs; `stress` relabels a copy as a new feed and applies the five changed facts."""
    obs = route_observations(stress)
    if stress:
        obs += [{"route": "SYN-NEWS-FEED", "bid": b, "first_seen": "2026-11-0%dT09:30" % d, "kind": "original"}
                for b, d in (("BID-1", 2), ("BID-2", 3), ("BID-3", 4))]
    return {"sources": capture_sources(stress), "failures": mirror_failures(stress), "closes": bid_closes(),
            "observations": obs, "route_source": {"PRIMARY": "SYN-REG-STATE", "ALT": "SYN-REG-DIST",
                                                  "DIST": "SYN-MIRROR-1", "SYN-NEWS-FEED": "SYN-NEWS-FEED"},
            "buyers": active_buyers(), "routes": buyer_routes(), "evidence": event_evidence(stress),
            "gaps": channel_gaps(stress), "specs": acquisition_specs(), "ready": stress}


# ================================================================ group 5: close discovery gaps
def week_snapshot(week, moved=False):
    """B29.21 Weekly office snapshots keyed by stable office ID; the change moves OF-4 to a new publication URL."""
    base = {"OF-1": {"name": "SYN Zilla Parishad Engineering Cell", "route": "https://zp-engg.invalid/tenders",
                     "retired": None, "delegated_to": None},
            "OF-2": {"name": "SYN Town Improvement Trust", "route": "https://tit.invalid/notices", "retired": None,
                     "delegated_to": None},
            "OF-3": {"name": "SYN Minor Ports Office", "route": "https://minor-ports.invalid/tenders", "retired": None,
                     "delegated_to": None},
            "OF-4": {"name": "SYN Agricultural Marketing Board", "route": "https://agri-board.invalid/tenders",
                     "retired": None, "delegated_to": None}}
    if week == "2026-W47":
        base["OF-2"]["retired"] = "2026-11-18"
        base["OF-3"]["delegated_to"] = "OF-1"
        base["OF-5"] = {"name": "SYN Smart City Company", "route": "https://smart-city.invalid/procurement",
                        "retired": None, "delegated_to": None}
        if moved:
            base["OF-4"]["route"] = "https://agri-board-new.invalid/e-tenders"
    return {"week": week, "offices": deepcopy(base)}


FROZEN_AUDIT = {"audit": "SYN-AUD-2026-11", "frozen_at": "2026-11-16T00:00", "window": ["2026-11-01", "2026-11-15"],
                "found": ["B1", "B2", "B3", "B4"]}


def frozen_audit():
    return deepcopy(FROZEN_AUDIT)


def recovered_rows(after_deadline=False):
    """B29.22 Recovered records with actual first-seen times; the change inserts B6 first seen after its deadline."""
    rows = [{"bid": "B5", "first_seen": "2026-11-20T09:00", "deadline": "2026-11-28T17:00", "route": "SYN district board"},
            {"bid": "B2", "first_seen": "2026-11-21T10:00", "deadline": "2026-11-18T17:00", "route": "SYN press archive"}]
    if after_deadline:
        rows.append({"bid": "B6", "first_seen": "2026-11-30T10:00", "deadline": "2026-11-25T17:00",
                     "route": "SYN district board"})
    return deepcopy(rows)


SHARED_PUBLISHER = {"id": "SYN-STATE-PUB", "districts": ["D1", "D2", "D3", "D4"]}
REGIONAL_AT = "2026-11-20T00:00:00Z"
_BOARDS = {"D1": "https://d1-board.invalid", "D2": "https://d2-board.invalid", "D3": "https://d3-board.invalid"}


def shared_outage(wide=False):
    """B29.23 Outage of the shared state publisher; the change spreads the same outage across three districts."""
    return {"id": "OUT-77", "since": "2026-11-18T06:00", "districts": ["D1", "D2", "D3"] if wide else ["D1"]}


def regional_copies():
    """B29.23 Locally held regional copies with their origin; D3's board publishes no terms for them."""
    return [{"copy": "CP-%s" % d[1], "district": d, "origin": "SYN %s district board" % d, "captured_at": "2026-11-19",
             "resource": {"id": "cp-%s" % d.lower(), "url": url + "/notices/nit-%s" % d.lower(),
                          "owner": "SYN %s district board" % d, "class": "notice"}}
            for d, url in sorted(_BOARDS.items())]


def regional_terms():
    """B29.23 Dated synthetic terms allowing link and metadata on the D1 and D2 board notice paths."""
    return [{"id": "terms-%s" % d.lower(), "origin": _BOARDS[d], "url": _BOARDS[d] + "/terms",
             "observed_at": "2026-11-01T00:00:00Z", "evidence": "synthetic board terms",
             "rules": [{"id": "%s-%s" % (d.lower(), a), "action": a, "path": "/notices/", "owner": "SYN %s district board" % d,
                        "class": "notice", "effect": "allow", "start": "2026-11-01T00:00:00Z",
                        "end": "2027-05-01T00:00:00Z"} for a in ("link", "metadata")]}
            for d in ("D1", "D2")]


def defects():
    """B29.24 Repaired production defects with the known missed identifiers."""
    return deepcopy([{"id": "DEF-9", "repaired_at": "2026-11-10", "repaired_by": "builder-role", "known_ids": ["BID-77"]},
                     {"id": "DEF-4", "repaired_at": "2026-10-20", "repaired_by": "builder-role", "known_ids": ["BID-31"]}])


def fresh_windows():
    return deepcopy({"DEF-9": {"start": "2026-11-16", "end": "2026-11-29", "selected_by": "independent-reviewer-role"},
                     "DEF-4": {"start": "2026-10-26", "end": "2026-11-08", "selected_by": "independent-reviewer-role"}})


def fresh_samples(known_only=False, clean=False):
    """B29.24 Fresh window samples; the change replaces DEF-9's sample with the original missed notice."""
    rows = {"DEF-9": [{"bid": "BID-201", "published": "2026-11-17", "captured": True},
                      {"bid": "BID-202", "published": "2026-11-19", "captured": True},
                      {"bid": "BID-203", "published": "2026-11-24", "captured": True},
                      {"bid": "BID-204", "published": "2026-11-27", "captured": True}],
            "DEF-4": [{"bid": "BID-141", "published": "2026-10-28", "captured": True},
                      {"bid": "BID-142", "published": "2026-11-02", "captured": clean},
                      {"bid": "BID-143", "published": "2026-11-05", "captured": True}]}
    if known_only:
        rows["DEF-9"] = [{"bid": "BID-77", "published": "2026-11-18", "captured": True}]
    return deepcopy(rows)


CENTRAL = "CENTRAL"


def jurisdiction_edition():
    """B29.25 The B01 synthetic 28-state and eight-UT edition."""
    return b01_fixtures.jurisdictions()


def registers(cleared=None, full=False):
    """B29.25 Joined local, state and national register counts per jurisdiction; `cleared` blanks one confirmed count."""
    rows = {}
    for row in jurisdiction_edition()["rows"]:
        n = int(row["code"])
        rows[row["code"]] = {"confirmed_buyers": 20 + n, "verified_routes": 20 + n - (0 if full else n % 3),
                             "levels": ["local", "state"]}
    rows[CENTRAL] = {"confirmed_buyers": 120, "verified_routes": 120 if full else 101, "levels": ["national"]}
    if cleared:
        rows[cleared]["confirmed_buyers"] = None
    return deepcopy(rows)


RECONCILE_AS_OF = "2026-12-01"
NEXT_CHECK = "2027-01-15"


def group5(stress=False, resolved=False):
    """B29-5 Group-5 inputs; `resolved` gives every active body a verified route, `stress` applies the changed facts."""
    evidence = event_evidence()
    routes = buyer_routes()
    if resolved:
        routes.append({"route": "R4", "buyer": "BU-3", "channel": "local"})
        evidence += [{"route": "R4", "event": e, "case": "SYN/BU-3/%s-1" % e[:3].upper(), "verified": True}
                     for e in ("invitation", "corrigendum", "extension", "cancellation")]
        evidence += [{"route": "R3", "event": e, "case": "SYN/BU-2/%s-1" % e[:3].upper(), "verified": True}
                     for e in ("corrigendum", "extension", "cancellation")]
    return {"buyers": active_buyers(), "routes": routes, "evidence": evidence,
            "prev": week_snapshot("2026-W46"), "curr": week_snapshot("2026-W47", stress),
            "audit": frozen_audit(), "recovered": recovered_rows(stress),
            "outage": None if resolved else shared_outage(stress), "copies": regional_copies(),
            "terms": regional_terms(), "defects": defects(), "windows": fresh_windows(),
            "samples": fresh_samples(stress, clean=resolved), "edition": jurisdiction_edition(),
            "registers": registers("10" if stress else None, full=resolved)}


# ================================================================ exit
EXIT_AS_OF = "2026-12-01"


def repair_orders(revert_rename=False):
    """B29-exit Repairs: a dated rename order resolving O6 to O8; `revert_rename` withdraws only that channel's repair."""
    return [] if revert_rename else [{"order": "SYN rename order BDO/2026/5", "from": ["O6"], "to": ["O8"],
                                      "effective": "2026-11-25"}]


def exit_fixture(revert_recovery=False, revert_rename=False, cleared=None):
    """B29-exit Frozen registers, the omission scan, repairs and the 36-jurisdiction reconciliation."""
    g3 = group3()
    g3["finds"] = collector_finds(late=True)
    g3["late_finds"] = late_finds(new_rural=True)
    if revert_recovery:
        g3["finds"] = [f for f in g3["finds"] if f["buyer"] != "BY-10"]
    return {"as_of": EXIT_AS_OF, "next_check": NEXT_CHECK, "g1": group1(), "g2": group2(), "g3": g3,
            "roster_after": roster_after(rename_without_order=True), "repair_orders": repair_orders(revert_rename),
            "weeks": (week_snapshot("2026-W46"), week_snapshot("2026-W47")), "audit": frozen_audit(),
            "recovered": recovered_rows(), "edition": jurisdiction_edition(), "registers": registers(cleared)}
