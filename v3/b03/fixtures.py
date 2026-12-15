"""B03 synthetic fixtures modelled on the spec's examples; no value here was observed on a real portal."""
from copy import deepcopy

SYNTHETIC = True
LOCALE = "en-IN"

# ---------------------------------------------------------------- group 1: scan boundaries
PERIOD_START = "2026-03-02"
BINS = [{"id": f"W{n}", "start": s, "end": e} for n, (s, e) in enumerate(
    [("2026-03-02", "2026-03-09"), ("2026-03-09", "2026-03-16"),
     ("2026-03-16", "2026-03-23"), ("2026-03-23", "2026-03-30")], 1)]
CATEGORIES = ("works", "goods", "services")
LOW_MAX = 5


def roster():
    return [{"office_id": "OFF-HQ", "from": "2020-01-01", "to": None},
            {"office_id": "OFF-Q1", "from": "2021-04-01", "to": None},
            {"office_id": "OFF-Q2", "from": "2022-04-01", "to": None},
            {"office_id": "OFF-NEW", "from": "2026-03-16", "to": None}]


def earlier_history():
    """Invitation counts from Dec 2025 to Feb 2026 that set volume strata before the period."""
    rows = [{"office_id": "OFF-HQ", "date": f"2026-0{1 + n % 2}-{10 + n % 18:02d}"} for n in range(40)]
    rows += [{"office_id": "OFF-Q1", "date": "2025-12-11"}, {"office_id": "OFF-Q1", "date": "2026-02-03"}]
    return rows


def period_observations():
    rows = [{"id": f"HQ-{n:02d}", "office_id": "OFF-HQ", "date": f"2026-03-{2 + 3 * n:02d}",
             "category": CATEGORIES[n % 3]} for n in range(9)]
    rows.append({"id": "Q1-01", "office_id": "OFF-Q1", "date": "2026-03-10", "category": "works"})
    rows.append({"id": "NEW-01", "office_id": "OFF-NEW", "date": "2026-03-18", "category": "goods"})
    return rows


def busy_week():
    """Change: the historically quiet OFF-Q1 publishes nine works invitations in week 3."""
    return [{"id": f"Q1-B{n}", "office_id": "OFF-Q1", "date": f"2026-03-{16 + n % 7:02d}",
             "category": "works"} for n in range(9)]


def listing_page(page_no, size=10, total=30, replace_last=None):
    refs = [f"SYN/2026/NIT/{n:04d}" for n in range(total, 0, -1)]
    rows = [{"ref": r} for r in refs[(page_no - 1) * size:page_no * size]]
    if replace_last:
        rows[-1] = {"ref": replace_last}
    return rows


HOST_A = "portal-a.invalid"
HOST_B = "board-b.invalid"
MIDNIGHT = "2026-03-02T00:00"


def windowed_listing():
    a = [{"issuer": "SYN-ISS-A", "ref": f"A-{n:02d}", "event": "invitation", "at": at} for n, at in enumerate(
        ["2026-03-01T09:00", "2026-03-01T11:00", "2026-03-01T15:00", "2026-03-01T18:00", "2026-03-01T21:00",
         "2026-03-02T10:00", "2026-03-02T12:00", "2026-03-03T09:30", "2026-03-03T16:00"], 1)]
    b = [{"issuer": "SYN-ISS-B", "ref": f"B-{n:02d}", "event": "invitation", "at": at} for n, at in enumerate(
        ["2026-03-01T10:00", "2026-03-02T14:00", "2026-03-03T11:00"], 1)]
    return {HOST_A: a, HOST_B: b}


def midnight_insert(listing):
    """Change: a notice published exactly at midnight between W1 and W2 on host A."""
    out = deepcopy(listing)
    out[HOST_A].append({"issuer": "SYN-ISS-A", "ref": "A-MID", "event": "invitation", "at": MIDNIGHT})
    return out


BUDGETS = {HOST_A: 3, HOST_B: 5}
PAGE_SIZE = 3


