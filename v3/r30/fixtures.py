"""R30 synthetic fixtures; archive-derived rows come from the public sample (not V3-verified)."""
from copy import deepcopy

from v3.r30 import archive as A
from v3.r30.timing import PROFILE_3G

SYNTHETIC = True
HOST = "https://records.example.invalid"
SELECTED_ON = "2026-12-01"
EXECUTED_ON = "2026-12-14"
REPLAYED_ON = "2026-12-15"
STATE_IDS = {"Bihar": "IN-BR", "Jharkhand": "IN-JH", "Puducherry": "IN-PY", "Dadra and Nagar Haveli and Daman and Diu": "IN-DH"}


# ---- group 1: relevance sample ------------------------------------------------------------------
def queries():
    """R30.01 Synthetic dated selection: Hindi, English, reference, short-name and numeric-ID queries."""
    return [
        {"qid": "Q01", "lang": "hi", "kind": "text", "text": "सहरसा"},
        {"qid": "Q02", "lang": "hi", "kind": "text", "text": "संग्रहालय निर्माण"},
        {"qid": "Q03", "lang": "hi", "kind": "text", "text": "आईआईटी कानपुर"},
        {"qid": "Q04", "lang": "hi", "kind": "text", "text": "सड़क"},  # सड़क with precomposed ड़
        {"qid": "Q05", "lang": "en", "kind": "text", "text": "Saharsa museum"},
        {"qid": "Q06", "lang": "en", "kind": "text", "text": "IIT Kanpur"},
        {"qid": "Q07", "lang": "zxx", "kind": "reference", "text": "NIT-04/2026-27"},
        {"qid": "Q08", "lang": "en", "kind": "short_name", "text": "BSBCCL"},
        {"qid": "Q09", "lang": "zxx", "kind": "numeric_id", "text": "4489"},
    ]


def expected():
    """R30.05 Expected invitation IDs per query (judged against the public sample)."""
    iitk = ["iitk-boundary-38", "iitk-dec-47", "iitk-dec-48", "iitk-dec-49"]
    return {"Q01": ["bsbccl-nit04-2026"], "Q02": ["bsbccl-nit04-2026"], "Q03": iitk, "Q04": [],
            "Q05": ["bsbccl-nit04-2026"], "Q06": iitk, "Q07": ["bsbccl-nit04-2026"],
            "Q08": ["bsbccl-nit04-2026", "bsbccl-nit43-2026", "bsbccl-nit82-2025", "bsbccl-rfp14-2026"],
            "Q09": ["ttdc-vehicle-4489"]}


def docs():
    records, _ = A.sample()
    return A.documents(records)


def short():
    records, _ = A.sample()
    return A.short_names(records)


def doc(doc_id, title, department, reference, popularity=0, invitation_id=None, portal="portal-a", verified=True,
        aliases=()):
    """R30 One synthetic search document."""
    return {"doc_id": doc_id, "invitation_id": invitation_id or doc_id, "department": department,
            "department_id": A.department_id(department), "reference": reference, "title": title,
            "lot_titles": [], "aliases": list(aliases), "popularity": popularity, "lots": [],
            "source": {"portal": portal, "locator": f"{HOST}/{portal}/{doc_id}", "verified": verified},
            "synthetic": True}


def department_pairs():
    """R30.02 Short names and numeric IDs with their expected canonical department."""
    dep = {r["id"]: A.department_id(r["buyer"]) for r in A.sample()[0]}
    return [{"query": "BSBCCL", "kind": "short_name", "department_id": dep["bsbccl-nit04-2026"]},
            {"query": "IITK", "kind": "short_name", "department_id": dep["iitk-boundary-38"]},
            {"query": "NLSIU", "kind": "short_name", "department_id": dep["nlsiu-academic-2025"]},
            {"query": "4489", "kind": "numeric_id", "department_id": dep["ttdc-vehicle-4489"]},
            {"query": "52433", "kind": "numeric_id", "department_id": dep["meghalaya-boats-52433"]},
            {"query": "5098", "kind": "numeric_id", "department_id": dep["diu-heritage-5098"]}]


def number_in_other_title():
    """R30.02 Change: another buyer's title carries the numeric identifier 4489."""
    return doc("syn-drain-4489", "Repair of 4489 metre storm drain", "Municipal Corporation Example",
               "MCE/WORKS/2026/77")


