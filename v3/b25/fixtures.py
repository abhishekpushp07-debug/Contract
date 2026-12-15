"""B25 synthetic fixtures modelled on the phase examples; no value here was observed on a real portal."""
SYNTHETIC = True

# ---------------------------------------------------------------- group 1: Karnataka
WINDOW = {"start": "2026-11-01", "end": "2026-11-30"}
KA_ROUTES = [{"route": "KA-R1", "department": "KA-PWD", "system": "KPPP", "period": "current"},
             {"route": "KA-R2", "department": "KA-RDPR", "system": "KPPP", "period": "current"},
             {"route": "KA-R3", "department": "KA-PWD", "system": "legacy-eproc", "period": "legacy"},
             {"route": "KA-R4", "department": "KA-BWSSB", "system": "department-system", "period": "current"}]


def ka_records(shell=False):
    # The shell carries the date of the invitation it replaces, so a missing date is not what refuses it.
    first = ({"route": "KA-R1", "kind": "landing-page", "url": "https://kppp.invalid/", "title": "Portal home",
              "published_on": "2026-11-04"} if shell else
             {"route": "KA-R1", "kind": "invitation", "tender_id": "SYN-KPPP-2026-PWD-0418",
              "published_on": "2026-11-04"})
    return [first,
            {"route": "KA-R2", "kind": "invitation", "tender_id": "SYN-KPPP-2026-RDPR-0233",
             "published_on": "2026-11-06"},
            {"route": "KA-R3", "kind": "archive-index", "complete": True, "through": "2024-03-31"},
            {"route": "KA-R4", "kind": "invitation", "tender_id": "SYN-BWSSB/CE/2026-27/41",
             "published_on": "2026-11-05"}]


KA_INVITATIONS = [{"tender_id": "SYN-KPPP-2026-PWD-0418", "buyer": "KA-PWD-DIV-HSN", "package": "PWD/HSN/2026-27/007",
                   "closes": "2026-11-25T17:00:00+05:30"},
                  {"tender_id": "SYN-KPPP-2026-RDPR-0233", "buyer": "KA-RDPR-ZP-MYS",
                   "package": "RDPR/MYS/2026-27/015", "closes": "2026-11-27T15:30:00+05:30"}]


def kppp_extract(drop_zero=False):
    return [{"tender_id": "SYN-KPPP-2026-PWD-0418", "buyer": "KA-PWD-DIV-HSN",
             "package": "PWD/HSN/2026-27/07" if drop_zero else "PWD/HSN/2026-27/007",
             "closes": "2026-11-25T17:00:00+05:30", "permitted": True},
            {"tender_id": "SYN-KPPP-2026-RDPR-0233", "buyer": "KA-RDPR-ZP-MYS", "package": "RDPR/MYS/2026-27/015",
             "closes": "2026-11-27T15:30:00+05:30", "permitted": True}]


KA_REGISTER = {"Synthetic Karnataka Road Transport Corporation": {"id": "KA-TRANSPORT", "kind": "transport"},
               "Synthetic Hassan City Water Board": {"id": "KA-WATER-HSN", "kind": "water"},
               "Synthetic Karnataka Urban Water Board": {"id": "KA-WATER-KUWS", "kind": "water"}}


def depot_notice(provider="Synthetic Hassan City Water Board"):
    return {"id": "SYN-KA-TRN/DEPOT-07/2026-27/12", "depot": "SYN-DEPOT-HSN-07", "utility": provider,
            "contracting_party": "Divisional Controller, Synthetic Karnataka Road Transport Corporation",
            "subject": "Water connection and storage tank at the bus depot"}


WATER_NOTICE = {"id": "SYN-KA-HSN-WB/2026-27/03", "depot": None, "utility": None,
                "contracting_party": "Executive Engineer, Synthetic Hassan City Water Board"}


