"""B23 synthetic fixtures modelled on the spec's examples; every host is .invalid and every ID is a replica."""
from copy import deepcopy

SYNTHETIC = True
IST = "+05:30"


def t(day, hm="10:00"):
    return "2026-%sT%s:00%s" % (day, hm, IST)


# ---------------------------------------------------------------- shared registry (synthetic legal names)
REGISTRY = {
    "ST-RJ": {"name": "Government of Rajasthan (synthetic)", "kind": "state"},
    "ST-GJ": {"name": "Government of Gujarat (synthetic)", "kind": "state"},
    "ST-MH": {"name": "Government of Maharashtra (synthetic)", "kind": "state"},
    "RJ-PHED": {"name": "Synthetic Rajasthan Public Health Engineering Department", "kind": "water", "parent": "ST-RJ"},
    "RJ-PWD": {"name": "Synthetic Rajasthan Public Works Department", "kind": "roads", "parent": "ST-RJ"},
    "RJ-MINES": {"name": "Synthetic Rajasthan State Mines and Minerals Corporation", "kind": "mineral",
                 "parent": "ST-RJ"},
    "RJ-RHB": {"name": "Synthetic Rajasthan Housing Board", "kind": "housing", "parent": "ST-RJ"},
    "RJ-HOUSING-DEPT": {"name": "Synthetic Urban Housing Department", "kind": "housing", "parent": "ST-RJ",
                        "aliases": ["Synthetic Jan Awas Scheme"]},
    "RJ-JDA": {"name": "Synthetic Jodhpur City Development Board", "kind": "city-board", "parent": "ST-RJ"},
    "SYN-NPROCURE": {"name": "nProcure", "kind": "platform"},
    "GJ-RNB": {"name": "Synthetic Roads and Buildings Department, Gujarat", "kind": "department", "parent": "ST-GJ"},
    "GJ-NWR": {"name": "Synthetic Narmada and Water Resources Department, Gujarat", "kind": "department",
               "parent": "ST-GJ"},
    "GJ-GIDC": {"name": "Synthetic Gujarat Industrial Development Corporation", "kind": "corporation",
                "parent": "ST-GJ"},
    "GJ-WSB": {"name": "Synthetic Gujarat Water Supply Board", "kind": "water-board", "parent": "ST-GJ"},
    "GJ-GMDC": {"name": "Synthetic Gujarat Mineral Development Corporation", "kind": "corporation",
                "parent": "ST-GJ"},
    "GJ-SMC": {"name": "Synthetic Surat Municipal Corporation", "kind": "municipal"},
    "MH-PMRDA": {"name": "Synthetic Pune Metropolitan Region Development Authority", "kind": "regional-authority",
                 "parent": "ST-MH"},
    "MH-PMC": {"name": "Synthetic Pune Municipal Corporation", "kind": "municipal"},
    "MH-MSRDC": {"name": "Synthetic Maharashtra State Road Development Corporation", "kind": "roads",
                 "parent": "ST-MH"},
    "MH-POWER": {"name": "Synthetic Maharashtra Power Distribution Company", "kind": "energy", "parent": "ST-MH"},
    "DNHDD-ADMIN": {"name": "Administration of Dadra and Nagar Haveli and Daman and Diu (synthetic)",
                    "kind": "ut-administration"},
    "DNHDD-SMC": {"name": "Synthetic Silvassa Municipal Council", "kind": "municipal"},
    "DNHDD-DMC": {"name": "Synthetic Daman Municipal Council", "kind": "municipal"},
}


# ---------------------------------------------------------------- group 1: Rajasthan
SPPP_ROWS = [
    {"row": "SYN-SPPP#1", "issuer": "RJ-PHED", "bid": "PHED/JDR/2026-27/14", "published_on": "2026-11-03"},
    {"row": "SYN-SPPP#2", "issuer": "RJ-PWD", "bid": "PWD/AJM/2026-27/07", "published_on": "2026-11-04"},
    {"row": "SYN-SPPP#3", "issuer": "RJ-JDA", "bid": "JDA/2026-27/31", "published_on": "2026-11-04"},
]


