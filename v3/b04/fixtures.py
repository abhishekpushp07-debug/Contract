"""B04 synthetic fixtures: source IDs, hosts, times and pages modelled on the spec examples (not observed)."""
from v3.b04.common import at

SYNTHETIC = True

BR = "SYN-BR-EPROC"            # synthetic replica of a Bihar eProc2 route
GEM = "SYN-GEM-BIDS"           # synthetic replica of a GeM bid listing route
ZONE = "Asia/Kolkata"
FUNCTIONS = ("new", "changes", "files", "archives", "awards")
INTERVALS = {"new": 900, "changes": 900, "files": 3600, "archives": 86400, "awards": 86400}
RUNNER = "svc-runner-1"
AUTHORISED_BY = "owner-review-SYN-001"
D1 = "2026-06-14"
T0 = at("2026-06-14T06:00:00Z")   # 11:30 IST
TTL = 300

# Group 2 (traffic limits)
HOST_BR = "eproc.synthetic.invalid"     # shared by the eProc listing, file and a utility portal (synthetic)
HOST_GEM = "gem.synthetic.invalid"
ROUTES = {f"{BR}:listing": HOST_BR, f"{BR}:files": HOST_BR, "SYN-BR-ENERGY:listing": HOST_BR,
          f"{GEM}:listing": HOST_GEM}
CLOSE = at("2026-06-15T09:30:00Z")      # 15:00 IST synthetic bid close
ACTIVE = [f"SYN-BR-2026-{n:04d}" for n in range(101, 109)]


def change_pages(repeat=False):
    """Synthetic permitted change register: two pages listing three changed notices."""
    first = [{"notice_id": "SYN-BR-2026-0103", "event": "corrigendum"},
             {"notice_id": "SYN-BR-2026-0105", "event": "extension"}]
    second = [{"notice_id": "SYN-BR-2026-0107", "event": "amendment"}]
    if repeat:
        second.append({"notice_id": "SYN-BR-2026-0105", "event": "extension"})
    return [first, second]


def hour_requests(archive, discovery=4, urgent=12):
    """Archive backlog arrives just before the final hour, then the scheduled checks of that hour."""
    rows = [{"id": f"ARC-{n:04d}", "cls": "archive"} for n in range(1, archive + 1)]
    for minute in range(0, 60, 5):
        if minute % 15 == 0 and discovery:
            rows.append({"id": f"DISC-{minute:02d}", "cls": "discovery"})
            discovery -= 1
        if urgent:
            rows.append({"id": f"URG-{minute:02d}", "cls": "urgent"})
            urgent -= 1
    return rows

# Group 3 (efficient fetch)
LISTING_URL = "https://eproc.synthetic.invalid/listing"
LISTING_BODY = b"<table><tr><td>SYN-BR-2026-0101</td></tr><tr><td>SYN-BR-2026-0102</td></tr></table>"
LM_OLD = "Sun, 14 Jun 2026 04:00:00 GMT"
LM_NEW = "Sun, 14 Jun 2026 05:40:00 GMT"
STORED = {f"{BR}:listing|en": {"etag": '"v7"', "last_modified": LM_OLD},
          f"{GEM}:listing|en": {"etag": '"g2"', "last_modified": LM_OLD}}


def full_listing(rows=10, declared=10):
    return {"status": 200, "headers": {"etag": '"v8"', "last_modified": LM_NEW},
            "rows": [f"SYN-BR-2026-{n:04d}" for n in range(101, 101 + rows)], "declared_rows": declared}


def copies():
    return {f"{LISTING_URL}|en": {"etag": '"en-7"', "complete": True, "digest": "en-digest-synthetic"},
            f"{LISTING_URL}|hi": {"etag": '"hi-3"', "complete": True, "digest": "hi-digest-synthetic"},
            "https://eproc.synthetic.invalid/archive|en": {"etag": '"ar-1"', "complete": False, "digest": None}}


def attachments(replaced=False):
    rows = [{"url": f"https://eproc.synthetic.invalid/files/SYN-BR-2026-{n:04d}/nit.pdf", "etag": f'"f{n}"',
             "length": 180000 + n, "last_modified": LM_OLD} for n in (103, 105, 107)]
    if replaced:
        rows[1] = dict(rows[1], etag='"f105-r2"', length=181942, last_modified=LM_NEW)
    return rows


PDF_BYTES = b"%PDF-1.4 synthetic NIT body for SYN-BR-2026-0105 %%EOF"
BASELINES = {"BR-listing-en": 120000, "GEM-listing-en": None}


def byte_checks(partial=False):
    third = [{"status": 304, "bytes": 350}]
    if partial:
        third = [{"status": "interrupted", "bytes": 40000}] + third
    return [{"id": "C1", "representation": "BR-listing-en", "attempts": [{"status": 200, "bytes": 120000}]},
            {"id": "C2", "representation": "BR-listing-en", "attempts": [{"status": 304, "bytes": 350}]},
            {"id": "C3", "representation": "BR-listing-en", "attempts": third},
            {"id": "C4", "representation": "GEM-listing-en", "attempts": [{"status": 304, "bytes": 400}]}]

# Group 4 (failure handling)
CHALLENGE_BODY = "<html><body><h1>Verify you are human</h1><p>Complete the captcha to continue.</p></body></html>"
OK_BODY = "<table><tr><td>SYN-BR-2026-0103</td><td>Corrigendum</td></tr></table>"
MAINTENANCE_BODY = "<html><body>Portal under maintenance</body></html>"
LAST_GOOD = {"run_id": "RUN-BR-0545", "at": "2026-06-14T06:00:00Z", "cursor": "page-4"}


def corrections(with_processed=False):
    rows = [{"correction_id": "CORR-0099-1", "published": "2026-06-14T05:00:00Z"},
            {"correction_id": "CORR-0103-2", "published": "2026-06-14T07:10:00Z"}]
    if with_processed:
        rows.append({"correction_id": "CORR-0101-1", "published": "2026-06-14T05:50:00Z"})
    return rows