def chain(total_pages=3, size=5):
    pages = {}
    for p in range(1, total_pages + 1):
        rows = [{"ref": f"R-{(p - 1) * size + i:03d}"} for i in range(1, size + 1)]
        pages[f"t{p}"] = {"rows": rows, "next": f"t{p + 1}" if p < total_pages else None}
    return pages


def fresh_token_repeat(pages):
    """Change: page t3 advertises a fresh token that serves t3's identical rows again."""
    out = deepcopy(pages)
    out["t3"]["next"] = "t3-fresh-91c"
    out["t3-fresh-91c"] = {"rows": deepcopy(out["t3"]["rows"]), "next": "t3-fresh-92d"}
    return out


def resume_listing(total=12):
    """Newest-first listing of synthetic invitation references."""
    return [{"ref": f"INV-{n:03d}"} for n in range(total, 0, -1)]


def insert_before(listing, cursor_ref, new_ref):
    out = deepcopy(listing)
    at = [r["ref"] for r in out].index(cursor_ref)
    out.insert(at, {"ref": new_ref})
    return out


# ---------------------------------------------------------------- group 2: row accounting
WINDOW = "W-2026-03-02"


def page_one():
    """Offsets 2 and 3 are visually identical rows (two separate listing entries)."""
    same = {"ref": "SYN-PWD-0042", "title": "Repair of culvert", "closing": "2026-03-20"}
    return [{"ref": "SYN-PWD-0040", "title": "Ward 3 road", "closing": "2026-03-18"},
            {"ref": "SYN-PWD-0041", "title": "School roof", "closing": "2026-03-19"},
            dict(same), dict(same),
            {"ref": "SYN-PWD-0043", "title": "Drain cleaning", "closing": "2026-03-21"}]


def page_two():
    return [{"ref": "SYN-PWD-0044", "title": "Pump house", "closing": "2026-03-22"},
            {"ref": "SYN-PWD-0045", "title": "Street lights", "closing": "2026-03-23"},
            {"ref": "SYN-PWD-0046", "title": "Boundary wall", "closing": "2026-03-24"}]


def classified_rows():
    kinds = [("T-01", "invitation"), ("T-02", "invitation"), ("T-03", "invitation"), ("T-04", "award"),
             ("T-05", "invitation"), ("T-06", "corrigendum"), ("T-07", "invitation"), ("T-08", "award")]
    return [{"id": i, "kind": k} for i, k in kinds]


def coded_rows():
    rows = classified_rows()
    codes = {"award": "AWARD", "corrigendum": "AMENDMENT", "extension": "AMENDMENT"}
    for r in rows:
        if r["kind"] in codes:
            r["exclusion_code"] = codes[r["kind"]]
    rows.append({"id": "T-09", "kind": "disposal", "exclusion_code": "DISPOSAL"})
    return rows


def duplicate_records():
    return [
        {"id": "R1", "issuer": "SYN-PWD", "ref": "NIT-11/2026-27", "event": "invitation",
         "title": "Road repair ward 4", "closing": "2026-03-20", "refs": ["NIT-11/2026-27"]},
        {"id": "R2", "issuer": "SYN-PWD", "ref": "NIT-11/2026-27", "event": "invitation",
         "title": "Road  repair ward 4", "closing": "2026-03-20", "refs": ["NIT-11/2026-27"]},
        {"id": "R3", "issuer": "SYN-PWD", "ref": "NIT-12/2026-27", "event": "invitation",
         "title": "School boundary wall", "closing": "2026-03-22", "refs": ["NIT-12/2026-27"]},
        {"id": "R5", "issuer": "SYN-WRD", "ref": "WRD-5/2026-27", "event": "invitation",
         "title": "Canal desilting reach 2", "closing": "2026-03-25", "refs": ["WRD-5/2026-27", "PORTAL-2026-5551"]},
        {"id": "R6", "issuer": "SYN-WRD", "ref": "WRD-5A/2026-27", "event": "invitation",
         "title": "Canal desilting reach 2", "closing": "2026-03-25", "refs": ["WRD-5A/2026-27", "PORTAL-2026-5551"]},
    ]