def eproc_rows(drop=()):
    rows = [{"issuer": "RJ-PHED", "bid": "PHED / JDR / 2026-27 / 14", "eproc_id": "SYN-RJEP-2026-0412"},
            {"issuer": "RJ-PWD", "bid": "PWD/AJM/2026-27/07", "eproc_id": "SYN-RJEP-2026-0419"},
            {"issuer": "RJ-JDA", "bid": "JDA/2026-27/31", "eproc_id": "SYN-RJEP-2026-0420"}]
    return [r for r in rows if r["eproc_id"] not in drop]


EPROC_DETAILS = {
    "SYN-RJEP-2026-0412": {"online_submission": True, "evidence": "SYN-DETAIL-0412@2026-11-05"},
    "SYN-RJEP-2026-0420": {"online_submission": True, "evidence": "SYN-DETAIL-0420@2026-11-05"},
}

DISTRICTS_RJ = {"Jodhpur": "RJ-D-JDR", "Barmer": "RJ-D-BMR", "Pali": "RJ-D-PAL", "Jaisalmer": "RJ-D-JSM"}
WATER_INVITATION = {"id": "PHED/JDR/2026-27/14", "sector": "water"}


def water_schedule(third=False):
    return [{"line": 1, "scheme": "Synthetic regional water supply scheme A",
             "districts": ["Jodhpur", "Barmer"] + (["Pali"] if third else [])},
            {"line": 2, "scheme": "Synthetic village pipeline scheme B", "districts": ["Jaisalmer"]}]


def mining_tender(scheme_title=False):
    title = "Staff quarters, mine block C" + (" under Synthetic Jan Awas Scheme" if scheme_title else "")
    return {"id": "SYN-RSMM/2026-27/22", "title": title,
            "contracting_party": "This agreement is made by Synthetic Rajasthan State Mines and Minerals "
                                 "Corporation (the Employer).",
            "scope": "Construction of staff housing quarters at a synthetic mine site."}


HOUSING_TENDER = {"id": "SYN-RHB/2026-27/09", "title": "Group housing, sector 4",
                  "contracting_party": "The Employer is Synthetic Rajasthan Housing Board.",
                  "scope": "Construction of residential flats."}


def city_sample():
    return {"sample_id": "SYN-RJ-CITY-S1", "board": "RJ-JDA", "frozen_at": t("11-05", "09:00"),
            "rows": [{"ref": "JDA/2026-27/31"}, {"ref": "JDA/2026-27/32"}, {"ref": "JDA/2026-27/35"}]}


def district_index(omit=()):
    rows = [{"issuer": "RJ-JDA", "ref": "JDA / 2026-27 / 31"}, {"issuer": "RJ-JDA", "ref": "JDA/2026-27/32"},
            {"issuer": "RJ-JDA", "ref": "JDA/2026-27/35"}, {"issuer": "RJ-PHED", "ref": "PHED/JDR/2026-27/14"}]
    return {"district": "RJ-D-JDR", "queried_at": t("11-06", "11:00"),
            "rows": [r for r in rows if r["ref"].replace(" ", "") not in omit]}


EXT_BASE = {"bid": "PWD/AJM/2026-27/07", "cutoff": t("11-20", "15:00")}
EXT_REVISIONS = [{"rev": "SYN-EXT-1", "prior": t("11-20", "15:00"), "new": t("11-27", "15:00"),
                  "published": "2026-11-18"}]


def ext_observations(eproc_delay_days=0):
    day = 18 + eproc_delay_days
    return [{"register": "SPPP", "rev": "SYN-EXT-1", "seen_at": t("11-19", "08:00")},
            {"register": "SPPP", "rev": "SYN-EXT-1", "seen_at": t("11-18", "12:00")},
            {"register": "eProc", "rev": "SYN-EXT-1", "seen_at": t("11-%02d" % day, "13:00")}]