def civic_entries(mandya=False):
    rows = [{"id": "SYN-CIV-1", "board": "bengaluru-civic", "kind": "original", "issuer": "KA-BLR-CIVIC",
             "local_ref": "SYN/BLR/EE-ROADS/2026-27/45", "year": "2026-27", "headline": "Road resurfacing, ward 112"},
            {"id": "SYN-CIV-2", "board": "bengaluru-civic", "kind": "original", "issuer": "KA-BLR-CIVIC",
             "local_ref": "SYN/BLR/EE-ROADS/2026-27/46", "year": "2026-27", "headline": "Drain desilting, ward 87"},
            {"id": "SYN-CIV-3", "board": "district-tumakuru", "kind": "copy", "verified": True,
             "issuer": "KA-BLR-CIVIC", "local_ref": "SYN/BLR/EE-ROADS/2026-27/45", "year": "2026-27",
             "headline": "Road resurfacing, ward 112"},
            {"id": "SYN-CIV-4", "board": "mysuru-civic", "kind": "original", "issuer": "KA-MYS-CIVIC",
             "local_ref": "SYN/MYS/AEE/2026-27/09", "year": "2026-27", "headline": "Park lighting"}]
    if mandya:
        rows.append({"id": "SYN-CIV-5", "board": "district-mandya", "kind": "copy", "verified": True,
                     "issuer": "KA-BLR-CIVIC", "local_ref": "SYN / BLR / EE-ROADS / 2026-27 / ೪೫",
                     "year": "2026-27", "headline": "ರಸ್ತೆ ಡಾಂಬರೀಕರಣ"})
    return rows


KA_TENDERS = [{"tender_id": "SYN-KPPP-2026-PWD-0418", "closes": "2026-11-25T17:00:00+05:30"},
              {"tender_id": "SYN-KPPP-2026-RDPR-0233", "closes": "2026-11-27T15:30:00+05:30"}]


def ka_proposals(legacy=False):
    return [{"id": "SYN-EXT-0418", "tender_id": "SYN-KPPP-2026-PWD-0418", "new_close": "2026-12-02T17:00:00+05:30",
             "found_on": "legacy-archive" if legacy else "KPPP", "issuer_revision": "SYN-CORR-0418-1",
             "verified": True}]


# ---------------------------------------------------------------- group 2: Andhra Pradesh
AP_HOST = "ap-eproc.invalid"
# 993206 is the spec's known APGENCO control number, used here only as a synthetic replica, never as an observation.
AP_CONTROL = {"id": "993206", "issuer": "AP-APGENCO", "role": "control", "training": ["993206"],
              "amendment": {"id": "993206-AMD-1", "controlling_host": AP_HOST}}
AP_SAMPLE = {"id": "SYN-AP-1041877", "issuer": "AP-WRD-DIV-KNL", "host": AP_HOST, "role": "independent",
             "drawn_on": "2026-11-09"}
AP_AMENDMENT = {"id": "SYN-AP-1041877-C1", "parent": "SYN-AP-1041877", "host": AP_HOST}
AP_CONTROL_AS_SAMPLE = {"id": "993206", "issuer": "AP-APGENCO", "host": AP_HOST, "role": "control",
                        "drawn_on": "2026-11-09"}


def ap_packages(telangana=False):
    rows = [{"id": "SYN-AP-PKG-1", "state": "AP", "division": "AP-WRD-DIV-KNL", "year": "2008-09",
             "legacy_code": "IRR/PKG-23/2008", "source": "ap-eproc"},
            {"id": "SYN-AP-PKG-1-COPY", "state": "AP", "division": "AP-WRD-DIV-KNL", "year": "2008-09",
             "legacy_code": "IRR / PKG-23 / 2008", "source": "division-board"},
            {"id": "SYN-AP-PKG-2", "state": "AP", "division": "AP-WRD-DIV-GNT", "year": "2009-10",
             "legacy_code": "IRR/PKG-41/2009", "source": "ap-eproc"}]
    if telangana:
        rows.append({"id": "SYN-TS-PKG-9", "state": "TS", "division": "TS-ID-DIV-MBNR", "year": "2008-09",
                     "legacy_code": "IRR/PKG-23/2008", "source": "ts-eproc"})
    return rows