def window_rows():
    """Twelve input rows of one synthetic test window with their dispositions."""
    rows = [{"id": f"row-{n:02d}", "ref": f"T-{n:02d}"} for n in range(1, 13)]
    disp = {f"row-{n:02d}": "accepted" for n in range(1, 8)}
    disp.update({"row-08": "excluded", "row-09": "excluded", "row-10": "excluded",
                 "row-11": "duplicate", "row-12": "unresolved"})
    return rows, disp


def independent_ledger():
    return [f"T-{n:02d}" for n in range(1, 8)]


# ---------------------------------------------------------------- group 3: tender identity
FISCAL = {"SYN-ISS-A": {"start_month": 4, "citation": "synthetic issuer manual s.2"},
          "SYN-ISS-B": {"start_month": 4, "citation": "synthetic issuer manual s.2"}}


def serial_notices():
    return [{"id": "N1", "issuer": "SYN-ISS-A", "ref": "NIT-07", "published": "2026-03-20"},
            {"id": "N2", "issuer": "SYN-ISS-B", "ref": "NIT-07", "published": "2026-03-20"},
            {"id": "N3", "issuer": "SYN-ISS-A", "ref": "NIT-07", "published": "2026-03-27"},
            {"id": "N4", "issuer": "SYN-ISS-B", "ref": "NIT-09/2025-26", "published": "2026-03-05"}]


def printed_refs():
    return [{"id": "P1", "printed": "AB-12/3"}, {"id": "P2", "printed": "CD-45/6"}, {"id": "P3", "printed": "AB-12/3"}]


def lots():
    return [{"code": "L01", "title": "Yard lighting", "deadline": "2026-05-12T15:00+05:30"},
            {"code": "L02", "title": "Gate works", "deadline": "2026-05-18T15:00+05:30"}]


def unnumbered_lots():
    return [{"code": "01", "title": "Pump set", "deadline": "2026-05-20T15:00+05:30"},
            {"code": None, "title": "Spare parts", "deadline": "2026-05-20T15:00+05:30"}]


BYCULLA = {"unit": "SYN-CR-BYCULLA", "reference": "71265093"}


def byculla_meeting(variant="zone"):
    """Synthetic replica of a pre-bid meeting notice for reference 71265093; bytes differ per copy."""
    text = "Tender No. 71265093 Pre-bid meeting on 12.05.2026 at 11:00 hrs"
    body = {"zone": b"%PDF-1.4\n%synthetic zone copy\n", "recompressed": b"%PDF-1.5\n%synthetic recompressed copy\n",
            "corrigendum": b"%PDF-1.4\n%synthetic corrigendum\n"}[variant]
    if variant == "corrigendum":
        text = "Tender No. 71265093 Corrigendum dated 19.05.2026 extends closing"
    return {"unit": BYCULLA["unit"], "source": f"https://rail.invalid/{variant}.pdf", "text": text,
            "bytes": body + text.encode("utf-8")}


VSSC_PARENTS = {"E02/41": "SYN-VSSC-INV-E02-41", "E03/49": "SYN-VSSC-INV-E03-49", "E01/12": "SYN-VSSC-INV-E01-12"}


def vssc_extension(order=("E02/41", "E03/49")):
    """Synthetic replica of one shared extension attachment naming two tenders."""
    text = "Extension of due date. " + " ".join(f"Tender No. {ref} due date extended to 30.06.2026." for ref in order)
    return {"text": text, "bytes": b"%PDF-1.4\n%synthetic vssc extension\n" + text.encode("utf-8")}


# ---------------------------------------------------------------- group 4: field normalization
def fee_rows():
    return [("Tender Fee", "₹1,180"), ("EMD", "₹25,000"), ("Estimated Cost", "₹12.5 lakh")]


def changed_fee_rows():
    """Change: a zero fee, an exempt EMD and no estimate label at all."""
    return [("Tender Fee", "0"), ("EMD", "Exempted")]


