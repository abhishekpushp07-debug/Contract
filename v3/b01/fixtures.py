"""B01 synthetic fixtures modelled on the phase spec's own examples; none of these records were observed."""
SYNTHETIC = True

# ---------------------------------------------------------------- group 1


def cabinet_scan():
    rows = [{"no": n, "ministry": "MIN-%02d" % ((n - 1) // 3 + 1), "legal_id": "LA-%03d" % n,
             "title": "Synthetic department %d" % n} for n in range(1, 95)]
    return {"edition": "2026-01-15", "synthetic": True, "entries": rows}


def cabinet_amendments():
    return [{"order": "AMD-2026-01", "no": 17, "ministry": "MIN-07", "from": "2026-03-01"}]


OVERLAPPING_ORDER = {"order": "AMD-2026-02", "no": 17, "ministry": "MIN-09", "from": "2026-02-01", "to": "2026-06-30"}


def host_listings():
    return [{"listing_id": "L1", "host": "cppp.invalid", "legal_id": "LA-017", "label": "Department Seventeen"},
            {"listing_id": "L2", "host": "gem.invalid", "legal_id": "LA-017", "label": "DEPT. SEVENTEEN"},
            {"listing_id": "L3", "host": "cppp.invalid", "legal_id": "LA-018", "label": "Department Eighteen"},
            {"listing_id": "L4", "host": "state.invalid", "legal_id": "LA-999", "label": "Unknown body"}]


def offices():
    return [{"office_id": "OFF-M06-D1", "ministry": "MIN-06", "unit": "Purchase division 1", "source": "directory p4"},
            {"office_id": "OFF-M06-D2", "ministry": "MIN-06", "unit": "Purchase division 2", "source": "directory p4"},
            {"office_id": "OFF-M08-D1", "ministry": "MIN-08", "unit": "Stores division", "source": "directory p9"}]


def office_routes():
    return [{"office_id": "OFF-M06-D1", "portal_id": "cppp", "account": "m06-d1", "from": "2025-01-01"},
            {"office_id": "OFF-M06-D2", "portal_id": "cppp", "account": "m06-d2", "from": "2025-01-01"},
            {"office_id": "OFF-M08-D1", "portal_id": "gem", "account": "m08-d1", "from": "2025-01-01"}]


def office_notices():
    return [{"notice_id": "N1", "portal_id": "cppp", "account": "m06-d1", "date": "2026-05-01"},
            {"notice_id": "N2", "portal_id": "cppp", "account": "m06-d2", "date": "2026-05-02"},
            {"notice_id": "N3", "portal_id": "cppp", "account": None, "date": "2026-05-03"},
            {"notice_id": "N4", "portal_id": "gem", "account": "m08-d1", "date": "2026-05-04"}]


def body_registry():
    return [{"body_id": "SB-01", "name": "Synthetic Statutory Authority One", "kind": "statutory"},
            {"body_id": "SB-02", "name": "Synthetic Autonomous Council", "kind": "autonomous"},
            {"body_id": "SB-03", "name": "Synthetic Research Board", "kind": "autonomous"}]


def body_directories():
    return [{"ministry": "MIN-06", "page": "https://min06.invalid/directory#bodies", "entries": [
                {"entry": "4.1", "name": "Synthetic Statutory Authority One", "legal_basis": "Synthetic Act 2001 s.3"},
                {"entry": "4.2", "name": "Synthetic  autonomous council", "legal_basis": "Society registration (synthetic)"},
                {"entry": "4.3", "name": "Synthetic Heritage Trust", "legal_basis": "Trust deed (synthetic)"}]},
            {"ministry": "MIN-08", "page": "https://min08.invalid/directory", "entries": [
                {"entry": "2.1", "name": "Synthetic Research Board", "legal_basis": ""}]}]


def body_profiles():
    return [{"profile_id": "P-cppp-11", "portal": "cppp", "body_id": "SB-02", "name": "Synthetic Autonomous Council"},
            {"profile_id": "P-gem-7", "portal": "gem", "body_id": "SB-04", "name": "Synthetic Port Trust"}]


def institute_nits():
    return [{"nit_id": "NIT-IX-04", "ref": "IX/ENG/2026/04", "contracting_party": "INST-IX",
             "signatory": "Registrar, Synthetic Institute X"},
            {"nit_id": "NIT-IY-09", "ref": "IY/EST/2026/09", "contracting_party": "INST-IY",
             "signatory": "Director, Synthetic Institute Y"}]


def ministry_copies():
    return [{"copy_id": "CP-ED-1", "ref": "IX/ENG/2026/04", "host": "min-ed.invalid", "funding_ministry": "MIN-ED",
             "signatory": "Registrar, Synthetic Institute X"},
            {"copy_id": "CP-ED-2", "ref": "IY/EST/2026/09", "host": "min-ed.invalid", "funding_ministry": "MIN-ED",
             "signatory": "Registrar, Synthetic Institute Y"}]


def telangana_entities():
    """Wave 14 B01.05 teaching input: buyer A renamed from X to Y on 1 July; a separate platform operator."""
    return [{"legal_key": "TG-LEGAL-0001", "role": "purchasing-office", "aliases": [
                {"name": "Synthetic Water Board X", "from": "2015-04-01", "to": "2021-07-01", "order": "establishment"},
                {"name": "Synthetic Water Authority Y", "from": "2021-07-01", "to": None,
                 "order": "rename order dated 2021-07-01 (synthetic)"}]},
            {"legal_key": "TG-LEGAL-OP", "role": "platform-operator", "aliases": [
                {"name": "Synthetic eProcurement Operator", "from": "2014-01-01", "to": None, "order": "operator"}]}]


REUSED_NAME_BODY = {"legal_key": "TG-LEGAL-0099", "role": "purchasing-office", "aliases": [
    {"name": "Synthetic Water Board X", "from": "2026-07-01", "to": None, "order": "unrelated body (synthetic)"}]}


def telangana_notices():
    return {"old": {"printed_name": "Synthetic Water Board X", "date": "2020-11-03"},
            "renamed": {"printed_name": "Synthetic Water Authority Y", "date": "2022-02-10"},
            "operator": {"printed_name": "Synthetic eProcurement Operator", "date": "2022-03-01"},
            "spelling": {"printed_name": "Synthetic Water Board-X", "date": "2020-11-03"},
            "later": {"printed_name": "Synthetic Water Board X", "date": "2026-08-14"}}


# ---------------------------------------------------------------- group 2
STATES = ("Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
          "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
          "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
          "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal")
UTS = ("Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi",
       "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry")
JURISDICTION_EDITION = "JUR-EDITION-2026-12-01-synthetic"


def jurisdictions():
    """Synthetic two-digit text codes in list order; real codes come from the official edition."""
    rows = [{"code": "%02d" % (i + 1), "name": name, "type": "State", "edition": JURISDICTION_EDITION}
            for i, name in enumerate(STATES)]
    rows += [{"code": "%02d" % (len(STATES) + i + 1), "name": name, "type": "UT", "edition": JURISDICTION_EDITION}
             for i, name in enumerate(UTS)]
    return {"edition": JURISDICTION_EDITION, "synthetic": True, "rows": rows}


def lgd_snapshot():
    rows = [{"code": "LB-2001", "level": "urban", "name": "Oldpur Nagar Panchayat", "start": "2010-01-01"},
            {"code": "LB-2002", "level": "urban", "name": "Riverton Municipality", "start": "2010-01-01"},
            {"code": "VP-3001", "level": "panchayat", "name": "Kheri Gram Panchayat", "start": "2010-01-01"},
            {"code": "VP-3002", "level": "panchayat", "name": "Pipra Gram Panchayat", "start": "2010-01-01"},
            {"code": "VP-3003", "level": "panchayat", "name": "Old Ganj Gram Panchayat", "start": "2010-01-01",
             "closed_on": "2024-01-01"}]
    return {"as_of": "2026-12-01", "synthetic": True, "rows": rows}


def lgd_changes():
    return [{"code": "LB-2001", "old": "Oldpur Nagar Panchayat", "new": "Newpur Nagar Panchayat",
             "effective": "2025-04-01", "record": "LGD change 2025/114 (synthetic)"}]


def tn_rosters():
    """Wave 14 B01.08 teaching input: one corporation omitted from the department list, one Chennai row."""
    departments = [
        {"entity_id": "TN-D-ENERGY", "kind": "department", "name": "Synthetic Energy Department", "acronym": "SED",
         "verified": True},
        {"entity_id": "TN-D-TRANSPORT", "kind": "department", "name": "Synthetic Transport Department",
         "acronym": "STD", "verified": True},
        {"entity_id": "TN-C-GEN", "kind": "corporation", "name": "Synthetic Generation Corporation",
         "acronym": "SGC", "verified": True},
        {"entity_id": None, "kind": "department", "name": "Synthetic Fisheries Cell", "verified": False}]
    enterprises = [
        {"entity_id": "TN-C-GEN", "kind": "corporation", "name": "Synthetic Generation Corpn.", "acronym": "SGC",
         "verified": True},
        {"entity_id": "TN-C-DIST", "kind": "corporation", "name": "Synthetic Distribution Corporation",
         "acronym": "SDC", "verified": True},
        {"entity_id": "TN-B-METRO", "kind": "board", "name": "Synthetic Metro Water Board", "acronym": "SMW",
         "verified": True, "district": "Chennai"}]
    boards = [{"entity_id": "TN-B-WATER", "kind": "board", "name": "Synthetic Water Board", "acronym": "SWB",
               "verified": True}]
    return [{"roster": "departments", "rows": departments}, {"roster": "enterprises", "rows": enterprises},
            {"roster": "boards", "rows": boards}]


TN_EXCLUSIONS = ("Chennai",)
SAME_ACRONYM_BOARD = {"entity_id": "TN-B-SED", "kind": "board", "name": "Synthetic Energy Development Board",
                      "acronym": "SED", "verified": True}


def tn_utility():
    bodies = [{"body_id": "TN-U-OLD", "start": "1957-07-01", "end": "2010-11-01", "scopes": ["gen", "dist"]},
              {"body_id": "TN-C-GEN", "start": "2010-11-01", "scopes": ["gen"]},
              {"body_id": "TN-C-DIST", "start": "2010-11-01", "scopes": ["dist"]}]
    edges = [{"predecessor": "TN-U-OLD", "successor": "TN-C-GEN", "effective": "2010-11-01"},
             {"predecessor": "TN-U-OLD", "successor": "TN-C-DIST", "effective": "2010-11-01"}]
    notices = [{"notice_id": "TN-N-2009", "owner": "TN-U-OLD", "date": "2009-06-01"},
               {"notice_id": "TN-N-2010", "owner": "TN-U-OLD", "date": "2010-10-15"},
               {"notice_id": "TN-N-2026", "owner": "TN-C-DIST", "date": "2026-03-01"}]
    return bodies, edges, notices


def local_rows():
    return [{"code": "D-101", "level": "district", "name": "Synthetic District D"},
            {"code": "TC-201", "level": "urban", "parent": "D-101", "name": "Synthetic Town Council"},
            {"code": "GP-301", "level": "panchayat", "parent": "D-101", "name": "Synthetic Panchayat One"},
            {"code": "GP-302", "level": "panchayat", "parent": "D-101", "name": "Synthetic Panchayat Two"}]


def local_links():
    return [{"lgd_code": "D-101", "buyer_id": "BUY-D101"}, {"lgd_code": "TC-201", "buyer_id": "BUY-TC201"},
            {"lgd_code": "GP-302", "buyer_id": "BUY-GP302"}]


def local_routes():
    return [{"publisher_code": "D-101", "for_code": "D-101"}, {"publisher_code": "D-101", "for_code": "TC-201"},
            {"publisher_code": "D-101", "for_code": "GP-301"}]


def split_authority():
    bodies = [{"body_id": "AUTH-P", "start": "2001-01-01", "end": "2026-04-01", "scopes": ["Z1", "Z2"]},
              {"body_id": "AUTH-S1", "start": "2026-04-01", "scopes": ["Z1"]},
              {"body_id": "AUTH-S2", "start": "2026-04-01", "scopes": ["Z2"]}]
    edges = [{"predecessor": "AUTH-P", "successor": "AUTH-S1", "effective": "2026-04-01"},
             {"predecessor": "AUTH-P", "successor": "AUTH-S2", "effective": "2026-04-01"}]
    notices = [{"notice_id": "N-P-2025", "owner": "AUTH-P", "date": "2025-09-01"},
               {"notice_id": "N-P-2026", "owner": "AUTH-P", "date": "2026-03-20"},
               {"notice_id": "N-S1-2026", "owner": "AUTH-S1", "date": "2026-04-20"}]
    return bodies, edges, notices


# ---------------------------------------------------------------- group 3
BSPGCL_REF = "06/PR/BSPGCL/2026"


def source_copies():
    """Wave 14 B01.11 teaching input: one Assam item on two hosts, an Odisha item sharing the reference, BSPGCL times."""
    assam = {"issuer": "AS-PWD-ROADS", "office": "EE-Division-3", "year": 2026, "ref": "2026/118",
             "package": "PKG-2", "lot": "L1", "event": "invitation"}
    odisha = dict(assam, issuer="OD-WRD", office="EE-Cuttack")
    bspgcl = {"issuer": "BSPGCL", "office": "Corporate office", "year": 2026, "ref": BSPGCL_REF,
              "package": "-", "lot": "-", "event": "invitation"}
    return [
        dict(assam, copy_id="C-AS-1", url="https://assam-portal.invalid/notice/118", copy_language="en",
             cited={"language": {"value": "en", "cite": "NIT header"},
                    "territory": {"value": "Assam: Kamrup district", "cite": "NIT clause 2 worksite"}}),
        dict(assam, copy_id="C-AS-2", url="https://second-portal.invalid/view/118", copy_language="en", cited={}),
        dict(odisha, copy_id="C-OD-1", url="https://odisha-portal.invalid/t/118", copy_language="or",
             cited={"language": {"value": "or", "cite": "NIT header"},
                    "territory": {"value": "Odisha: Cuttack district", "cite": "NIT clause 1"}}),
        dict(bspgcl, copy_id="C-BS-1", url="https://bspgcl.invalid/pr06", copy_language="en", cited={},
             closing={"value": "2026-12-22 16:00 IST", "captured_at": "2026-12-10T08:00:00Z"}),
        dict(bspgcl, copy_id="C-BS-2", url="https://eproc2.invalid/pr06", copy_language="en", cited={},
             closing={"value": "2026-12-22 17:00 IST", "captured_at": "2026-12-11T08:00:00Z"})]


def hindi_mirror():
    copy = next(c for c in source_copies() if c["copy_id"] == "C-AS-1")
    return dict(copy, copy_id="C-AS-HI", url="https://national-portal.invalid/hi/118", copy_language="hi",
                cited={}, portal_scope="national")


def upstream_sources():
    return {"REG-STATE": {"domain": "state-register.invalid", "upstream": None},
            "FEED-P": {"domain": "portal.invalid", "upstream": "REG-STATE"},
            "CORR-P": {"domain": "portal.invalid", "upstream": "REG-STATE"},
            "MIRROR-1": {"domain": "mirror-one.invalid", "upstream": "FEED-P"},
            "MIRROR-2": {"domain": "mirror-two.invalid", "upstream": "FEED-P"},
            "BOARD-D": {"domain": "district-board.invalid", "upstream": None},
            "GAZ-B": {"domain": "gazette.invalid", "upstream": None},
            "CDN-X": {"domain": "cdn-elsewhere.invalid", "upstream": "FEED-P"}}


def check_buyers():
    return [{"buyer": "B-1", "primary": "FEED-P", "correction": "CORR-P", "check": "BOARD-D"},
            {"buyer": "B-2", "primary": "MIRROR-1", "correction": None, "check": "MIRROR-2"},
            {"buyer": "B-3", "primary": "FEED-P", "correction": "CORR-P", "check": "GAZ-B"}]


AP_ORIGIN = "https://ap-export.invalid"


def ap_rights_panel(one_time_export=False):
    """Wave 14 B01.13 teaching input: extraction granted for the listing; no reuse or recurring grant."""
    rules = [{"id": "x1", "action": "extract", "path": "/listing/", "owner": "AP-DEPT", "class": "notice",
              "effect": "allow", "start": "2026-01-01T00:00:00Z", "end": "2027-01-01T00:00:00Z"}]
    if one_time_export:
        rules.append({"id": "once", "action": "retrieve", "path": "/export/", "owner": "AP-DEPT", "class": "export",
                      "effect": "allow", "start": "2026-09-01T00:00:00Z", "end": "2026-09-02T00:00:00Z"})
    return {"snapshots": [{"id": "ap-terms-1", "origin": AP_ORIGIN, "url": AP_ORIGIN + "/terms",
                           "observed_at": "2026-08-15T09:00:00Z", "evidence": "synthetic terms snapshot",
                           "robots": {"url": AP_ORIGIN + "/robots.txt", "disallow": []}, "rules": rules}],
            "resources": [{"id": "export-sample", "url": AP_ORIGIN + "/export/sample.csv", "owner": "AP-DEPT",
                           "class": "export"},
                          {"id": "listing", "url": AP_ORIGIN + "/listing/APEP-SYN-0001", "owner": "AP-DEPT",
                           "class": "notice"}]}


AP_RUNS = ["2026-09-01T06:00:00Z", "2026-09-02T06:00:00Z", "2026-09-03T06:00:00Z"]
AP_LISTING = {"ref": "APEP-SYN-0001", "deposit_alternatives": ["EMD by bank guarantee (synthetic)",
                                                             "EMD by online payment (synthetic)"]}


def gap_candidates():
    return [{"id": "nhai-direct", "url": "https://nhai-direct.invalid/tenders", "kind": "direct-buyer",
             "terms_url": "https://nhai-direct.invalid/terms"},
            {"id": "local-gap-district", "url": "https://district-board.invalid/tenders", "kind": "district",
             "terms_url": "https://district-board.invalid/terms"},
            {"id": "local-gap-municipal", "url": "https://municipal.invalid/tenders", "kind": "municipal",
             "terms_url": "https://municipal.invalid/terms"}]


def amendment_buyers():
    return [{"buyer": "B-CLAUSE"}, {"buyer": "B-OBS"}, {"buyer": "B-NONE"}]


def amendment_routes():
    return {("B-CLAUSE", "invitation"): {"verified": True, "url": "https://p1.invalid/tenders/list"},
            ("B-CLAUSE", "amendment"): {"support": "clause", "cite": "ITB clause 8.2 (synthetic)",
                                        "url": "https://p1.invalid/corrigenda",
                                        "resolves_to": "https://p1.invalid/corrigenda"},
            ("B-OBS", "invitation"): {"verified": True, "url": "https://p2.invalid/tenders/list"},
            ("B-OBS", "amendment"): {"support": "observed-correction", "cite": "observed correction (synthetic)",
                                     "url": "https://p2.invalid/corr", "resolves_to": "https://p2.invalid/corr"},
            ("B-NONE", "invitation"): {"verified": True, "url": "https://p3.invalid/tenders/list"}}


def clippings():
    return [{"clip_id": "CL-1", "edition": "Patna", "district": "Patna", "issue_date": "2026-11-03",
             "pr": "PR 4512/2026", "issuer": "BR-RWD-PATNA", "bid_ref": "RWD/PAT/2026/77"},
            {"clip_id": "CL-2", "edition": "Gaya", "district": "Gaya", "issue_date": "2026-11-04",
             "pr": "PR 4512/2026", "issuer": "BR-RWD-PATNA", "bid_ref": "RWD/PAT/2026/77"},
            {"clip_id": "CL-3", "edition": "Patna", "district": "Patna", "issue_date": "2026-11-03",
             "pr": "PR 4513/2026", "issuer": "BR-UDD", "bid_ref": "UDD/2026/12"}]


SECOND_DISTRICT_CLIP = {"clip_id": "CL-4", "edition": "Gaya", "district": "Gaya", "issue_date": "2026-11-05",
                        "pr": "PR 4512/2026", "issuer": "BR-RWD-GAYA", "bid_ref": "RWD/GAY/2026/31"}


# ---------------------------------------------------------------- group 4
def contracts():
    return [{"contract_id": "C-W-1", "clauses": [
                {"clause": "2.1", "kind": "works", "principal": True, "value": 120000000},
                {"clause": "6.4", "kind": "supplies", "value": 3000000}]},
            {"contract_id": "C-S-1", "clauses": [{"clause": "1.2", "kind": "services", "principal": True}]}]


HIGH_VALUE_SUPPLY = {"clause": "6.9", "kind": "supplies", "value": 250000000}


def stages():
    return [{"stage_id": "S-EOI", "project_id": "PRJ-77", "type": "EOI", "eligibility": {"turnover_cr": 50},
             "window": {"open": "2026-02-01", "close": "2026-02-20"}},
            {"stage_id": "S-RFQ", "project_id": "PRJ-77", "type": "RFQ", "follows": "S-EOI",
             "eligibility": {"turnover_cr": 50, "similar_works": 2},
             "window": {"open": "2026-03-01", "close": "2026-03-25"}},
            {"stage_id": "S-RFP", "project_id": "PRJ-77", "type": "RFP", "follows": "S-RFQ",
             "eligibility": {"turnover_cr": 50, "bid_security_lakh": 20},
             "window": {"open": "2026-05-01", "close": "2026-06-10"}}]


def scope_notices():
    return [{"notice_id": "N-OPEN", "title": "Construction of drains", "payer": "government",
             "payee": "contractor", "participation": "open", "verified": True, "stage_id": "S-RFP"},
            {"notice_id": "N-AUCTION", "title": "E-auction of scrap", "payer": "bidder", "payee": "government",
             "participation": "open", "verified": True},
            {"notice_id": "N-SELLER", "title": "Limited enquiry", "payer": "government", "payee": "seller",
             "participation": "registered-sellers-only", "verified": True}]


ASSET_SALE = {"notice_id": "N-SALE", "title": "Tender for sale of surplus land parcel", "payer": "bidder",
              "payee": "government", "participation": "open", "verified": True}


def framework_parent():
    return {"agreement_no": "FA-2026-03", "type": "framework", "term": {"start": "2026-01-01", "end": "2027-01-01"},
            "scope": "Synthetic stationery rate contract"}


def calloffs():
    return [{"order_id": "CO-1", "agreement_no": "FA-2026-03", "delivery": "2026-03-10"},
            {"order_id": "CO-2", "agreement_no": "FA-2026-03", "delivery": "2026-08-01"},
            {"order_id": "CO-X", "agreement_no": "FA-2025-09", "delivery": "2026-04-01"}]


LATE_CALLOFF = {"order_id": "CO-3", "agreement_no": "FA-2026-03", "delivery": "2027-02-15"}


def scope_rows():
    return [{"family": "works", "included": True, "rationale": "core procurement"},
            {"family": "supplies", "included": True, "rationale": "core procurement"},
            {"family": "services", "included": True, "rationale": "core procurement"},
            {"family": "auctions-disposals", "included": False, "rationale": "government receives payment"},
            {"family": "seller-only-enquiries", "included": False, "rationale": "not open to any contractor"},
            {"family": "lease:premises", "included": False, "rationale": "no verified route yet"}]


# ---------------------------------------------------------------- group 5
def denominators():
    rows = [{"jurisdiction": "BR", "buyer": "BR-B1", "office": "BR-O1", "channel": "CH-1"},
            {"jurisdiction": "BR", "buyer": "BR-B1", "office": "BR-O2", "channel": "CH-1"},
            {"jurisdiction": "BR", "buyer": "BR-B2", "office": "BR-O3", "channel": "CH-2"},
            {"jurisdiction": "BR", "buyer": "BR-B3", "office": "BR-O4", "channel": "CH-3"},
            {"jurisdiction": "BR", "buyer": "BR-DEPT-UNKNOWN", "status": "unresolved"},
            {"jurisdiction": "AP", "buyer": "AP-B1", "office": "AP-O1", "channel": "CH-A1"}]
    return rows


def observations():
    """CH-3 is blocked and therefore absent from observation."""
    return [{"obs_id": "o1", "channel": "CH-1", "ok": True}, {"obs_id": "o2", "channel": "CH-2", "ok": True},
            {"obs_id": "o3", "channel": "CH-A1", "ok": True}]


HEALTH_AT = "2026-12-01T10:00:00Z"


def health_panel(file_end="2027-01-01T00:00:00Z"):
    def rule(rid, origin, action, path, cls, end="2027-01-01T00:00:00Z", **extra):
        return dict({"id": rid, "action": action, "path": path, "owner": "OWNER", "class": cls, "effect": "allow",
                     "start": "2026-01-01T00:00:00Z", "end": end}, **extra)
    br, ap = "https://route-br.invalid", "https://route-ap.invalid"
    snap = lambda sid, origin, rules: {"id": sid, "origin": origin, "url": origin + "/terms",
                                       "observed_at": "2025-12-01T00:00:00Z", "evidence": "synthetic terms",
                                       "robots": {"url": origin + "/robots.txt", "disallow": []}, "rules": rules}
    return {"snapshots": [
                snap("br1", br, [rule("inv", br, "listing", "/tenders/", "notice", min_minutes=60),
                                 rule("corr", br, "listing", "/corrigenda/", "notice", min_minutes=30),
                                 rule("award", br, "listing", "/awards/", "notice", min_minutes=1440),
                                 rule("file", br, "retrieve", "/files/", "attachment", end=file_end)]),
                snap("ap1", ap, [rule("inv", ap, "listing", "/tenders/", "notice", min_minutes=60)])],
            "resources": [{"id": "br-inv", "url": br + "/tenders/list", "owner": "OWNER", "class": "notice"},
                          {"id": "br-file", "url": br + "/files/doc.pdf", "owner": "OWNER", "class": "attachment"},
                          {"id": "br-corr", "url": br + "/corrigenda/list", "owner": "OWNER", "class": "notice"},
                          {"id": "br-award", "url": br + "/awards/list", "owner": "OWNER", "class": "notice"},
                          {"id": "ap-inv", "url": ap + "/tenders/list", "owner": "OWNER", "class": "notice"}]}


def health_routes():
    br = {"route": "R-BR", "events": {"invitation": {"resource": "br-inv", "interval_minutes": 60},
                                      "file": {"resource": "br-file", "interval_minutes": 1440},
                                      "correction": {"resource": "br-corr", "interval_minutes": 30},
                                      "award": {"resource": "br-award", "interval_minutes": 1440}}}
    ap = {"route": "R-AP", "events": {"invitation": {"resource": "ap-inv", "interval_minutes": 60}}}
    checks = {"R-BR": [{"event": "invitation", "ok": True, "minutes_before": 20},
                       {"event": "file", "ok": True, "minutes_before": 300},
                       {"event": "award", "ok": True, "minutes_before": 3000}],
              "R-AP": [{"event": "invitation", "ok": True, "minutes_before": 45}]}
    return br, ap, checks


PRIORITY_ORIGINAL = ("CPWD", "GEM", "RAILWAYS-IREPS-UNITS", "NHAI-DIRECT", "BIHAR-EPROC2", "AP")  # cohort tags assumed


def priority_manifest():
    """Membership from the spec's Pass line; the six/seven cohort split is a synthetic placeholder."""
    from v3.b01.coverage import PRIORITY
    return {"dated": "2026-12-01", "synthetic_cohorts": True,
            "members": [{"id": p, "cohort": "original" if p in PRIORITY_ORIGINAL else "added"} for p in PRIORITY]}


TODAY = "2026-12-14"


def issues():
    from v3.b01.coverage import PRIORITY
    rows = [{"issue_id": "I-OFF-AMB-7", "route": None, "office": "OFF-AMB-7",
             "candidates": ["BUY-CANDIDATE-1", "BUY-CANDIDATE-2"],
             "evidence_gap": "two legal parents claim the office", "investigator": "desk:central-roster",
             "next_review": "2026-12-20"}]
    for target in PRIORITY:
        rows.append({"issue_id": "I-R-" + target, "route": target, "office": None,
                     "candidates": [target.lower() + ":primary"], "evidence_gap": "route gaps not yet evidenced",
                     "investigator": "desk:" + target.lower(),
                     "next_review": "2026-12-01" if target == "GEM" else "2026-12-28"})
    return rows


OUTAGE_AT = "2026-12-15T06:00:00Z"
FALLBACK_ORIGIN = "https://fallback.invalid"


def rehearsal(expire=None):
    from v3.b01.coverage import PRIORITY
    rules, resources, targets = [], [], []
    for target in PRIORITY:
        slug = target.lower()
        end = "2026-12-10T00:00:00Z" if target == expire else "2027-06-30T00:00:00Z"
        rules.append({"id": "fb-" + slug, "action": "link", "path": "/" + slug + "/", "owner": target,
                      "class": "notice", "effect": "allow", "start": "2026-01-01T00:00:00Z", "end": end})
        resources.append({"id": "fb-" + slug, "url": FALLBACK_ORIGIN + "/" + slug + "/list", "owner": target,
                          "class": "notice"})
        targets.append({"target": target, "primary": {"route": slug + ":primary", "root": "ROOT-" + target},
                        "check": {"route": slug + ":independent", "root": "ROOT-" + target + "-INDEP"},
                        "fallback": {"action": "link", "resource": "fb-" + slug, "due": "2026-12-31"}})
    panel = {"snapshots": [{"id": "fb1", "origin": FALLBACK_ORIGIN, "url": FALLBACK_ORIGIN + "/terms",
                            "observed_at": "2025-12-01T00:00:00Z", "evidence": "synthetic terms", "rules": rules}],
             "resources": resources}
    return panel, targets


def coverage_inventory():
    """F35-shaped example: 100 confirmed buyers, 82 verified, one department of unknown status."""
    rows = [{"jurisdiction": "XX", "buyer": "BX-%03d" % n, "office": "OX-%03d" % n, "channel": "CX-%03d" % n}
            for n in range(1, 101)]
    rows.append({"jurisdiction": "XX", "buyer": "BX-DEPT-UNKNOWN", "status": "unresolved"})
    return rows, ["BX-%03d" % n for n in range(1, 83)]


def exit_matrix():
    from v3.b01.coverage import PRIORITY
    buyers = [{"buyer": t} for t in PRIORITY]
    routes = {}
    for t in PRIORITY:
        routes[(t, "invitation")] = {"verified": True, "url": "https://%s.invalid/list" % t.lower()}
        if t in ("CPWD", "BIHAR-EPROC2"):
            routes[(t, "amendment")] = {"support": "clause", "cite": "synthetic clause",
                                        "url": "https://%s.invalid/corr" % t.lower(),
                                        "resolves_to": "https://%s.invalid/corr" % t.lower()}
    return buyers, routes