AP_REGISTER = {"Synthetic AP School Supplies Society": {"id": "AP-SCHOOL-SUPPLY", "kind": "education-supply"}}


def supply_order(extra_school=False):
    annex = [{"school": "Synthetic ZP High School Nandyal", "school_code": "SYN-SCH-2801", "qty": 40},
             {"school": "Synthetic Model School Kurnool", "school_code": "SYN-SCH-2802", "qty": 25}]
    if extra_school:
        annex.append({"school": "Synthetic Residential School Adoni", "school_code": "SYN-SCH-2803", "qty": 30})
    return {"order_id": "SYN-AP-SSS/ORD/2026-27/0091", "signature": "Director, Synthetic AP School Supplies Society",
            "annex": annex}


AP_MUNICIPAL = {"local_id": "SYN-VJA-MC/ENG/2026-27/18", "issuer": "AP-MC-VJA",
                "terms": {"emd": 150000, "estimate": 7500000, "closes": "2026-11-26T15:00:00+05:30",
                          "period_months": 9}}


def district_copies(changed_deposit=False):
    ntr = dict(AP_MUNICIPAL["terms"], emd=160000) if changed_deposit else dict(AP_MUNICIPAL["terms"])
    return [{"board": "district-ntr", "local_id": "SYN-VJA-MC/ENG/2026-27/18", "issuer": "AP-MC-VJA", "terms": ntr},
            {"board": "district-krishna", "local_id": "SYN-VJA-MC / ENG / 2026-27 / 18", "issuer": "AP-MC-VJA",
             "terms": dict(AP_MUNICIPAL["terms"])}]


AP_ORIGINAL = {"id": "SYN-AP-1041877"}
AP_OTHER = {"id": "SYN-AP-1041990"}


def ap_revisions(drop_second=False):
    rows = [{"id": "SYN-AP-1041877-C1", "seq": 1, "predecessor": "SYN-AP-1041877"},
            {"id": "SYN-AP-1041877-C2", "seq": 2, "predecessor": "SYN-AP-1041877-C1"},
            {"id": "SYN-AP-1041877-C3", "seq": 3, "predecessor": "SYN-AP-1041877-C2"}]
    return [r for r in rows if not (drop_second and r["seq"] == 2)]


AP_OTHER_REVISIONS = [{"id": "SYN-AP-1041990-C1", "seq": 1, "predecessor": "SYN-AP-1041990"},
                      {"id": "SYN-AP-1041990-C2", "seq": 2, "predecessor": "SYN-AP-1041990-C1"}]

# ---------------------------------------------------------------- group 3: Telangana
TS_OWNER = "Synthetic Telangana eProcurement"
WHEN = "2026-11-20T10:00:00Z"
TS_DIRECTORY = {"site": "https://ts-info.invalid/departments/", "observed_at": "2026-11-10T06:30:00Z",
                "link": {"text": "e-Procurement", "target": "https://ts-eproc.invalid/listing/works",
                         "owner": TS_OWNER}}


def _rule(rid, path, owner, end="2027-10-01T00:00:00Z", clause="synthetic reuse clause"):
    return {"id": rid, "action": "metadata", "path": path, "owner": owner, "class": "listing", "effect": "allow",
            "start": "2026-10-01T00:00:00Z", "end": end, "contract": clause}


def _snapshot(sid, origin, rules, evidence):
    return {"id": sid, "origin": origin, "url": origin + "/terms", "observed_at": "2026-11-01T00:00:00Z",
            "evidence": evidence, "rules": rules}


INFO_SNAPSHOT = _snapshot("ts-info-terms", "https://ts-info.invalid",
                          [_rule("R-INFO-ALL", "/", TS_OWNER, clause="synthetic info site clause 2")],
                          "Synthetic information site terms section 2")


def ts_snapshot(grant=True):
    rules = [_rule("R-TS-REUSE", "/listing/", TS_OWNER, clause="synthetic eProcurement clause 4")] if grant else []
    return _snapshot("ts-eproc-terms", "https://ts-eproc.invalid", rules, "Synthetic eProcurement reuse terms")