# ---------------------------------------------------------------- group 2: Gujarat
GJ_TENANTS = {"gujarat.nprocure.invalid": {"tenant": "GJ-STATE", "known_notice": "SYN-GJ-RNB-2026-118"},
              "surat.nprocure.invalid": {"tenant": "GJ-SURAT", "known_notice": "SYN-SMC-2026-77"}}


def gj_probes(state_503=False):
    state = ({"url": "https://gujarat.nprocure.invalid/search", "at": t("11-09", "10:00"), "status": 503,
              "found": []} if state_503 else
             {"url": "https://gujarat.nprocure.invalid/search", "at": t("11-09", "10:00"), "status": 200,
              "found": ["SYN-GJ-RNB-2026-118", "SYN-GJ-NWR-2026-040"]})
    surat = {"url": "https://surat.nprocure.invalid/search", "at": t("11-09", "10:05"), "status": 200,
             "found": ["SYN-SMC-2026-77"]}
    return [state, surat]


OFFICERS = {("GJ-RNB", "executive engineer, synthetic r&b division 3"): "GJ-RNB-EE3",
            ("GJ-NWR", "superintending engineer, synthetic canal circle 2"): "GJ-NWR-SE2"}
PLATFORMS = {"gujarat.nprocure.invalid": "nProcure", "surat.nprocure.invalid": "nProcure"}


def gj_bid(branded=False):
    return {"id": "SYN-GJ-RNB-2026-118", "url": "https://gujarat.nprocure.invalid/bid/118",
            "heading": "nProcure e-Tendering for Government of Gujarat" if branded else "Tender notice 118",
            "attached_bid": {"department": "Synthetic Roads and Buildings Department, Gujarat",
                             "officer": "Executive Engineer, Synthetic R&B Division 3"}}


GJ_SIBLING_BID = {"id": "SYN-GJ-NWR-2026-040", "url": "https://gujarat.nprocure.invalid/bid/40",
                  "heading": "nProcure e-Tendering for Government of Gujarat",
                  "attached_bid": {"department": "Synthetic Narmada and Water Resources Department, Gujarat",
                                   "officer": "Superintending Engineer, Synthetic Canal Circle 2"}}


def estate_contract(spec_only=False):
    doc = {"id": "SYN-GIDC/EST-9/2026", "title": "Water distribution network, synthetic estate 9",
           "signatory": "Signed for and on behalf of Synthetic Gujarat Industrial Development Corporation.",
           "spec": "Bulk water at the estate inlet.", "roles": []}
    if spec_only:
        doc["spec"] = "Bulk water at the estate inlet is supplied by Synthetic Gujarat Water Supply Board."
    else:
        doc["roles"] = [{"role": "water-supply", "text": "Water source: Synthetic Gujarat Water Supply Board"}]
    return doc


GMDC_CONTRACT = {"id": "SYN-GMDC/2026/15", "title": "Haul road repairs",
                 "signatory": "Signed by Synthetic Gujarat Mineral Development Corporation.", "spec": "Road works."}


def smc_register(extended=False):
    return [{"work": "SMC/HYD/2026/41", "division": "SMC-HYD-W2",
             "cutoff": t("12-08", "18:00") if extended else t("12-01", "18:00")},
            {"work": "SMC/RD/2026/12", "division": "SMC-RD-E1", "cutoff": t("12-03", "18:00")}]


SMC_DIVISION_ROWS = [{"work": "SMC / HYD / 2026 / 41", "division": "SMC-HYD-W2", "cutoff": t("12-01", "18:00")},
                     {"work": "SMC/RD/2026/12", "division": "SMC-RD-E1", "cutoff": t("12-03", "18:00")}]


