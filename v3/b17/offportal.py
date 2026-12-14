"""B17 group 3 controls: company manifests, energy routes, renewable notice classes, municipal lines and archives."""
import re
import zlib
from urllib.parse import parse_qsl, urlsplit

from v3.b17.common import Rejected, clock_times, dmy, fold, host, latin_digits, sha

EXPECTED_DOCS = ("RFP", "Corrigendum I", "Corrigendum II", "Corrigendum III")
BUYER_PARAMS = ("compcode",)


def company_manifest(listing, files, prior=None, expected=EXPECTED_DOCS):
    """B17.11 Rehash every linked file on each run, independent of the listing timestamp, and resolve the reference."""
    entries, by_hash, issues = [], {}, []
    before = {f["label"]: f["sha256"] for f in (prior or {}).get("files", [])}
    for f in listing["files"]:
        body = files.get(f["url"])
        if body is None:
            issues.append({"label": f["label"], "issue": "file-unavailable", "url": f["url"]})
            continue
        digest_ = sha(body)
        title = body.split(b"\n", 1)[0].decode("utf-8", "replace")
        entries.append({"label": f["label"], "url": f["url"], "sha256": digest_, "bytes": len(body), "title": title})
        if title != f["label"]:
            issues.append({"label": f["label"], "issue": "title-mismatch", "title": title})
        if digest_ in by_hash:
            issues.append({"label": f["label"], "issue": "duplicate-content", "same_as": by_hash[digest_]})
        by_hash.setdefault(digest_, f["label"])
    changed = [e["label"] for e in entries if e["label"] in before and before[e["label"]] != e["sha256"]]
    bad = {i["label"] for i in issues}
    resolved = [e["label"] for e in entries if e["label"] not in bad]
    return {"ref": listing["ref"], "company": listing["company"], "publication": listing["publication"],
            "listed_at": listing["listed_at"], "files": entries, "issues": issues, "changed": changed,
            "listing_unchanged": bool(prior) and prior["listed_at"] == listing["listed_at"],
            "resolved": resolved, "state": "resolved" if tuple(resolved) == tuple(expected) else "incomplete"}


def route_key(url):
    """B17.12 Host, path and buyer query parameters; session parameters are dropped, buyer ones never are."""
    parts = urlsplit(url)
    kept = sorted((k, v) for k, v in parse_qsl(parts.query) if k.lower() in BUYER_PARAMS)
    return "%s%s%s" % (host(url), parts.path, ("?" + "&".join("%s=%s" % kv for kv in kept)) if kept else "")


def energy_routes(rows, expected, publishers, services):
    """B17.12 Keep publisher and submission endpoint apart; a buyer route that lost its query parameter goes to review."""
    out, review, index = [], [], {}
    for row in rows:
        pkey = route_key(row["publisher"])
        params = dict(parse_qsl(urlsplit(row["publisher"]).query))
        need = expected.get(row["buyer"], {})
        lost = {k: v for k, v in need.items() if params.get(k) != v}
        entry = {"buyer": row["buyer"], "notice": row["notice"], "publisher_key": pkey,
                 "publisher_org": publishers.get(host(row["publisher"])),
                 "submission_key": route_key(row["submission"]) if row["submission"] else None,
                 "submission_service": services.get(host(row["submission"])) if row["submission"] else None,
                 "state": "verified"}
        entry["separate_submission"] = bool(row["submission"]) and host(row["submission"]) != host(row["publisher"])
        if lost:
            entry["state"] = "review"
            review.append({"buyer": row["buyer"], "notice": row["notice"], "reason": "buyer-param-missing",
                           "expected": lost})
        else:
            other = index.get(pkey)
            if other and other != row["buyer"]:
                entry["state"] = "review"
                review.append({"buyer": row["buyer"], "notice": row["notice"], "reason": "route-collision",
                               "with": other})
            index.setdefault(pkey, row["buyer"])
        out.append(entry)
    return {"routes": out, "review": review}


INVITE = re.compile(r"\binvites?\b[^.]*\b(?:e-?bids?|bids?|proposals?|offers?|tenders?)\b", re.I)
AMEND = re.compile(r"\b(?:amendment|corrigendum|addendum)\b", re.I)
PHASE = re.compile(r"\bphase[\s-]*\(?([IVXLC]+)\b", re.I)


def classify_re(notices):
    """B17.13 Competitive only with an invitation in the operative clause; link by phase numeral, never by capacity."""
    competitions, amendments, policy, review = {}, [], [], []
    for n in notices:
        phase = PHASE.search(n["title"])
        key = "%s/%s/%s" % (n["buyer"], n["technology"], phase.group(1).upper()) if phase else None
        if AMEND.search(n["title"]):
            amendments.append({"id": n["id"], "phase_key": key})
        elif INVITE.search(n["operative"]):
            if key is None:
                review.append({"id": n["id"], "reason": "competition-without-phase"})
                continue
            if key in competitions:
                review.append({"id": n["id"], "reason": "repeat-phase", "with": competitions[key]["id"]})
                continue
            competitions[key] = {"id": n["id"], "capacity_mw": n["capacity_mw"]}
        else:
            policy.append({"id": n["id"], "capacity_mw": n["capacity_mw"], "counted": False})
    for a in amendments:
        a["links_to"] = competitions[a["phase_key"]]["id"] if a["phase_key"] in competitions else None
        if a["links_to"] is None:
            review.append({"id": a["id"], "reason": "amendment-unlinked"})
    return {"competitions": dict(sorted(competitions.items())), "fresh_competitions": len(competitions),
            "amendments": amendments, "policy": policy, "review": review}