def ts_terms(grant=True):
    return {"snapshots": [INFO_SNAPSHOT, ts_snapshot(grant)]}


def ts_service(earlier=False):
    return {"id": "SYN-TS-SRV/2026-27/77",
            "work_schedule": {"commencement": "2026-12-01" if earlier else "2027-01-01", "completion": "2027-12-31"},
            "submission_table": {"bid_open": "2026-11-12T10:00:00+05:30", "bid_close": "2026-11-26T17:00:00+05:30"}}


TS_SERVICE_OTHER = {"id": "SYN-TS-SRV/2026-27/78",
                    "work_schedule": {"commencement": "2027-02-01", "completion": "2028-01-31"},
                    "submission_table": {"bid_open": "2026-11-14T10:00:00+05:30",
                                         "bid_close": "2026-11-29T17:00:00+05:30"}}

TS_ROSTER = {"Synthetic Telangana Industrial Infrastructure Corporation": {"id": "TS-IIC", "kind": "infrastructure"},
             "Synthetic Hyderabad Metro Water Board": {"id": "TS-HMWB", "kind": "water"},
             "Synthetic Telangana Rural Water Board": {"id": "TS-RWB", "kind": "water"},
             "Synthetic Hyderabad Development Authority": {"id": "TS-HDA", "kind": "urban-development"},
             "Synthetic Telangana Roads and Buildings Department": {"id": "TS-RNB", "kind": "works"}}


def industrial_order(operator="Synthetic Hyderabad Metro Water Board"):
    return {"id": "SYN-TS-IIC/WTR/2026-27/08", "operator": operator,
            "signatory": "Chief Engineer, Synthetic Telangana Industrial Infrastructure Corporation"}


HYD_NOTICE = {"id": "SYN-HDA/ENG/2026-27/52", "site_schedule": ["Shamshabad"],
              "signature": "Executive Engineer, Synthetic Hyderabad Development Authority"}
TS_PLACES = {"Shamshabad": "TS-D-RRD", "Hyderabad": "TS-D-HYD", "Nalgonda": "TS-D-NLG"}


def hyd_reposts(outside=False):
    first = ({"board": "district-nalgonda", "board_district": "TS-D-NLG", "ref": "SYN-HDA/ENG/2026-27/52"}
             if outside else {"board": "district-rangareddy", "board_district": "TS-D-RRD",
                              "ref": "SYN-HDA/ENG/2026-27/52"})
    return [first, {"board": "hyderabad-civic", "board_district": "TS-D-HYD", "ref": "SYN-HDA / ENG / 2026-27 / 52"}]


TS_FILING = {"id": "SYN-TS-RNB/2026-27/31", "closes": "2026-11-28T15:00:00+05:30",
             "filing": {"channel": "postal", "address": "Synthetic R and B Circle Office, Room 4", "portal": None}}
TS_FILING_OTHER = {"id": "SYN-TS-RNB/2026-27/32", "closes": "2026-11-29T15:00:00+05:30",
                   "filing": {"channel": "postal", "address": "Synthetic R and B Circle Office, Room 4",
                              "portal": None}}


def ts_filing_revision(online=False):
    clause = {"channel": "online"} if online else {"address": "Synthetic R and B Circle Office, Room 12"}
    return {"rev": "SYN-TS-RNB-31-C1", "clause": clause}


# ---------------------------------------------------------------- group 4: Goa
GA_ROSTER = {"Synthetic Goa Public Works Department": {"id": "GA-PWD", "control": "state", "kind": "works"},
             "Synthetic Goa Water Resources Department": {"id": "GA-WRD", "control": "state", "kind": "water"},
             "Synthetic Goa Tourism Department": {"id": "GA-TOUR", "control": "state", "kind": "tourism"},
             "Synthetic Panaji City Corporation": {"id": "GA-CCP", "control": "local", "kind": "municipal"},
             "Synthetic Mormugao Port Authority": {"id": "IN-PORT-MRM", "control": "union", "kind": "port"}}