def popular_digits_title():
    """R30.03 Change: a popular title with the reference's digits; its own reference differs by one digit."""
    return doc("syn-popular-nit40", "Bihar NIT 04 2026 27 consolidated works progress list",
               "Bihar State Building Construction Corporation Ltd.", "NIT-40/2026-27", popularity=500)


def portal_copies(n=2):
    """R30.04 Copies of one synthetic invitation on different portals with slightly different headlines."""
    heads = ["Construction of district library building, Saharsa", "Construction of District Library Building - Saharsa",
             "Constn. of district library bldg at Saharsa"]
    return [doc(f"syn-lib-copy-{i + 1}", heads[i], "Bihar State Building Construction Corporation Ltd.",
                "NIT-91/2026-27", invitation_id="syn-library-nit91", portal=f"portal-{'abc'[i]}",
                aliases=["district library"]) for i in range(n)]


def library_sibling():
    return doc("syn-hostel-nit92", "Construction of district library annexe hostel, Saharsa",
               "Bihar State Building Construction Corporation Ltd.", "NIT-92/2026-27", aliases=["district library"])


# ---- group 2: district controls -----------------------------------------------------------------
BUILDINGS = [{"name": "Darbhanga House", "district_id": "IN-DL-NEW-DELHI", "state_id": "IN-DL", "synthetic": True}]


def registry():
    """R30.06 Bundled directory districts plus one synthetic New Delhi row (absent from the directory)."""
    rows = A.bihar_districts()
    rows["IN-DL-NEW-DELHI"] = {"district_id": "IN-DL-NEW-DELHI", "state_id": "IN-DL", "label": "New Delhi",
                               "names": ["New Delhi"], "active": True, "synthetic": True}
    return rows


def archive_lots(tender_id="bsbccl-nit04-2026"):
    """R30.06/R30.08 District lots from the public sample: worksite text, state ID and evidence locator."""
    record = next(r for r in A.sample()[0] if r["id"] == tender_id)
    lots = []
    for lot in record["lots"]:
        clause = {"locator": lot["evidence"][0]["url"], "quote": lot["evidence"][0]["note"]} if lot["evidence"] else None
        lots.append({"lot_key": f"{tender_id}/{lot['id']}", "invitation_id": tender_id, "lot": lot["id"],
                     "title": lot["title"],
                     "assignments": [{"role": "worksite", "state_id": STATE_IDS.get(lot.get("state")),
                                      "text": lot.get("district"), "clause": clause},
                                     {"role": "issuer", "state_id": "IN-BR", "text": "Patna", "clause": None}]})
    return lots


def delhi_house(lot):
    """R30.06 Change: the local site becomes a Delhi office named Darbhanga House."""
    changed = deepcopy(lot)
    changed["assignments"][0] = {"role": "worksite", "state_id": "IN-DL", "text": "Darbhanga House, New Delhi",
                                 "clause": {"locator": f"{HOST}/nit04/site.pdf#page=2", "quote": "synthetic"}}
    changed["title"] = "Repairs at Darbhanga House office"
    return changed


def madhepura_lot():
    """R30.08 Change: a neighbouring district's lot added under the same Saharsa invitation."""
    return {"lot_key": "bsbccl-nit04-2026/03", "invitation_id": "bsbccl-nit04-2026", "lot": "03",
            "title": "Synthetic hostel block near the Saharsa border",
            "assignments": [{"role": "worksite", "state_id": "IN-BR", "text": "Madhepura",
                             "clause": {"locator": f"{HOST}/nit04/lot03.pdf#page=1", "quote": "synthetic"}}],
            "synthetic": True}


def airport():
    """R30.07 Synthetic national airport lots and their permitted documents (no real AAI record is used)."""
    lots = [{"lot_key": "SYN-AAI-DBR/01", "authority": "Airports Authority of India",
             "indexed_district_id": "IN-BR-DARBHANGA", "document_id": "D-DBR"},
            {"lot_key": "SYN-AAI-PAT/01", "authority": "Airports Authority of India",
             "indexed_district_id": "IN-BR-PATNA", "document_id": "D-PAT"}]
    documents = {
        "D-DBR": {"access": "permitted", "clauses": {"work_location": {
            "text": "Terminal apron, Darbhanga", "state_id": "IN-BR", "locator": f"{HOST}/aai/dbr.pdf#page=3"}}},
        "D-PAT": {"access": "permitted", "clauses": {"work_location": {
            "text": "Cargo shed, Patna", "state_id": "IN-BR", "locator": f"{HOST}/aai/pat.pdf#page=2"}}}}
    return lots, documents