def schedule_rows(download="04/05/2026 10:00", start="06/05/2026 10:00"):
    return [("Published Date", "04/05/2026 10:00"), ("Document Download Start Date", download),
            ("Bid Submission Start Date", start), ("Bid Submission End Date", "20/05/2026 15:00"),
            ("Bid Opening Date", "21/05/2026 15:30")]


PORTAL_FORMAT = {"date_order": "DMY", "portal_zone": "IST", "citation": "synthetic portal help page, date format"}


def notice_pdf(deadline="20/05/2026 15:00"):
    pages = ["Notice inviting tender SYN-NIT-31\nScope of work", f"Schedule\nLast date of submission: {deadline}\n"]
    return "\f".join(pages).encode("utf-8")


# ---------------------------------------------------------------- group 5: coverage sample
CUTOFF = "2026-03-31T23:59"
FROZEN_AT = "2026-04-01T09:00"
VIEWED_AT = "2026-04-02T10:00"


def ledger_items():
    return [{"id": f"LED-{n:02d}", "seen_at": f"2026-03-{n + 5:02d}T10:00"} for n in range(1, 9)]


def buyer_items():
    return [{"id": "DIST-B-01", "portal_ref": "LED-02", "citation": "synthetic district board p.1", "seen_at": "2026-03-10T10:00"},
            {"id": "DIST-B-02", "portal_ref": "LED-05", "citation": "synthetic district board p.2", "seen_at": "2026-03-14T10:00"},
            {"id": "DIST-B-03", "portal_ref": None, "citation": "synthetic district board p.3", "seen_at": "2026-03-20T10:00"}]


def late_district_notice():
    return {"id": "DIST-B-09", "portal_ref": None, "citation": "synthetic district board p.9", "seen_at": "2026-04-01T12:00"}


def search_output():
    return ["LED-01", "LED-02", "LED-03", "LED-05", "LED-06", "LED-08"]


def first_page_items():
    """Ten synthetic notice IDs from page 1 of a portal listing (the frame is one page, not the state)."""
    return [{"id": f"SYN-P1-{n:02d}", "seen_at": f"2026-03-{n + 10:02d}T09:00"} for n in range(1, 11)]


def roster_items():
    """A synthetic 100-notice draw from a statewide buyer roster, each tied to a portal reference."""
    return [{"id": f"SYN-ROS-{n:03d}", "portal_ref": f"SYN-RP-{n:03d}", "seen_at": "2026-03-20T10:00"}
            for n in range(1, 101)]


def sample_output():
    """Synthetic search output: all of page 1, and 96 of the 100 roster notices."""
    missed = {"SYN-RP-011", "SYN-RP-042", "SYN-RP-067", "SYN-RP-093"}
    return ([i["id"] for i in first_page_items()]
            + [i["portal_ref"] for i in roster_items() if i["portal_ref"] not in missed])


def aai_rows():
    """145 synthetic AAI-style IDs for March 2026 (format modelled on public IDs; not real tenders)."""
    return [{"id": f"2026_AAI_9{n:05d}_1", "published": f"2026-03-{1 + n % 31:02d}"} for n in range(145)]


def aai_history(rows):
    ids = [r["id"] for r in rows if r["id"] not in ("2026_AAI_900007_1", "2026_AAI_900099_1")]
    return {"source": "synthetic-independent-archive", "as_of": "2026-04-15", "ids": ids}


AUDIT_CUTOFF = "2026-03-31T23:59"