def ga_directory(port=False):
    rows = [{"name": "Synthetic Goa Public Works Department"}, {"name": "Synthetic Goa Water Resources Department"},
            {"name": "Synthetic Goa Tourism Department"}]
    if port:
        rows.insert(1, {"name": "Synthetic Mormugao Port Authority"})
    return rows


GA_DIVISIONS = {"Synthetic Works Division VI": {"id": "GA-PWD-WD-VI", "department": "GA-PWD"},
                "Synthetic Works Division XI": {"id": "GA-PWD-WD-XI", "department": "GA-PWD"}}
GA_PLACES = {"Calangute": {"id": "GA-PL-CLG", "district": "GA-D-NORTH"},
             "Candolim": {"id": "GA-PL-CDL", "district": "GA-D-NORTH"},
             "Colva": {"id": "GA-PL-CLV", "district": "GA-D-SOUTH"}}


def ga_works(beach="Calangute"):
    return {"id": "SYN-GA-PWD/WD-VI/2026-27/33", "inviting": "Executive Engineer, Synthetic Works Division VI",
            "description": "Improvement of the beach access path at %s beach" % beach}


GA_WORKS_OTHER = {"id": "SYN-GA-PWD/WD-XI/2026-27/08", "inviting": "Executive Engineer, Synthetic Works Division XI",
                  "description": "Resurfacing of the approach road to Candolim market"}


def ga_order(beneficiary="Synthetic Panaji City Corporation"):
    return {"id": "SYN-GA-WRD/2026-27/19", "purchaser": "Synthetic Goa Water Resources Department",
            "beneficiary": beneficiary, "purpose": "Tourism infrastructure: promenade water features"}


GA_CHANNELS = {"GA-D-NORTH": "north-goa-collectorate-board", "GA-D-SOUTH": "south-goa-collectorate-board"}
GA_SAMPLES = [{"id": "S-N1", "district": "GA-D-NORTH", "notice": "SYN-NG/COL/2026-27/11"},
              {"id": "S-S1", "district": "GA-D-SOUTH", "notice": "SYN-SG/COL/2026-27/07"}]


def ga_observations(drop_south=False):
    rows = [{"channel": "north-goa-collectorate-board", "observed_on": "2026-11-11",
             "notices": ["SYN-NG/COL/2026-27/11", "SYN-SG/COL/2026-27/07"]},
            {"channel": "south-goa-collectorate-board", "observed_on": "2026-11-12",
             "notices": ["SYN-SG/COL/2026-27/07"]}]
    return rows[:1] if drop_south else rows


GA_PARENT = {"issuer": "GA-PWD-WD-VI", "ref": "SYN-GA-PWD/WD-VI/2026-27/33", "lot": "1",
             "terms": {"closes": "2026-11-30T15:00:00+05:30", "emd": 45000}}
GA_NEIGHBOUR = {"issuer": "GA-PWD-WD-VI", "ref": "SYN-GA-PWD/WD-VI/2026-27/34", "lot": "1",
                "terms": {"closes": "2026-12-01T15:00:00+05:30", "emd": 38000}}
GA_DOCS = {"DOC-33": {"issuer": "GA-PWD-WD-VI", "ref": "SYN-GA-PWD/WD-VI/2026-27/33", "lot": "1"},
           "DOC-34": {"issuer": "GA-PWD-WD-VI", "ref": "SYN-GA-PWD/WD-VI/2026-27/34", "lot": "1"}}


GA_NEIGHBOUR_CORR = {"id": "SYN-GA-CORR-34-1", "link": "DOC-34", "changes": {"emd": 40000}}


def ga_corrigendum(neighbour=False):
    return {"id": "SYN-GA-CORR-33-1", "link": "DOC-34" if neighbour else "DOC-33",
            "changes": {"closes": "2026-12-07T15:00:00+05:30"}}