def issuer_lot(blank_site=False):
    """R30.09 A Saharsa-office lot; the change supplies a full issuer address and blanks the work location."""
    worksite = {"role": "worksite", "state_id": "IN-BR", "text": "" if blank_site else "Saharsa",
                "clause": None if blank_site else {"locator": f"{HOST}/ee-saharsa/nit7.pdf#page=1", "quote": "synthetic"}}
    issuer = {"role": "issuer", "state_id": "IN-BR",
              "text": "Office of the Executive Engineer, Building Division, Saharsa" if blank_site else "Saharsa",
              "clause": None}
    return {"lot_key": "SYN-EE-SHR/07", "invitation_id": "SYN-EE-SHR", "lot": "07", "title": "Synthetic culvert",
            "assignments": [worksite, issuer], "synthetic": True}


def field_rows():
    """R30.10 Candidate field examples; locators point at reserved hosts (no official copy is in the repo)."""
    return [{"example_id": "F1", "field": "district", "expected": "IN-BR-SAHARSA", "observed": "IN-BR-SAHARSA",
             "evidence_locator": f"{HOST}/f1.pdf#page=1"},
            {"example_id": "F2", "field": "closing", "expected": "2026-06-22T15:00", "observed": "2026-06-22T15:00",
             "evidence_locator": f"{HOST}/f2.pdf#page=1"},
            {"example_id": "F3", "field": "district", "expected": "IN-BR-DARBHANGA", "observed": "IN-BR-DARBHANGA",
             "evidence_locator": f"{HOST}/f3.pdf#page=1"},
            {"example_id": "F4", "field": "estimate", "expected": 136162606, "observed": None,
             "evidence_locator": None}]


# ---- group 3: accessible design -----------------------------------------------------------------
def glass_labels():
    """R30.11 Maroon labels on the glass buttons; sizes and text boxes as measured at 320 px on the archive build."""
    def label(label_id, element, text_box, font_px=13):
        return {"id": label_id, "color": "#570e24", "font_px": font_px, "weight": 650, "element": element,
                "text_box": text_box}
    return [label("search", (64.4, 40), (10, 11.3, 44.4, 16)),
            label("filters-toggle", (96.5, 44), (29, 13.3, 39.5, 16)),
            label("more-filters", (260, 44), (79.4, 13.3, 125.2, 16)),
            label("show-results", (260, 44), (86, 13.5, 88.1, 17), font_px=14)]


LONG_DEPARTMENT = "Meghalaya Public Works Department, Roads, Central Road Branch"  # longest archive buyer


def filter_boxes(width, spill=False):
    """R30.12 Filter hit areas in one column (x, y, w, h); `spill` grows the department box without reflow."""
    inner, x = width - 60, 30
    rows = [("more-filters", 44), ("scope-all", 40), ("state", 44), ("district", 44), ("category", 44),
            ("department", 44), ("amended", 43), ("show-results", 44)]
    boxes, y = [], 391
    for control_id, height in rows:
        grown = 66 if spill and control_id == "department" else height
        boxes.append({"id": control_id, "box": (x, y, inner / 2 if control_id == "scope-all" else inner, grown),
                      "opens": True})
        y += height + (35 if control_id in ("state", "district", "category") else 10)
    return boxes


def department_trigger(width, label="All departments"):
    """R30.12 The department trigger keeps one line (ellipsis) and carries the full name in title/description."""
    return {"width": width, "label": label, "title": label, "described_by_text": label, "height": 44,
            "white_space": "nowrap", "text_overflow": "ellipsis"}


