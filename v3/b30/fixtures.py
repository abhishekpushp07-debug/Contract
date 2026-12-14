"""B30 synthetic fixtures. Every value is invented or a labelled synthetic replica; nothing was observed."""
import hashlib
from copy import deepcopy

SYNTHETIC = True

# Public reference shapes quoted in the phase spec, used here only as synthetic replicas.
NHAI_REF = "2026_NHAI_295749_1"
GEM_REF = "GEM/2026/B/7987573"
NHAI_ROUTE = "SYN-NHAI-PORTAL"
GEM_ROUTE = "SYN-GEM-PORTAL"
NHAI_ORIGIN = "https://nhai-tenders.invalid"
NHAI_OWNER = "SYN NHAI"
NHAI_ISSUER = "SYN NHAI PIU Example"


def rev(ref, n):
    """Deterministic synthetic revision identifier: 'rev-' and 16 hex digits."""
    return "rev-" + hashlib.sha256(("%s#%d" % (ref, n)).encode("utf-8")).hexdigest()[:16]


# ================================================================ group 1: persistent records
def observation(version="r2", pointer="evidence:SYN-CAP-0102", body=None, at="2026-12-10T09:30:00+05:30"):
    text = body if body is not None else "SYN notice body %s version %s closing 2026-12-22 15:00" % (NHAI_REF, version)
    return {"source": NHAI_ROUTE, "version": "%s@%s" % (NHAI_REF, version), "observed_at": at, "body": text,
            "pointer": pointer, "synthetic": True}


def earlier_observation():
    return observation("r1", "evidence:SYN-CAP-0101", at="2026-12-08T11:00:00+05:30")


def sibling_observation():
    return {"source": GEM_ROUTE, "version": GEM_REF + "@r1", "observed_at": "2026-12-09T10:00:00+05:30",
            "body": "SYN bid body %s" % GEM_REF, "pointer": "evidence:SYN-CAP-0201", "synthetic": True}


def notice(lot_count=3):
    return {"id": "SYN-N-295749", "source": NHAI_ROUTE, "version": "r2", "ref": NHAI_REF, "lot_count": lot_count,
            "title": "SYN four-laning package, three lots", "synthetic": True}


def lots(n=3):
    return [{"lot_no": "%02d" % i, "ref": "%s/L%02d" % (NHAI_REF, i)} for i in range(1, n + 1)]


def sibling_notice():
    return {"id": "SYN-N-7987573", "source": GEM_ROUTE, "version": "r1", "ref": GEM_REF, "lot_count": 2,
            "title": "SYN goods bid, two lots", "synthetic": True}


def sibling_lots():
    return [{"lot_no": "01", "ref": GEM_REF + "/L01"}, {"lot_no": "02", "ref": GEM_REF + "/L02"}]


DOC_NIT = NHAI_ORIGIN + "/nit/295749/nit.pdf"
DOC_CORR = NHAI_ORIGIN + "/nit/295749/corrigendum-1.pdf"
NIT_TEXT = "SYN notice inviting tender for package 295749; bid security as per clause 4."
CORR_TEXT = "SYN corrigendum 1: closing moved to 22 December 2026, 15:00."
FILE_B64 = "JVBERi0xLjQKJVNZTlRIRVRJQwolJUVPRgo="  # a synthetic placeholder PDF envelope


def raw_record():
    return {"id": "SYN-N-295749", "issuer": NHAI_ISSUER, "route": NHAI_ROUTE,
            "fields": {"ref": NHAI_REF, "title": "SYN four-laning package, three lots",
                       "closing": "2026-12-22T15:00:00+05:30", "officer_phone": "SYN-RESTRICTED",
                       "internal_note": "SYN private triage note"},
            "documents": [{"id": "doc-nit", "url": DOC_NIT, "owner": NHAI_OWNER, "class": "notice",
                           "text": NIT_TEXT, "file_b64": FILE_B64},
                          {"id": "doc-corr", "url": DOC_CORR, "owner": NHAI_OWNER, "class": "notice",
                           "text": CORR_TEXT, "file_b64": FILE_B64}],
            "synthetic": True}