# ---------------------------------------------------------------- group 5: regional
KN_PWD_HSN = "ಲೋಕೋಪಯೋಗಿ ಇಲಾಖೆ ಹಾಸನ"
KN_PWD_MYS = "ಲೋಕೋಪಯೋಗಿ ಇಲಾಖೆ ಮೈಸೂರು"
TE_RNB_VJA = "రహదారులు భవనాల శాఖ"
TE_RNB_ALT = "రోడ్లు భవనాల శాఖ"


def aliases(collide=False):
    return [{"spelling": KN_PWD_HSN, "translit": "lokopayogi ilakhe hassan", "office_code": "KA-PWD-HSN",
             "verified": True},
            {"spelling": "PWD Hassan", "translit": "lokopayogi ilakhe hassan", "office_code": "KA-PWD-HSN",
             "verified": True},
            {"spelling": KN_PWD_MYS, "translit": "lokopayogi ilakhe hassan" if collide else "lokopayogi ilakhe mysuru",
             "office_code": "KA-PWD-MYS", "verified": True},
            {"spelling": TE_RNB_VJA, "translit": "rahadarulu bhavanala sakha", "office_code": "AP-RNB-VJA",
             "verified": True},
            {"spelling": TE_RNB_ALT, "translit": "rahadarulu bhavanala sakha", "office_code": None, "verified": False}]


def stream_inputs(ap_payload=None):
    return [{"id": "ap-eproc-feed", "platform": "AP eProcurement", "format": "shared-eproc-v1",
             "url": "https://ap-eproc.invalid/listing/feed", "owner": "Synthetic AP eProcurement",
             "payload": ap_payload or ("SYN-AP-1041877|AP-WRD-DIV-KNL|2026-11-28T15:00:00+05:30\n"
                                       "SYN-AP-1041990|AP-RNB-VJA|2026-11-30T15:00:00+05:30")},
            {"id": "ts-eproc-feed", "platform": "TS eProcurement", "format": "shared-eproc-v1",
             "url": "https://ts-eproc.invalid/listing/feed", "owner": TS_OWNER,
             "payload": "SYN-TS-RNB/2026-27/31|TS-RNB|2026-11-28T15:00:00+05:30"},
            {"id": "kppp-feed", "platform": "KPPP", "format": "kppp-v2", "url": "https://kppp.invalid/listing/feed",
             "owner": "Synthetic KPPP", "payload": "SYN-KPPP-2026-PWD-0418|KA-PWD-DIV-HSN|2026-11-25T17:00:00+05:30"}]


def stream_terms(ap_expired=False, ts_grant=True):
    ap_end = "2026-11-15T00:00:00Z" if ap_expired else "2027-10-01T00:00:00Z"
    return {"snapshots": [
        _snapshot("ap-eproc-terms", "https://ap-eproc.invalid",
                  [_rule("R-AP-REUSE", "/listing/", "Synthetic AP eProcurement", end=ap_end)], "Synthetic AP terms"),
        ts_snapshot(ts_grant),
        _snapshot("kppp-terms", "https://kppp.invalid", [_rule("R-KA-REUSE", "/listing/", "Synthetic KPPP")],
                  "Synthetic KPPP terms")]}


def lot_observations(other_state=False):
    rows = [{"id": "O1", "state": "KA", "buyer": "KA-PWD-DIV-HSN", "project": "PRJ-118", "lot": "2",
             "closes": "2026-11-25T17:00:00+05:30", "seen": "2026-11-05"},
            {"id": "O2", "state": "KA", "buyer": "KA-PWD-DIV-HSN", "project": "PRJ-118", "lot": "1",
             "closes": "2026-11-25T17:00:00+05:30", "seen": "2026-11-05"},
            {"id": "O3", "state": "KA", "buyer": "KA-PWD-DIV-HSN", "project": "PRJ-118", "lot": "2",
             "closes": "2026-12-02T17:00:00+05:30", "seen": "2026-11-20"}]
    if other_state:
        rows.append({"id": "O4", "state": "TS", "buyer": "TS-RNB", "project": "PRJ-118", "lot": "2",
                     "closes": "2026-11-28T15:00:00+05:30", "seen": "2026-11-12"})
    return rows