def smc_history(extended=False):
    return ([{"amendment": "SMC/HYD/2026/41/A1", "work": "SMC/HYD/2026/41", "prior": t("12-01", "18:00"),
              "new": t("12-08", "18:00")}] if extended else [])


GU_TEXT = "શુદ્ધિપત્ર ક્ર. ૭/૨૦૨૬: બિડ જમા કરવાની છેલ્લી તારીખ ૧૫/૦૧/૨૦૨૭ (synthetic)"
EN_TEXT = "Corrigendum No. 7/2026: last date of bid submission 15/01/2027 (synthetic)"


def correction_posts(repost=False):
    posts = [{"lang": "gu", "issuer": "GJ-SMC", "number": "૭/૨૦૨૬", "field": "bid_due", "value": "૧૫/૦૧/૨૦૨૭",
              "file": "smc-corr-7-gu.pdf", "text": GU_TEXT},
             {"lang": "en", "issuer": "GJ-SMC", "number": "7/2026", "field": "bid_due", "value": "15/01/2027",
              "file": "smc-corr-7-en.pdf", "text": EN_TEXT},
             {"lang": "en", "issuer": "GJ-SMC", "number": "8/2026", "field": "emd", "value": "250000",
              "file": "smc-corr-8-en.pdf", "text": "Corrigendum No. 8/2026: EMD 250000 (synthetic)"}]
    if repost:
        posts.append(dict(posts[1], file="corrigendum_7_translated.pdf"))
    return posts


# ---------------------------------------------------------------- group 3: Maharashtra
MH_FROZEN = {"frozen_at": t("11-10", "09:00"),
             "cities": {"Pune": ["PMC/2026-27/311", "PMC/2026-27/312", "PMC/2026-27/318", "PMC/2026-27/320"],
                        "Nagpur": ["NMC/2026-27/041", "NMC/2026-27/044", "NMC/2026-27/050"]}}


def mh_results(drop=()):
    ids = ["PMC/2026-27/311", "PMC/2026-27/312", "PMC/2026-27/318", "PMC/2026-27/320", "PMC/2026-27/311",
           "NMC/2026-27/041", "NMC/2026-27/050", "MSRDC/2026-27/009"]
    return {"queried_at": t("11-11", "10:00"), "ids": [i for i in ids if i not in drop]}


def mh_observations(new_portal_id=False):
    obs = [{"issuer": "MH-PMRDA", "local_no": "PMRDA/ENG/12/2026-27", "portal_id": "2026_PMRDA_118204_1"},
           {"issuer": "MH-PMC", "local_no": "PMC/RD/44/2026-27", "portal_id": "2026_PMC_118310_1"}]
    if new_portal_id:
        obs.append({"issuer": "MH-PMRDA", "local_no": "PMRDA / ENG / 12 / 2026-27",
                    "portal_id": "2026_PMRDA_119002_1"})
    return obs


def mh_tenders(copied_title=False):
    regional = {"id": "PMRDA/ENG/12/2026-27", "title": "Ring road junction improvement, phase 2",
                "legal_name": "Synthetic Pune Metropolitan Region Development Authority",
                "signature": "MH-PMRDA"}
    city = {"id": "PMC/RD/44/2026-27", "title": "Ring road junction improvement, phase 2" if copied_title
            else "Footpath and junction repairs, ward 9", "legal_name": "Synthetic Pune Municipal Corporation",
            "signature": "MH-PMC"}
    return [regional, city]


def lighting_contract(energy_logo=False):
    return {"id": "MSRDC/LGT/2026/05", "title": "Street lighting, synthetic expressway interchange",
            "award_authority": "Letter of award issued by Synthetic Maharashtra State Road Development Corporation",
            "roles": [{"role": "power-supply", "text": "Power by Synthetic Maharashtra Power Distribution Company"}],
            "logos": ["Synthetic Maharashtra State Road Development Corporation"] +
                     (["Synthetic Maharashtra Power Distribution Company"] if energy_logo else [])}