def channels():
    return [{"issuer": NHAI_ISSUER, "route": NHAI_ROUTE, "fields": ["ref", "title", "closing"]}]


RIGHTS_AT = "2026-12-12T00:00:00Z"


def terms(link_only=()):
    """Synthetic dated terms: link for the notice folder; text display per document unless reduced to link only."""
    rules = [{"id": "nhai-link", "action": "link", "path": "/nit/", "owner": NHAI_OWNER, "class": "notice",
              "effect": "allow", "start": "2026-11-01T00:00:00Z", "end": "2027-06-01T00:00:00Z"}]
    for doc_id, url in (("doc-nit", DOC_NIT), ("doc-corr", DOC_CORR)):
        if doc_id not in link_only:
            rules.append({"id": "nhai-text-" + doc_id, "action": "display_text", "path": url[len(NHAI_ORIGIN):],
                          "owner": NHAI_OWNER, "class": "notice", "effect": "allow",
                          "start": "2026-11-01T00:00:00Z", "end": "2027-06-01T00:00:00Z"})
    return [{"id": "terms-nhai-1", "origin": NHAI_ORIGIN, "url": NHAI_ORIGIN + "/terms",
             "observed_at": "2026-11-01T00:00:00Z", "evidence": "synthetic terms page", "rules": rules}]


E1_ROWS = [("%s/P%02d" % (NHAI_REF[:-2], i), 1) for i in range(1, 7)]