def service_invitations(cleaning=False):
    rows = [{"ref": "SYN-KA-HSN-DH/WRK/07", "facility": "FAC-KA-HSN-DH", "scope": "Repair of ward roofs and plumbing"},
            {"ref": "SYN-KA-HSN-DH/SRV/12", "facility": "FAC-KA-HSN-DH", "scope": "Security services for 24 months"},
            {"ref": "SYN-TS-HYD-GH/SRV/03", "facility": "FAC-TS-HYD-GH", "scope": "Patient diet catering services"}]
    if cleaning:
        rows.append({"ref": "SYN-KA-HSN-DH/SRV/15", "facility": "FAC-KA-HSN-DH",
                     "scope": "Housekeeping and cleaning of wards"})
    return rows


FRAMES = {"KA": {"frozen_at": "2026-11-01T00:00:00+05:30",
                 "weights": {"KA-PWD": "0.50", "KA-RDPR": "0.30", "KA-BWSSB": "0.20"}},
          "TS": {"frozen_at": "2026-11-01T00:00:00+05:30", "weights": {"TS-RNB": "0.60", "TS-IIC": "0.40"}}}


def results(drop_top=False):
    rows = [{"state": "KA", "buyer": "KA-PWD", "found": 18, "sampled": 20},
            {"state": "KA", "buyer": "KA-RDPR", "found": 7, "sampled": 10},
            {"state": "KA", "buyer": "KA-BWSSB", "found": 4, "sampled": 5},
            {"state": "TS", "buyer": "TS-RNB", "found": 9, "sampled": 12},
            {"state": "TS", "buyer": "TS-IIC", "found": 3, "sampled": 4},
            {"state": "TS", "buyer": "TS-HMWB", "found": 2, "sampled": 2}]
    return [r for r in rows if not (drop_top and r["buyer"] == "KA-PWD")]


# ---------------------------------------------------------------- exit: four jurisdictions
JURISDICTIONS = ("KA", "AP", "TS", "GA")
EXIT_ROUTES = {
    "KA": [{"route": "KA-X1", "department": "KA-PWD", "system": "KPPP", "period": "current", "host": "kppp.invalid"},
           {"route": "KA-X2", "department": "KA-PWD", "system": "legacy-eproc", "period": "legacy",
            "host": "ka-legacy.invalid"}],
    "AP": [{"route": "AP-X1", "department": "AP-WRD", "system": "state-eproc", "period": "current",
            "host": "ap-eproc.invalid"}],
    "TS": [{"route": "TS-X1", "department": "TS-RNB", "system": "state-eproc", "period": "current",
            "host": "ts-eproc.invalid"}],
    "GA": [{"route": "GA-X1", "department": "GA-PWD", "system": "state-eproc", "period": "current",
            "host": "ga-eproc.invalid"}]}


def exit_records(goa_shell=False):
    goa = ({"route": "GA-X1", "kind": "landing-page", "url": "https://ga-eproc.invalid/"} if goa_shell else
           {"route": "GA-X1", "kind": "invitation", "tender_id": "SYN-GA-PWD/WD-VI/2026-27/33",
            "published_on": "2026-11-09", "project": "SYN-GA-PWD/WD-VI/2026-27/33", "lot": "1"})
    return {"KA": [{"route": "KA-X1", "kind": "invitation", "tender_id": "SYN-KPPP-2026-PWD-0418",
                    "published_on": "2026-11-04", "project": "PRJ-118", "lot": "2"},
                   {"route": "KA-X2", "kind": "archive-index", "complete": True, "through": "2024-03-31"}],
            "AP": [{"route": "AP-X1", "kind": "invitation", "tender_id": "SYN-AP-1041877", "published_on": "2026-11-09",
                    "project": "IRR / PKG-23 / 2008", "lot": "1"}],
            "TS": [{"route": "TS-X1", "kind": "invitation", "tender_id": "SYN-TS-RNB/2026-27/31",
                    "published_on": "2026-11-07", "project": "PRJ-118", "lot": "2"}],
            "GA": [goa]}