def marathi_corrigenda(year="२०२६-२७"):
    return [{"id": "SYN-MH-CORR-3", "office": "MH-PWD-PUNE-E2",
             "cited": "शुद्धिपत्रक: संदर्भ निविदा सूचना क्र. ४५/%s (synthetic)" % year},
            {"id": "SYN-MH-CORR-4", "office": "MH-PWD-PUNE-E2",
             "cited": "शुद्धिपत्रक: संदर्भ निविदा सूचना क्र. ४६/२०२६-२७ (synthetic)"}]


MH_REFERENCES = [{"id": "MH-PWD-PUNE-E2/NIT/45/2026-27", "office": "MH-PWD-PUNE-E2", "serial": "45",
                  "year": "2026-27"},
                 {"id": "MH-PWD-PUNE-E2/NIT/46/2026-27", "office": "MH-PWD-PUNE-E2", "serial": "46",
                  "year": "2026-27"},
                 {"id": "MH-PWD-PUNE-E1/NIT/45/2025-26", "office": "MH-PWD-PUNE-E1", "serial": "45",
                  "year": "2025-26"}]


# ---------------------------------------------------------------- group 4: Dadra and Nagar Haveli and Daman and Diu
DNH_TARGETS = {"ut-board": {"host": "board.dnhdd.invalid"}, "ut-archive": {"host": "archive.dnhdd.invalid"},
               "legacy-dnh": {"host": "bids.dnh-legacy.invalid"}, "legacy-dd": {"host": "bids.dd-legacy.invalid"}}


def dnh_checks(dd_sign_in=False):
    dd = ({"target": "legacy-dd", "at": t("11-12", "10:30"), "url": "https://bids.dd-legacy.invalid/tenders",
           "hops": [{"url": "https://bids.dd-legacy.invalid/tenders", "status": 302}],
           "final": {"url": "https://bids.dd-legacy.invalid/login", "status": 200, "page": "sign-in"}}
          if dd_sign_in else
          {"target": "legacy-dd", "at": t("11-12", "10:30"), "url": "https://bids.dd-legacy.invalid/tenders",
           "final": {"url": "https://bids.dd-legacy.invalid/tenders", "status": 200, "page": "notice-list"}})
    return [{"target": "ut-board", "at": t("11-12", "10:00"), "url": "https://board.dnhdd.invalid/tenders",
             "final": {"url": "https://board.dnhdd.invalid/tenders", "status": 200, "page": "notice-list"}},
            {"target": "ut-archive", "at": t("11-12", "10:10"), "url": "https://archive.dnhdd.invalid/",
             "final": {"url": "https://archive.dnhdd.invalid/", "status": 200, "page": "notice-list"}},
            {"target": "legacy-dnh", "at": t("11-12", "10:20"), "url": "https://bids.dnh-legacy.invalid/",
             "hops": [{"url": "https://bids.dnh-legacy.invalid/", "status": 301}],
             "final": {"url": "https://board.dnhdd.invalid/tenders", "status": 200, "page": "notice-list"}},
            dd]


MERGER = "2020-01-26"  # the merged union territory's appointed day (public law)
ALIASES = [
    {"alias": "Dadra and Nagar Haveli", "district": "DNHDD-D-DNH", "territory": "DNHDD", "from": MERGER, "to": None},
    {"alias": "Daman", "district": "DNHDD-D-DMN", "territory": "DNHDD", "from": MERGER, "to": None},
    {"alias": "Diu", "district": "DNHDD-D-DIU", "territory": "DNHDD", "from": MERGER, "to": None},
    {"alias": "Silvassa", "district": "DNHDD-D-DNH", "territory": "DNHDD", "from": MERGER, "to": None},
    {"alias": "U.T. of Dadra and Nagar Haveli", "district": "DNH-UT-WHOLE", "territory": "UT-DNH-PRE2020",
     "from": "1961-08-11", "to": "2020-01-25"},
    {"alias": "U.T. of Dadra and Nagar Haveli", "district": "DNHDD-D-DNH", "territory": "DNHDD", "from": MERGER,
     "to": None},
    {"alias": "U.T. of Daman and Diu", "district": "DD-UT-WHOLE", "territory": "UT-DD-PRE2020",
     "from": "1987-05-30", "to": "2020-01-25"},
]