KIND_WORDS = {"work": "કામ નં.", "quotation": "ક્વોટેશન નં."}
MODE_WORDS = {"online": "ઓનલાઇન", "post": "ટપાલ"}


def municipal_items(lines, extracted):
    """B17.14 Keep each Gujarati line and page beside its translation; every structured value must appear in that line."""
    by_pos = {(l["page"], l["line"]): l for l in lines}
    items, flags = {}, []
    for row in extracted:
        line = by_pos.get((row["page"], row["line"]))
        if line is None:
            raise Rejected("no-original-line", page=row["page"], line=row["line"])
        original = line["original"]
        latin = latin_digits(original)
        key = "%s:%s" % (row["kind"], row["number"])
        if KIND_WORDS[row["kind"]] not in original or not re.search(r"(?<!\d)%s(?!\d)" % row["number"], latin):
            raise Rejected("item-not-in-original", item=key)
        receipt = dict(row["receipt"])
        checks = {"mode": MODE_WORDS[receipt["mode"]] in original, "date": receipt["date"] in dmy(original),
                  "time": receipt["time"] is None or receipt["time"] in clock_times(original)}
        for field, ok in checks.items():
            if not ok:
                flags.append({"item": key, "field": "receipt." + field, "reason": "not-in-original",
                              "value": receipt[field]})
                receipt[field] = None
        items[key] = {"page": row["page"], "line": row["line"], "original": original,
                      "translation": line["translation"], "receipt": receipt}
    return {"items": dict(sorted(items.items())), "flags": flags}


STREAM = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.S)
TEXT_OP = re.compile(rb"BT\b.*?T[jJ]\b.*?\bET\b", re.S)


def has_text_layer(body):
    """B17.15 True when any content stream (inflated if needed) shows text; image-only scans have none."""
    for raw in STREAM.findall(body or b""):
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        if TEXT_OP.search(raw):
            return True
    return False


def district_archive(page_url, responses):
    """B17.15 A valid empty current list triggers the archive check; unreadable files become review items with URLs."""
    current = responses.get(page_url)
    if current is None or current["status"] != 200:
        return {"page": page_url, "state": "access-gap", "archive_checked": False, "files": [], "review": []}
    if current["rows"]:
        return {"page": page_url, "state": "current-listing", "archive_checked": False, "files": [], "review": []}
    if not current.get("empty_marker"):
        return {"page": page_url, "state": "unverified-empty", "archive_checked": False, "files": [], "review": []}
    archive = responses.get(current["archive"])
    if archive is None or archive["status"] != 200:
        return {"page": page_url, "state": "valid-empty", "archive_checked": False, "files": [],
                "review": [{"issuer_page": page_url, "url": current["archive"], "reason": "archive-access-gap"}]}
    files, review = [], []
    for row in archive["rows"]:
        got = responses.get(row["file"])
        readable = bool(got and got["status"] == 200 and has_text_layer(got["body"]))
        files.append({"url": row["file"], "title": row["title"], "sha256": sha(got["body"]) if got else None,
                      "text_layer": readable})
        if not readable:
            review.append({"issuer_page": page_url, "url": row["file"], "reason": "no-text-layer"
                           if got and got["status"] == 200 else "file-access-gap"})
    return {"page": page_url, "state": "valid-empty", "archive_checked": True, "archive": current["archive"],
            "files": files, "review": review}


def compare_channels(routes, municipal, postal_issuer):
    """B17-3 Utility listings and a postal municipal request stay separate channels; neither stands in for the other."""
    rows = []
    for r in routes["routes"]:
        if r["state"] != "verified":
            continue
        rows.append({"item": "%s/%s" % (r["buyer"], r["notice"]), "publisher": r["publisher_org"],
                     "mode": "online" if r["submission_key"] else "listing-only",
                     "submission": r["submission_service"], "precision": "datetime" if r["submission_key"] else None})
    for key, item in municipal["items"].items():
        rec = item["receipt"]
        rows.append({"item": "%s/%s" % (postal_issuer if rec["mode"] == "post" else "SMC", key),
                     "publisher": postal_issuer if rec["mode"] == "post" else "SMC", "mode": rec["mode"],
                     "submission": "postal address" if rec["mode"] == "post" else "smctender",
                     "precision": "date" if rec["time"] is None else "datetime"})
    by_mode = {}
    for r in rows:
        by_mode.setdefault(r["mode"], []).append(r["item"])
    return {"rows": rows, "by_mode": dict(sorted(by_mode.items())),
            "postal": [r for r in rows if r["mode"] == "post"]}