EXIT_ROSTERS = {
    "KA": {"Synthetic Karnataka Public Works Department": {"id": "KA-PWD", "control": "state", "kind": "works"},
           "Synthetic Karnataka Rural Development Department": {"id": "KA-RDPR", "control": "state", "kind": "rural"},
           "Synthetic Bengaluru Central Research Institute": {"id": "IN-RI-BLR", "control": "union", "kind": "research"}},
    "AP": {"Synthetic AP Water Resources Department": {"id": "AP-WRD", "control": "state", "kind": "water"},
           "Synthetic AP Roads and Buildings Department": {"id": "AP-RNB", "control": "state", "kind": "works"},
           "Synthetic Visakhapatnam Port Authority": {"id": "IN-PORT-VSP", "control": "union", "kind": "port"}},
    "TS": {"Synthetic Telangana Roads and Buildings Department": {"id": "TS-RNB", "control": "state", "kind": "works"},
           "Synthetic Telangana Industrial Infrastructure Corporation": {"id": "TS-IIC", "control": "state",
                                                                        "kind": "infrastructure"},
           "Synthetic Hyderabad Central Laboratory": {"id": "IN-LAB-HYD", "control": "union", "kind": "research"}},
    "GA": GA_ROSTER}
EXIT_DIRECTORIES = {state: [{"name": n} for n in sorted(roster)] for state, roster in EXIT_ROSTERS.items()}


def exit_packages(cross_signatory=False):
    ts_sign = ("Chief Engineer, Synthetic AP Roads and Buildings Department" if cross_signatory
               else "Superintending Engineer, Synthetic Telangana Roads and Buildings Department")
    return [{"id": "XP1", "state": "KA", "buyer": "KA-PWD", "project": "PRJ-118", "lot": "2", "seen": "2026-11-05",
             "tender_id": "SYN-KPPP-2026-PWD-0418", "closes": "2026-11-25T17:00:00+05:30",
             "signatory": "Executive Engineer, Synthetic Karnataka Public Works Department"},
            {"id": "XP2", "state": "TS", "buyer": "TS-RNB", "project": "PRJ-118", "lot": "2", "seen": "2026-11-07",
             "tender_id": "SYN-TS-RNB/2026-27/31", "closes": "2026-11-28T15:00:00+05:30", "signatory": ts_sign},
            {"id": "XP3", "state": "AP", "buyer": "AP-WRD", "project": "IRR/PKG-23/2008", "lot": "1",
             "seen": "2026-11-09", "tender_id": "SYN-AP-1041877", "closes": "2026-11-28T15:00:00+05:30",
             "signatory": "Superintending Engineer, Synthetic AP Water Resources Department"},
            {"id": "XP4", "state": "GA", "buyer": "GA-PWD", "project": "SYN-GA-PWD/WD-VI/2026-27/33", "lot": "1",
             "seen": "2026-11-09", "tender_id": "SYN-GA-PWD/WD-VI/2026-27/33", "closes": "2026-11-30T15:00:00+05:30",
             "signatory": "Executive Engineer, Synthetic Goa Public Works Department"}]


ADAPTERS = [{"id": "ad-ka-kppp", "state": "KA", "platform": "kppp-v2", "baseline": "fp-kppp-1"},
            {"id": "ad-ap-eproc", "state": "AP", "platform": "shared-eproc-v1", "baseline": "fp-shared-1"},
            {"id": "ad-ts-eproc", "state": "TS", "platform": "shared-eproc-v1", "baseline": "fp-shared-1"},
            {"id": "ad-ga-eproc", "state": "GA", "platform": "shared-eproc-v1", "baseline": "fp-shared-1"}]


def adapter_observations(ap_changed=False):
    return {"ad-ka-kppp": "fp-kppp-1", "ad-ap-eproc": "fp-shared-2" if ap_changed else "fp-shared-1",
            "ad-ts-eproc": "fp-shared-1", "ad-ga-eproc": "fp-shared-1"}