def ut_notices(pre_merger_spelling=False):
    return [{"id": "SYN-DNHDD-PWD-2026-58", "date": "2026-11-12", "division": "DNHDD-PWD-DIV-SLV",
             "district_text": "U.T. of Dadra & Nagar Haveli" if pre_merger_spelling else "Dadra and Nagar Haveli"},
            {"id": "SYN-DNHDD-PWD-2026-61", "date": "2026-11-13", "division": "DNHDD-PWD-DIV-DMN",
             "district_text": "Daman"}]


SMC_SOURCES = [{"ref": "SMC/ENG/2026-27/19", "signature": "Chief Officer, Synthetic Silvassa Municipal Council",
                "published": "2026-11-04", "register": "silvassa-council"},
               {"ref": "DMC/ENG/2026-27/07", "signature": "Chief Officer, Synthetic Daman Municipal Council",
                "published": "2026-11-05", "register": "daman-council"}]


def ut_copies(admin_heading=False):
    return [{"ref": "SMC / ENG / 2026-27 / 19", "published": "2026-11-06", "register": "ut-board",
             "heading": ("Administration of Dadra and Nagar Haveli and Daman and Diu (synthetic)" if admin_heading
                         else "Synthetic Silvassa Municipal Council")},
            {"ref": "DMC/ENG/2026-27/07", "published": "2026-11-07", "register": "ut-board",
             "heading": "Synthetic Daman Municipal Council"}]


DD_HOST = "bids.dd-legacy.invalid"


def dd_responses(diu_gets_daman=False):
    daman = [{"notice": "SYN-DD-DMN-2026-031", "district_text": "Daman"},
             {"notice": "SYN-DD-DMN-2026-033", "district_text": "DAMAN"}]
    diu = [{"notice": "SYN-DD-DIU-2026-012", "district_text": "Diu"}]
    return {"Daman": daman, "Diu": deepcopy(daman) if diu_gets_daman else diu}


def alias_sets(shared_serial=False):
    sets = {"DNHDD-PWD-DIV-DMN": [{"legacy": "PWD/DMN/14/2019-20", "target": "PROC-DMN-0014",
                                   "recorded": "2026-02-01"}],
            "DNHDD-PWD-DIV-SLV": [{"legacy": "PWD/SLV/09/2019-20", "target": "PROC-SLV-0009",
                                   "recorded": "2026-02-01"}]}
    if shared_serial:
        sets["DNHDD-PWD-DIV-SLV"].append({"legacy": "PWD/DMN/14/2019-20", "target": "PROC-SLV-0014",
                                          "recorded": "2026-02-01"})
    return sets


def procurements():
    return {"PROC-DMN-0014": {"office": "DNHDD-PWD-DIV-DMN", "fields": {"bid_due": "2026-11-25T15:00:00+05:30"}},
            "PROC-SLV-0009": {"office": "DNHDD-PWD-DIV-SLV", "fields": {"bid_due": "2026-11-26T15:00:00+05:30"}},
            "PROC-SLV-0014": {"office": "DNHDD-PWD-DIV-SLV", "fields": {"bid_due": "2026-11-27T15:00:00+05:30"}}}


LEGACY_CORRECTION = {"id": "SYN-DMN-CORR-2", "office": "DNHDD-PWD-DIV-DMN", "legacy_ref": "PWD / DMN / 14 / 2019-20",
                     "dated": "2026-11-14", "field": "bid_due", "value": "2026-12-02T15:00:00+05:30"}