def miss_traces():
    ok = lambda at: {"ok": True, "at": at}  # noqa: E731
    return {
        "M1": {"published_at": "2026-03-10T10:00"},
        "M2": {"published_at": "2026-03-11T10:00", "discovery": ok("2026-03-11T10:20"),
               "rights": {"ok": False, "at": "2026-03-11T10:21"}},
        "M3": {"published_at": "2026-03-12T10:00", "discovery": ok("2026-03-12T10:20"), "rights": ok("2026-03-12T10:21"),
               "parsing": {"ok": False, "at": "2026-03-12T10:22"}},
        "M4": {"published_at": "2026-03-31T23:00", "discovery": ok("2026-03-31T23:20"), "rights": ok("2026-03-31T23:21"),
               "parsing": ok("2026-03-31T23:22"), "matching": ok("2026-03-31T23:23"), "index": ok("2026-03-31T23:54")},
        "M5": {"published_at": "2026-03-20T10:00", "discovery": ok("2026-04-01T08:00")},
        "M6": {"published_at": "2026-04-01T09:00", "discovery": ok("2026-04-01T09:10")},
    }


def scored_week():
    eligible = [f"W10-N{n:02d}" for n in range(1, 21)]
    found = [i for i in eligible if i != "W10-N07"]
    return {"window": "W-2026-10", "start": "2026-03-02", "end": "2026-03-09", "eligible": eligible, "found": found}


def rescan(extra=()):
    items = [{"id": f"W10-N{n:02d}", "published": "2026-03-04", "first_visible": "2026-03-04T12:00"} for n in range(1, 21)]
    items[6]["first_visible"] = "2026-03-20T09:00"
    return items + list(extra)


BACKDATED = {"id": "W10-N21", "published": "2026-03-05", "first_visible": "2026-03-25T08:00"}


def revision_records():
    return [
        {"invitation": "INV-A", "observed": 1, "title": "Depot lighting", "lots": ["01", "02"],
         "deadline": "2026-05-12T15:00", "value": "1500000", "documents": ["nit-v1"]},
        {"invitation": "INV-B", "observed": 2, "title": "Gate repair", "lots": ["01"],
         "deadline": "2026-05-14T15:00", "value": "300000", "documents": ["nit-b1"]},
        {"invitation": "INV-A", "observed": 3, "title": "Depot lighting", "lots": ["01", "02"],
         "deadline": "2026-05-19T15:00", "value": "1500000", "documents": ["nit-v1", "corr-1"]},
    ]


ORIGINAL_MISSES = ["INV-A", "INV-C"]


# ---------------------------------------------------------------- exit: one synthetic test window
def exit_window():
    """Eight rows of one synthetic window: invitations, a copy, an uncertain match and three exclusions."""
    rows = [{"id": "X-01", "ref": "SYN-NIT-01/2026-27", "kind": "invitation"},
            {"id": "X-02", "ref": "SYN-NIT-01/2026-27", "kind": "invitation"},
            {"id": "X-03", "ref": "SYN-NIT-03/2026-27", "kind": "invitation"},
            {"id": "X-04", "ref": "SYN-NIT-04/2026-27", "kind": "invitation"},
            {"id": "X-05", "ref": "SYN-NIT-04A/2026-27", "kind": "invitation"},
            {"id": "X-06", "ref": "SYN-AWD-06", "kind": "award", "exclusion_code": "AWARD"},
            {"id": "X-07", "ref": "SYN-COR-07", "kind": "corrigendum", "exclusion_code": "AMENDMENT"},
            {"id": "X-08", "ref": "SYN-DSP-08", "kind": "disposal", "exclusion_code": "DISPOSAL"}]
    titles = {"X-01": "Ward road", "X-02": "Ward road", "X-03": "School roof", "X-04": "Canal reach 2", "X-05": "Canal reach 2"}
    records = [{"id": r["id"], "issuer": "SYN-ISS-A", "ref": r["ref"], "event": "invitation", "title": titles[r["id"]],
                "closing": "2026-03-25" if r["id"] in ("X-04", "X-05") else f"2026-03-2{r['id'][-1]}", "refs": [r["ref"]]}
               for r in rows if r["kind"] == "invitation"]
    records[1]["closing"] = records[0]["closing"]
    ledger = ["SYN-NIT-01/2026-27", "SYN-NIT-03/2026-27", "SYN-NIT-04/2026-27"]
    return rows, records, ledger


PREVIOUS_PARTITION = {"id": "PART-2026-03-W1-r1", "complete": True}