def scan(edition="SYN-ED-NHAI-0001", scan_id="S1", source=NHAI_ROUTE, bump=(), extra=(), drop_last=False,
         at="2026-12-10T10:00:00+05:30"):
    """Synthetic three-page result scan of two notices per page; `bump` raises the revision of named refs."""
    rows = [(ref, n + (1 if ref in bump else 0)) for ref, n in E1_ROWS] + list(extra)
    pages = []
    for i in range(0, len(rows), 2):
        page = {"page_id": "%s:p%d" % (scan_id, i // 2 + 1),
                "rows": [{"ref": ref, "revision": rev(ref, n)} for ref, n in rows[i:i + 2]]}
        pages.append(page)
    pages[0]["declared_pages"] = len(pages)
    if drop_last:
        pages = pages[:-1]
    return {"source": source, "edition_id": edition, "scan_id": scan_id, "scanned_at": at, "pages": pages,
            "synthetic": True}


BUMPED = E1_ROWS[2][0]


def second_scan(drop_last=False):
    """Edition 2: one corrigendum raises a revision; the total stays three pages."""
    return scan("SYN-ED-NHAI-0002", "S2", bump=(BUMPED,), drop_last=drop_last, at="2026-12-11T10:00:00+05:30")


def sibling_scan():
    rows = [{"ref": GEM_REF, "revision": rev(GEM_REF, 1)}]
    return {"source": GEM_ROUTE, "edition_id": "SYN-ED-GEM-0001", "scan_id": "G1",
            "scanned_at": "2026-12-10T10:05:00+05:30",
            "pages": [{"page_id": "G1:p1", "declared_pages": 1, "rows": rows}], "synthetic": True}


def g1_bundle():
    return {"observation": observation(), "notice": notice(), "lots": lots(), "prior_scan": scan(),
            "scan": second_scan(),
            "raw": raw_record(), "channels": channels(), "terms": terms(), "at": RIGHTS_AT}


def copy(obj):
    return deepcopy(obj)


# ================================================================ group 2: freshness policy
CPWD = "SYN-CPWD-ETENDER"
RAIL = "SYN-RAIL-IREPS"
BUDGETS = {CPWD: {"notices": 60, "files": 1440, "changes": 30}, RAIL: {"notices": 120, "files": 2880, "changes": 240}}


def t(hhmm, day="2026-12-10"):
    """An IST wall-clock instant on the synthetic audit day."""
    return "%sT%s:00+05:30" % (day, hhmm)


def age_checks(advance_invitation=False):
    rows = [{"id": "c%d" % i, "source": src, "class": kind, "at": t(at), "outcome": "ok"}
            for i, (src, kind, at) in enumerate([(CPWD, "notices", "10:00"), (CPWD, "files", "10:00"),
                                                 (CPWD, "changes", "10:00"), (RAIL, "notices", "09:30"),
                                                 (RAIL, "files", "09:30"), (RAIL, "changes", "09:30")], 1)]
    if advance_invitation:
        rows.append({"id": "c7", "source": CPWD, "class": "notices", "at": t("10:45"), "outcome": "ok"})
    return rows


LAG_EDITION = {"id": "SYN-ED-PRIV-0003", "after": ["R27", "R29"], "synthetic": True}


def lag_results(drop_publication=False):
    rows = [{"id": "SYN-CPWD-NIT-41", "edition": LAG_EDITION["id"], "clock": "private",
             "issuer_published_at": t("10:00"), "discovered_at": t("10:24"), "searchable_at": t("10:37")},
            {"id": "SYN-CPWD-NIT-42", "edition": LAG_EDITION["id"], "clock": "private",
             "issuer_published_at": t("11:05"), "discovered_at": t("11:12"), "searchable_at": t("11:20")},
            {"id": "SYN-CPWD-NIT-43", "edition": LAG_EDITION["id"], "clock": "private",
             "issuer_published_at": "2026-12-10", "discovered_at": t("12:02"), "searchable_at": t("12:10")},
            {"id": "SYN-CPWD-NIT-44", "edition": "SYN-ED-PROD-0001", "clock": "production",
             "issuer_published_at": t("10:00"), "discovered_at": t("10:05"), "searchable_at": t("10:06")}]
    if drop_publication:
        del rows[0]["issuer_published_at"]
    return rows


def card(record_id="SYN-N-CPWD-41", until="2026-12-10T05:30:00Z"):
    return {"id": record_id, "verified_at": "2026-12-10T04:30:00Z", "verified_until": until,
            "facts": [{"label": "Closing", "value": "2026-12-22 15:00 IST", "as_of": "2026-12-10"},
                      {"label": "Estimated cost", "value": "INR 1,20,00,000", "as_of": "2026-12-08"}],
            "links": [{"label": "Official notice", "url": "https://cpwd-etender.invalid/nit/41.pdf", "permitted": True},
                      {"label": "Mirror copy", "url": "https://mirror.invalid/41", "permitted": False}],
            "synthetic": True}


def schedule(start_hour=9):
    rows = []
    for i in range(4):
        a = start_hour * 60 + 15 * i
        rows.append({"window": "W%d" % (i + 1), "start": t("%02d:%02d" % divmod(a, 60)),
                     "end": t("%02d:%02d" % divmod(a + 15, 60))})
    return rows


def runs(catch_up=False):
    rows = [{"run": "R1", "window": "W1", "at": t("09:01"), "outcome": "ok"},
            {"run": "R2", "window": "W2", "at": t("09:16"), "outcome": "ok"},
            {"run": "R3", "window": "W3", "at": t("09:46"), "outcome": "missed", "reason": "runner-sleep"},
            {"run": "R4", "window": "W4", "at": t("09:47"), "outcome": "ok"}]
    if catch_up:
        rows.append({"run": "R3c", "recovers": "W3", "at": t("09:50"), "outcome": "ok"})
    return rows


GEM_SRC = "SYN-GEM-PORTAL"


def verify_checks(failed_retry=False):
    rows = [{"id": "v1", "source": CPWD, "class": "notices", "at": t("10:00"), "outcome": "ok"},
            {"id": "v2", "source": GEM_SRC, "class": "notices", "at": "2026-12-10T04:10:00+00:00", "outcome": "ok"}]
    if failed_retry:
        rows.append({"id": "v3", "source": CPWD, "class": "notices", "at": t("10:40"), "outcome": "timeout"})
    return rows


def g2_fixture(failures=True):
    checks = [{"id": "g%d" % i, "source": CPWD, "class": kind, "at": t("10:00"), "outcome": "ok"}
              for i, kind in enumerate(("notices", "files", "changes"), 1)]
    window_runs = [{"run": "G1", "window": "W1", "at": t("10:01"), "outcome": "ok"}]
    if failures:
        for i, (kind, at, outcome) in enumerate([("notices", "10:20", "timeout"), ("changes", "10:35", "http-error"),
                                                 ("notices", "10:50", "login-shell")], 4):
            checks.append({"id": "g%d" % i, "source": CPWD, "class": kind, "at": t(at), "outcome": outcome})
            window_runs.append({"run": "G%d" % (i - 2), "window": "W%d" % (i - 2), "at": t(at), "outcome": "missed",
                                "reason": outcome})
    return {"source": CPWD, "checks": checks, "budgets": {CPWD: dict(BUDGETS[CPWD])}, "now": t("11:05"),
            "card": card(), "schedule": schedule(10), "runs": window_runs, "zone": "IST",
            "edition": dict(LAG_EDITION), "results": lag_results(), "target": 30}


# ================================================================ group 3: drift alarms
BR_COLUMNS = {"ref": "Tender ID", "title": "Title", "deadline": "Bid Submission End Date"}
BR_REFS = ["SYN/BR/RCD/2026/%04d" % i for i in range(101, 106)]


def accepted_scan():
    return {"scan": "SYN-SCAN-BR-0101", "rows": [{"ref": r, "title": "SYN road work %d" % i,
                                                  "deadline": "2026-12-%02d 15:00" % (20 + i)}
                                                 for i, r in enumerate(BR_REFS)]}


def candidate_scan(renamed=False):
    column = "Bid Submission Closing Date" if renamed else BR_COLUMNS["deadline"]
    rows = []
    for i, r in enumerate(BR_REFS):
        deadline = "2026-12-%02d 15:00" % (20 + i + (3 if i == 2 else 0))  # one corrigendum extends ref 0103
        rows.append({"Tender ID": r, "Title": "SYN road work %d" % i, column: deadline})
    return {"scan": "SYN-SCAN-BR-0102", "columns": ["Tender ID", "Title", column], "rows": rows}


def sibling_loss_inputs():
    accepted = {"scan": "SYN-SCAN-UP-0040", "rows": [{"ref": "SYN/UP/PWD/2026/0007", "title": "SYN culvert",
                                                      "deadline": "2026-12-28 17:00"}]}
    candidate = {"scan": "SYN-SCAN-UP-0041", "columns": ["Tender ID", "Title", "Bid Submission End Date"],
                 "rows": [{"Tender ID": "SYN/UP/PWD/2026/0007", "Title": "SYN culvert",
                           "Bid Submission End Date": "2026-12-28 17:00"}]}
    return accepted, candidate


def paging(collapsed=False):
    return {"source": "SYN-UP-ETENDER", "total_hits": 47, "page_size": 10,
            "pages": [10] if collapsed else [10, 10, 10, 10, 7]}


PAGE_HISTORY = [{"window": "2026-12-03", "pages": 5, "complete": True},
                {"window": "2026-12-06", "pages": 5, "complete": True},
                {"window": "2026-12-09", "pages": 2, "complete": False}]


def sibling_paging():
    return ({"source": "SYN-MH-DISTRICT", "total_hits": 6, "page_size": 10, "pages": [6]},
            [{"window": "2026-12-06", "pages": 1, "complete": True}])


WB_REFS = ["SYN/WB/PWD/2026/0011", "SYN/WB/PWD/2026/0012", "SYN/WB/PWD/2026/0013"]


def snapshots(changing=False):
    days = ["2026-12-08T10:00:00+05:30", "2026-12-09T10:00:00+05:30", "2026-12-10T10:00:00+05:30"]
    if changing:
        return [{"at": d, "refs": WB_REFS[:i + 1]} for i, d in enumerate(days)]
    return [{"at": d, "refs": list(WB_REFS)} for d in days]


def issuer_board(newer=False):
    refs = [{"ref": "SYN / WB / PWD / 2026 / 0012", "dated": "2026-12-05"}]
    if newer:
        refs.append({"ref": "SYN/WB/PWD/2026/0019", "dated": "2026-12-09"})
    return {"id": "SYN-WB-PWD-BOARD", "route": "SYN-WB-WBTENDERS", "refs": refs}


def sibling_board():
    return {"id": "SYN-KA-PWD-BOARD", "route": "SYN-KA-KPPP", "refs": [{"ref": "SYN/KA/PWD/2026/0300",
                                                                        "dated": "2026-12-01"}]}


MP_ROUTE = "SYN-MP-MPTENDERS"
MP_HISTORY = [6, 5, 7, 6]


def corrections(zero=False):
    if zero:
        return []
    return ["SYN/MP/CORR/2026/%04d" % i for i in range(1, 6)] + ["SYN / MP / CORR / 2026 / 0003"]


REGISTER_HEADER = ["S.No", "Tender ID", "Title", "Closing"]
GJ_PREVIOUS = ["SYN/GJ/RB/2026/0201", "SYN/GJ/RB/2026/0202", "SYN/GJ/RB/2026/0203"]


def register_pages(kind="zero"):
    if kind == "zero":
        return [{"page_id": "R1:p1", "page_no": 1, "page_count": 1, "table_header": list(REGISTER_HEADER),
                 "result_count": 0, "rows": [], "text": "No records found"}]
    if kind == "login":
        return [{"page_id": "R1:p1", "form": "login", "text": "Session expired. Sign in with your password.",
                 "rows": []}]
    if kind == "partial":
        return [{"page_id": "R2:p%d" % n, "page_no": n, "page_count": 3, "table_header": list(REGISTER_HEADER),
                 "result_count": 25, "rows": ["SYN/GJ/RB/2026/%04d" % (n * 10 + i) for i in range(10)]}
                for n in (1, 2)]
    if kind == "redesign":
        return [{"page_id": "R3:p1", "page_no": 1, "page_count": 1, "table_header": ["Ref", "Name", "Due"],
                 "result_count": None, "rows": [], "text": "Welcome to the new portal"}]
    rows = GJ_PREVIOUS + ["SYN/GJ/RB/2026/0204"]
    return [{"page_id": "R4:p1", "page_no": 1, "page_count": 1, "table_header": list(REGISTER_HEADER),
             "result_count": len(rows), "rows": rows}]


def g3_fixture(redesign=False):
    return {"accepted": accepted_scan(), "candidate": candidate_scan(renamed=redesign), "mapping": dict(BR_COLUMNS),
            "paging": paging(collapsed=redesign), "page_history": list(PAGE_HISTORY),
            "snapshots": snapshots(changing=not redesign), "board": issuer_board(newer=redesign),
            "route": MP_ROUTE, "correction_history": list(MP_HISTORY), "corrections": corrections(zero=redesign),
            "register_pages": register_pages("redesign" if redesign else "full"), "previous": list(GJ_PREVIOUS),
            "header": list(REGISTER_HEADER)}


# ================================================================ group 4: feed contract
FEED_ORIGIN = "https://cpwd-etender.invalid"
FEED_OWNER = "SYN CPWD"


def feed_record(n, emd, publication, closing, closings):
    ref = "SYN/CPWD/EE/2026/%02d" % n
    revisions = [{"id": rev(ref, i), "closing": c, "evidence": "evidence:SYN-CAP-%02d%02d" % (n, i)}
                 for i, c in enumerate(closings, 1)]
    return {"id": "SYN-FEED-%04d" % n, "ref": ref, "title": "SYN civil work %d" % n, "buyer": "SYN CPWD Division 4",
            "emd": emd, "publication": publication, "closing": closing, "zone": "IST",
            "officer_phone": "SYN-RESTRICTED", "internal_note": "SYN private triage note",
            "revisions": revisions, "deadlines": [{"value": c, "cites": r["id"]} for c, r in zip(closings, revisions)],
            "resource": {"id": "res-%02d" % n, "url": "%s/nit/%02d.html" % (FEED_ORIGIN, n), "owner": FEED_OWNER,
                         "class": "notice"},
            "synthetic": True}


def feed_records(blank_exemption=False, cite_previous=False, date_only_closing=False):
    rows = [feed_record(41, "EMD exempted for registered MSE bidders as stated in the notice", "2026-12-05 10:00",
                        "2026-12-20 15:00", ["2026-12-18 15:00", "2026-12-20 15:00"]),
            feed_record(42, "50,000", "2026-12-06", "2026-12-21 17:00", ["2026-12-21 17:00"]),
            feed_record(43, "", "2026-12-07 11:30", "2026-12-23 12:00", ["2026-12-23 12:00"])]
    if blank_exemption:
        rows[0]["emd"] = ""
    if cite_previous:
        rows[0]["deadlines"][1]["cites"] = rows[0]["revisions"][0]["id"]
    if date_only_closing:
        rows[0]["closing"] = "2026-12-20"
    return rows


def feed_events(late_annulment=False):
    rows = [{"seq": 1, "invitation": "SYN-FEED-0041", "kind": "published", "at": "2026-12-05T10:00:00+05:30",
             "verified": True},
            {"seq": 2, "invitation": "SYN-FEED-0042", "kind": "published", "at": "2026-12-06T09:00:00+05:30",
             "verified": True},
            {"seq": 3, "invitation": "SYN-FEED-0041", "kind": "corrigendum", "at": "2026-12-10T12:00:00+05:30",
             "verified": True},
            {"seq": 4, "invitation": "SYN-FEED-0043", "kind": "published", "at": "2026-12-07T11:30:00+05:30",
             "verified": True}]
    if late_annulment:
        rows.append({"seq": 5, "invitation": "SYN-FEED-0041", "kind": "annulled",
                     "at": "2026-12-22T10:00:00+05:30", "verified": True})
    return rows


FEED_AT = "2026-12-12T00:00:00Z"


def feed_terms(missing=()):
    rules = [{"id": "cpwd-meta-%s" % r["resource"]["id"], "action": "metadata",
              "path": r["resource"]["url"][len(FEED_ORIGIN):], "owner": FEED_OWNER, "class": "notice",
              "effect": "allow", "start": "2026-11-01T00:00:00Z", "end": "2027-06-01T00:00:00Z"}
             for r in feed_records() if r["id"] not in missing]
    return [{"id": "terms-cpwd-1", "origin": FEED_ORIGIN, "url": FEED_ORIGIN + "/terms",
             "observed_at": "2026-11-01T00:00:00Z", "evidence": "synthetic terms page", "rules": rules}]


def g4_fixture(missing=()):
    return {"records": feed_records(), "terms": feed_terms(missing), "at": FEED_AT, "events": feed_events(),
            "candidate_id": "SYN-ED-FEED-0007", "served": "SYN-ED-FEED-0006"}


# ================================================================ group 5: field audit
# Synthetic replica of a dated 36-row reference edition (28 states, eight UTs, two-letter codes).
JURISDICTIONS = {"AP": "Andhra Pradesh", "AR": "Arunachal Pradesh", "AS": "Assam", "BR": "Bihar",
                 "CG": "Chhattisgarh", "GA": "Goa", "GJ": "Gujarat", "HR": "Haryana", "HP": "Himachal Pradesh",
                 "JH": "Jharkhand", "KA": "Karnataka", "KL": "Kerala", "MP": "Madhya Pradesh", "MH": "Maharashtra",
                 "MN": "Manipur", "ML": "Meghalaya", "MZ": "Mizoram", "NL": "Nagaland", "OD": "Odisha", "PB": "Punjab",
                 "RJ": "Rajasthan", "SK": "Sikkim", "TN": "Tamil Nadu", "TS": "Telangana", "TR": "Tripura",
                 "UP": "Uttar Pradesh", "UK": "Uttarakhand", "WB": "West Bengal",
                 "AN": "Andaman and Nicobar Islands", "CH": "Chandigarh",
                 "DH": "Dadra and Nagar Haveli and Daman and Diu", "DL": "Delhi", "JK": "Jammu and Kashmir",
                 "LA": "Ladakh", "LD": "Lakshadweep", "PY": "Puducherry"}
REFERENCE = {"edition": "SYN-JUR-REF-2026-12-01", "dated": "2026-12-01", "codes": dict(JURISDICTIONS),
             "synthetic": True}
BLOCKERS = {"LA": "primary-site-blocked: synthetic challenge page", "LD": "primary-site-unreachable"}
SEED = 3030


def primaries():
    return {c: "SYN-%s-STATE-PORTAL" % c for c in JURISDICTIONS}


def local_draws(drop=()):
    return {c: {"buyer": "SYN %s local body (independent draw)" % n, "selected_by": "SYN independent audit panel",
                "route": "SYN-%s-LOCAL-BOARD" % c} for c, n in JURISDICTIONS.items() if c not in drop}


FROZEN_AT = "2026-12-12T00:00:00+05:30"


def _family(name, prefix, n, matched, *, wrong=(), short_files=(), date_only=(), proposed=100):
    truth, export = [], []
    for i in range(1, n + 1):
        ref = "%s/%04d" % (prefix, i)
        published = "2026-12-0%d" % (i + 1) if i in date_only else "2026-12-0%dT10:00:00+05:30" % (i + 1)
        truth.append({"id": ref, "files": 3, "published_at": published})
        if i in matched:
            export.append({"id": ref, "identity_ok": i not in wrong, "files_found": 2 if i in short_files else 3,
                           "seen_at": "2026-12-0%dT10:%02d:00+05:30" % (i + 1, 10 + 5 * i),
                           "added_at": "2026-12-0%dT11:00:00+05:30" % (i + 1)})
    return {"family": name, "frozen_at": FROZEN_AT, "proposed": proposed, "truth": truth, "export": export,
            "synthetic": True}


def families(duplicate=False):
    rows = [_family("B05-CPWD", "SYN/CPWD/2026", 5, {1, 2, 3, 4}, wrong={2}, short_files={3}),
            _family("B08-NHAI", "SYN/NHAI/2026", 4, {1, 2, 3, 4}, date_only={4}),
            _family("B19-WB", "SYN/WB/2026", 5, {1, 2, 3, 4, 5})]
    if duplicate:
        rows[1]["export"].append(dict(rows[1]["export"][0], added_at="2026-12-05T09:00:00+05:30"))
    return rows


UP_OFFICIAL = {"id": "SYN-OFFICIAL-UP-LIST", "ids": ["SYN/UP/PWD/2026/0011", "SYN/UP/PWD/2026/0012",
                                                     "SYN/UP/PWD/2026/0013"]}
UP_VENDOR = {"id": "SYN-VENDOR-LIST", "leads": [{"lead": "V-1", "official_ref": "SYN/UP/PWD/2026/0011"},
                                                {"lead": "V-2", "official_ref": "SYN/UP/PWD/2026/0012"},
                                                {"lead": "V-3", "official_ref": "SYN/UP/PWD/2026/0021"},
                                                {"lead": "V-4", "official_ref": None}]}
UP_BOARD = {"id": "SYN-UP-PWD-BOARD", "ids": ["SYN/UP/PWD/2026/0021"]}


def vendor_pages(paywall=()):
    return {lead: "paywall" if lead in paywall else "ok" for lead in ("V-1", "V-2", "V-3", "V-4")}


MH_PRIMARY = ["SYN/MH/2026/%04d" % i for i in range(1, 7)]


def fallbacks(all_known=False):
    f1 = [{"id": "SYN/MH/2026/0007", "verified": True}, {"id": "SYN/MH/2026/0008", "verified": True},
          {"id": "SYN/MH/2026/0009", "verified": False}]
    if all_known:
        f1 = [{"id": MH_PRIMARY[i], "verified": True} for i in range(3)]
    return [{"name": "SYN district board replay", "cost": "1500.00", "recovered": f1,
             "unresolved": ["restricted-attachment"]},
            {"name": "SYN print edition", "cost": "900.00", "recovered": [{"id": "SYN/MH/2026/0010", "verified": True}],
             "unresolved": ["date-only-publication"]}]


def decisions(drop_amendment=()):
    rows = {}
    for pid in ("B05", "B06", "B07", "B08", "B11", "B12", "B13", "B14", "B15", "B16", "B17", "B18", "B19"):
        events = {"invitation": "evidence:SYN-%s-INV" % pid, "amendment": "evidence:SYN-%s-AMD" % pid}
        if pid in drop_amendment:
            del events["amendment"]
        rows[pid] = {"rights": "accepted", "monitoring": "accepted", "quality": "accepted", "events": events}
    return rows


SCOPED = {"id": "SYN-ED-SCOPED-0001", "kind": "scoped-edition"}
TRIAL = {"id": "SYN-ED-TRIAL-0001", "kind": "trial"}


def g5_fixture():
    family = _family("B13-UP", "SYN/UP/PWD/2026", 5, {1, 2, 3, 4})
    missed = family["truth"][4]["id"]
    return {"reference": REFERENCE, "primaries": primaries(), "draws": local_draws(), "blockers": dict(BLOCKERS),
            "seed": SEED, "family": family,
            "official": {"id": "SYN-OFFICIAL-UP-LIST", "ids": [t["id"] for t in family["truth"]]},
            "vendor": {"id": "SYN-VENDOR-LIST", "leads": [{"lead": "V-9", "official_ref": missed}]},
            "pages": {"V-9": "ok"}, "board": {"id": "SYN-UP-PWD-BOARD", "ids": [missed]},
            "primary": [r["id"] for r in family["export"]],
            "fallbacks": [{"name": "SYN district board replay", "cost": "1200.00",
                           "recovered": [{"id": missed, "verified": True}], "unresolved": []}],
            "recovered_rows": [{"id": missed, "identity_ok": True, "files_found": 3,
                                "seen_at": "2026-12-13T09:00:00+05:30", "added_at": "2026-12-13T09:00:00+05:30"}],
            "decisions": decisions(), "snapshot": dict(TRIAL)}


# ================================================================ exit
NAMED_GAPS = ["SYN Bihar urban development agency", "SYN Delhi municipal works wing", "SYN Gujarat port board"]


def exit_fixture(drop_comparison=(), open_gap=(), snapshot=None):
    chains = {}
    for pid in ("B05", "B06", "B07", "B08", "B11", "B12", "B13", "B14", "B15", "B16", "B17", "B18", "B19"):
        comparison = {"official_first": "done", "vendor_first": "done"}
        for p, side in drop_comparison:
            if p == pid:
                comparison[side] = None
        chains[pid] = {"invitation": "evidence:SYN-%s-INV" % pid, "events": {"amendment": "evidence:SYN-%s-AMD" % pid},
                       "comparison": comparison}
    return {"chains": chains, "reference": REFERENCE, "primaries": primaries(), "draws": local_draws(),
            "blockers": dict(BLOCKERS), "seed": SEED,
            "audits": {c: "audited-local" if c in BLOCKERS else "audited" for c in JURISDICTIONS},
            "gaps": [{"buyer": b, "status": "open" if b in open_gap else "reconciled"} for b in NAMED_GAPS],
            "decisions": decisions(), "snapshot": dict(snapshot or SCOPED), "trial": g4_fixture(),
            "editions": [scan(), second_scan()], "rollback_source": NHAI_ROUTE,
            "rollback_at": "2026-12-12T09:00:00+05:30"}