# ---------------------------------------------------------------- group 5: regional
def variants(gujarati_package="૩"):
    return [{"id": "GU-POST-1", "lang": "gu", "buyer": "GJ-GMDC", "raw_ref": "GMDC/MIN/૧૨/૨૦૨૬",
             "package_raw": "પેકેજ " + gujarati_package},
            {"id": "MR-POST-1", "lang": "mr", "buyer": "GJ-GMDC", "raw_ref": "GMDC/MIN/१२/२०२६",
             "package_raw": "पॅकेज ३"},
            {"id": "GU-POST-2", "lang": "gu", "buyer": "GJ-GMDC", "raw_ref": "GMDC/MIN/૧૩/૨૦૨૬",
             "package_raw": "પેકેજ ૧"},
            {"id": "MR-POST-2", "lang": "mr", "buyer": "GJ-GMDC", "raw_ref": "GMDC/MIN/१३/२०२६",
             "package_raw": "पॅकेज १"}]


def purchase_terms(state_emblem=False):
    return {"id": "SYN-GIDC/PT/2026/03", "title": "Effluent line, synthetic estate 4",
            "purchase_terms": "The Purchaser is Synthetic Gujarat Industrial Development Corporation.",
            "letterhead": "Government of Gujarat (synthetic)" if state_emblem
            else "Synthetic Gujarat Industrial Development Corporation"}


MH_TERMS = {"id": "SYN-MSRDC/PT/2026/11", "title": "Toll plaza works",
            "purchase_terms": "The Purchaser is Synthetic Maharashtra State Road Development Corporation.",
            "letterhead": "Government of Maharashtra (synthetic)"}

JURIS_ALIASES = {"rajasthan": "RJ", "gujarat": "GJ", "maharashtra": "MH",
                 "dadra and nagar haveli and daman and diu": "DNHDD", "dadra and nagar haveli": "DNHDD",
                 "daman and diu": "DNHDD", "daman": "DNHDD", "diu": "DNHDD", "silvassa": "DNHDD"}


def samples(drop_ut=False):
    rows = [{"jurisdiction": "Rajasthan", "sample_id": "SYN-RJ-CITY-S1", "dated": "2026-11-05"},
            {"jurisdiction": "Gujarat", "sample_id": "SYN-GJ-SMC-S1", "dated": "2026-11-09"},
            {"jurisdiction": "Maharashtra", "sample_id": "SYN-MH-PMC-S1", "dated": "2026-11-10"},
            {"jurisdiction": "Silvassa", "sample_id": "SYN-DNHDD-SMC-S1", "dated": "2026-11-12"},
            {"jurisdiction": "Daman and Diu", "sample_id": "SYN-DNHDD-DMC-S1", "dated": "2026-11-12"}]
    return [r for r in rows if not (drop_ut and r["jurisdiction"] in ("Silvassa", "Daman and Diu"))]


def gaps(drop_ut=False):
    return [{"jurisdiction": "Dadra and Nagar Haveli and Daman and Diu", "reason": "", "evidence": ""}] \
        if drop_ut else []


def packages(shift_end=False):
    return [{"source": "gj-portal", "package_id": "SH-SYN-12/PKG-A", "road": "SH-SYN-12", "start_km": 40,
             "end_km": 80},
            {"source": "gj-portal", "package_id": "SH-SYN-12/PKG-B", "road": "SH-SYN-12", "start_km": 0,
             "end_km": 41 if shift_end else 40},
            {"source": "mr-repost", "package_id": "SH-SYN-12/PKG-A", "road": "SH-SYN-12", "start_km": 40,
             "end_km": 80},
            {"source": "gj-portal", "package_id": "SH-SYN-31/PKG-A", "road": "SH-SYN-31", "start_km": 10,
             "end_km": 30.5}]