def tab_steps(activate_next=False):
    """R30.13 Keyboard trace through the filter-group tabs (focus ring width, roles, names, selection)."""
    steps = [{"key": "Tab", "focused": "tab-0", "role": "tab", "name": "Value", "focus_ring_px": 3,
              "selected": ["tab-0"]}]
    if activate_next:
        steps += [{"key": "ArrowRight", "focused": "tab-1", "role": "tab", "name": "Dates", "focus_ring_px": 3,
                   "selected": ["tab-1"]},
                  {"key": "Enter", "focused": "tab-1", "role": "tab", "name": "Dates", "focus_ring_px": 3,
                   "selected": ["tab-1"]}]
    return steps


def readable_state(reduced=False, scale=1.0):
    """R30.14 Observed controls; reduced motion stops animations and 200% text wraps without clipping."""
    ids = ["search", "filters-toggle", "more-filters", "department", "tab-0", "load-more"]
    return {"reduced_motion": reduced, "text_scale": scale, "page_overflow_px": 0,
            "elements": [{"id": i, "clipped": False, "usable": True, "animating": not reduced and i == "load-more"}
                         for i in ids]}


def card_fields(combined=False):
    """R30.15 Narrow (320 px) card fields; the change combines a Hindi title, rupees and an unbroken reference."""
    title = "बाबा कारू खिरहर संग्रहालय भवन का निर्माण, सहरसा" if combined else "Baba Karu Khirhar Museum building"
    reference = "BSBCCL/NIT-04/2026-27/WORK-02/SAHARSA/MUSEUM/R3" if combined else "NIT-04/2026-27"
    amount = "₹13,61,62,606" if combined else "₹2,31,92,994"
    return [{"field": "title", "source": title, "visible": title, "scroll_width": 262, "client_width": 262,
             "scroll_height": 66 if combined else 44, "client_height": 66 if combined else 44, "clips_y": True},
            {"field": "reference", "source": reference, "visible": reference, "scroll_width": 262,
             "client_width": 262, "scroll_height": 38 if combined else 19, "client_height": 38 if combined else 19},
            {"field": "estimate", "source": amount, "visible": amount, "scroll_width": 120, "client_width": 120,
             "scroll_height": 20, "client_height": 20},
            {"field": "buyer", "source": "Bihar State Building Construction Corporation Ltd.",
             "visible": "Bihar State Building Construction Corporation Ltd.", "scroll_width": 262, "client_width": 262,
             "scroll_height": 40, "client_height": 40}]


def tab_styles(reduced=True):
    """R30-3 Computed cues for a selected and an unselected filter tab (from app/globals.css values)."""
    selected = {"font_weight": 735, "outline_px": 0, "underline": False, "indicator_under": True,
                "indicator_animating": not reduced, "aria_selected": True}
    other = {"font_weight": 550, "outline_px": 0, "underline": False, "indicator_under": False,
             "indicator_animating": False, "aria_selected": False}
    return selected, other


# ---- group 4: slow connections ------------------------------------------------------------------
def runs(warm_second=False):
    """R30.16 Two runs of the same query; the change warms only the second run in the first run's context."""
    return [{"run_id": "R1", "context": "C1", "query": "museum", "warm": False, "cached_assets": 0,
             "submit_ms": 1000.0, "card_ms": 1460.0},
            {"run_id": "R2", "context": "C1" if warm_second else "C2", "query": "museum", "warm": warm_second,
             "cached_assets": 14 if warm_second else 0, "submit_ms": 900.0, "card_ms": 1210.0 if warm_second else 1350.0}]


def timing_entry(render_delay=0.0):
    """R30.17 One search on one performance clock; the change adds a fixed delay after the last byte."""
    return {"clocks": ["page-timeOrigin"] * 4, "request_start": 10.0, "response_start": 172.5,
            "response_end": 190.0, "card_ready": 236.0 + render_delay}


def assets(latin_ext=False):
    """R30.18 Transfer log for a Hindi-heavy results page (sizes are synthetic but realistic)."""
    rows = [{"url": "/_next/static/media/noto-devanagari.woff2", "kind": "font", "family": "Noto Sans Devanagari",
             "bytes": 61200, "ranges": [(0x0900, 0x097F), (0x1CD0, 0x1CFF), (0xA8E0, 0xA8FF)]},
            {"url": "/_next/static/media/inter-latin.woff2", "kind": "font", "family": "Inter",
             "bytes": 48300, "ranges": [(0x0000, 0x00FF)]},
            {"url": "/_next/static/chunks/main.js", "kind": "script", "bytes": 120400, "used_bytes": 71000},
            {"url": "/_next/static/css/app.css", "kind": "style", "bytes": 9800}]
    if latin_ext:
        rows.append({"url": "/_next/static/media/inter-latin-ext.woff2", "kind": "font", "family": "Inter",
                     "bytes": 85100, "ranges": [(0x0100, 0x024F), (0x1E00, 0x1EFF)]})
    return rows