ROSTERS = {"RJ": {"dated": "2026-11-01", "ids": ["RJ-JDA", "RJ-MINES", "RJ-PHED", "RJ-RHB"]},
           "GJ": {"dated": "2026-11-01", "ids": ["GJ-GIDC", "GJ-GMDC", "GJ-SMC", "GJ-WSB"]},
           "MH": {"dated": "2026-11-01", "ids": ["MH-MMRDA", "MH-NMC", "MH-PMC", "MH-PMRDA"]},
           "DNHDD": {"dated": "2026-11-01", "ids": ["DNHDD-DMC", "DNHDD-DIU-MC", "DNHDD-SMC"]}}

PAST_NAMES = {
    "RJ": [{"name": "Synthetic Rajasthan Housing Board", "buyer": "RJ-RHB", "from": "1970-01-01", "to": None}],
    "GJ": [{"name": "Synthetic Gujarat Water Supply Board", "buyer": "GJ-WSB", "from": "1979-01-01", "to": None}],
    "MH": [{"name": "Synthetic Bombay Metropolitan Region Development Authority", "buyer": "MH-MMRDA",
            "from": "1975-01-01", "to": "1996-12-31"},
           {"name": "Synthetic Mumbai Metropolitan Region Development Authority", "buyer": "MH-MMRDA",
            "from": "1997-01-01", "to": None},
           {"name": "Synthetic Nagpur Municipal Corporation", "buyer": "MH-NMC", "from": "1951-01-01", "to": None}],
    "DNHDD": [{"name": "Synthetic Diu Municipal Council", "buyer": "DNHDD-DIU-MC", "from": "1988-01-01",
               "to": None}],
}
VERIFIED = {"RJ-JDA", "RJ-MINES", "RJ-PHED", "GJ-GIDC", "GJ-GMDC", "GJ-SMC", "MH-PMC", "MH-PMRDA", "DNHDD-DMC",
            "DNHDD-SMC"}


def listed_missing(both_names=False):
    rows = [{"jurisdiction": "RJ", "name": "Synthetic Rajasthan Housing Board"},
            {"jurisdiction": "GJ", "name": "Synthetic Gujarat Water Supply Board"},
            {"jurisdiction": "MH", "name": "Synthetic Mumbai Metropolitan Region Development Authority"},
            {"jurisdiction": "MH", "name": "Synthetic Nagpur Municipal Corporation"},
            {"jurisdiction": "DNHDD", "name": "Synthetic Diu Municipal Council"}]
    if both_names:
        rows.append({"jurisdiction": "MH", "name": "Synthetic Bombay Metropolitan Region Development Authority"})
    return rows


# ---------------------------------------------------------------- exit
def exit_notices(uncertain=False):
    rows = [{"id": "SYN-DNHDD-X1", "date": "2026-11-12", "division": "DNHDD-PWD-DIV-SLV",
             "district_text": "U.T. of Dadra & Nagar Haveli"},
            {"id": "SYN-DNHDD-X2", "date": "2026-11-12", "division": "DNHDD-PWD-DIV-DMN", "district_text": "Daman"},
            {"id": "SYN-DNHDD-X3", "date": "2026-11-13", "division": "DNHDD-PWD-DIV-DIU", "district_text": "Diu"}]
    if uncertain:
        rows.append({"id": "SYN-DNHDD-X4", "date": "2026-11-13", "division": "DNHDD-PWD-DIV-DMN",
                     "district_text": "Damao"})
    return rows


DISTRICT_CAPTURE = {"tender": "SYN-RJ-DIST-2026-88", "issuer": "RJ-JDA", "ref": "JDA/2026-27/35",
                    "evidence": {"kind": "signed-notice", "captured_on": "2026-11-06"}}


def state_index(complete=True):
    return {"state": "RJ", "dated": "2026-11-06", "complete": complete,
            "rows": [{"issuer": "RJ-JDA", "ref": "JDA/2026-27/31"}, {"issuer": "RJ-JDA", "ref": "JDA/2026-27/32"},
                     {"issuer": "RJ-PHED", "ref": "PHED/JDR/2026-27/14"}]}