HINDI_PAGE = "सहरसा संग्रहालय भवन निर्माण 22 Jun 2026 Saharsa museum NIT-04/2026-27"


def hindi_baseline():
    return {c: "Noto Sans Devanagari" for c in sorted(set(HINDI_PAGE)) if 0x0900 <= ord(c) <= 0x097F}


def stream_events(paused=False):
    """R30.19 A large response in timed chunks; the change pauses after the first chunk until the timeout."""
    if paused:
        return [{"t": 0, "kind": "indicator_on"}, {"t": 400, "kind": "chunk"}, {"t": 30000, "kind": "timeout"},
                {"t": 30000, "kind": "indicator_off"}, {"t": 30000, "kind": "recovery"}]
    return [{"t": 0, "kind": "indicator_on"}] + [{"t": 400 * i, "kind": "chunk"} for i in range(1, 6)] + \
        [{"t": 2050, "kind": "indicator_off"}, {"t": 2050, "kind": "card"}]


def g3_trials(delay_one=False):
    """R30.20 Eight trials on the pinned 3G profile with a warm asset cache."""
    base = [620, 655, 640, 702, 611, 690, 648, 633]
    if delay_one:
        base[3] = 1001
    return [{"trial": f"T{i + 1}", "profile": dict(PROFILE_3G), "cache": "warm-assets", "submit_ms": 100.0 * i,
             "action_ms": 100.0 * i + ms} for i, ms in enumerate(base)]


# ---- group 5: search acceptance -----------------------------------------------------------------
def official_clause():
    """R30.22 Dated clause for lot 02 (archive transcription of the 13 June 2026 corrigendum; stand-in)."""
    return {"lot_key": "bsbccl-nit04-2026/02", "revision": 3, "tz": "Asia/Kolkata", "closing": "2026-06-22T15:00",
            "clause": "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/13062026115809.pdf#page=1",
            "dated": "2026-06-13"}


def shown(closing="2026-06-22T15:00", tz="Asia/Kolkata"):
    return {"lot_key": "bsbccl-nit04-2026/02", "revision": 3, "tz": tz, "closing": closing}


def paging_docs():
    return [d for d in docs() if "PWD" in d["aliases"]]


def pwd_insert():
    """R30.23 Change: a higher-ranked match inserted into the serving index between page requests."""
    return doc("syn-pwd-new", "Synthetic urgent road repair", "Public Works Department, Example", "PW/SYN/1/2026",
               popularity=100, aliases=["PWD"])


def latency_trials(slow_render=False):
    """R30.24 Ten trials: submit, last response byte and first usable result (ms on one clock)."""
    rows = [{"trial": f"L{i + 1}", "submit_ms": 0.0, "response_end_ms": 300.0 + 10 * i,
             "usable_ms": 420.0 + 10 * i} for i in range(10)]
    if slow_render:
        rows[6]["usable_ms"] = 2900.0  # same response time, slow render
    return rows


def issues(open_defect=False):
    rows = [{"issue": "I-01", "title": "Reference chip wraps mid-word at 320 px", "status": "resolved"}]
    if open_defect:
        rows.append({"issue": "I-02", "title": "Spinner stays during a stalled search for 30 s", "status": "open"})
    return rows


def trials(pending=False):
    rows = [{"trial": "D-01", "kind": "desktop_sample", "status": "passed"},
            {"trial": "D-02", "kind": "desktop_sample", "status": "passed"},
            {"trial": "C-01", "kind": "contractor", "participant": "contractor", "setting": "field",
             "status": "passed"}]
    if pending:
        rows.append({"trial": "C-02", "kind": "contractor", "participant": "contractor", "setting": "field",
                     "status": "pending"})
    return rows
