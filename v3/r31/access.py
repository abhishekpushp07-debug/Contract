"""R31 group 3 controls: metadata projection, retention-chosen sinks, OCR gating, quote scope and login holds."""
from hashlib import sha256
import os
from pathlib import Path

from documents.readers import read
from v3.r31.core import Rejected
from v3.r31.grants import ORIGIN, allowed


def _state(decisions, fid, action):
    d = decisions.get((fid, action))
    return "allow" if allowed(d, action, fid) else "blocked:" + (d["reason"] if d else "no_decision")


def entry(fid, decisions):
    """R31.11 Project only permitted listing fields; retrieval and extraction are separate decisions."""
    title = decisions.get((fid, "display_title"))
    return {"file": fid,
            "title": title["display"]["text"] if allowed(title, "display_title", fid) else None,
            "metadata": _state(decisions, fid, "metadata"),
            "retrieval": _state(decisions, fid, "retrieve"),
            "extraction": _state(decisions, fid, "extract")}


def retrieval_queue(entries):
    return [e["file"] for e in entries if e["retrieval"] == "allow"]


def fetch_to_sink(fid, chunks, decisions, store_dir, volatile_limit, consume):
    """R31.12 Retained bytes go to the store; download-only bytes pass through a bounded volatile buffer."""
    if not allowed(decisions.get((fid, "retrieve")), "retrieve", fid):
        raise Rejected("retrieval_not_permitted")
    if allowed(decisions.get((fid, "retain")), "retain", fid):
        store = Path(store_dir)
        staging = store / f".staging-{fid}"
        h = sha256()
        try:
            with staging.open("xb") as out:
                for chunk in chunks:
                    h.update(chunk)
                    out.write(chunk)
        except BaseException:
            staging.unlink(missing_ok=True)
            raise
        final = store / h.hexdigest()
        if final.exists():
            staging.unlink()
            return {"file": fid, "sink": "store", "sha256": h.hexdigest(), "written": False}
        os.replace(staging, final)
        return {"file": fid, "sink": "store", "sha256": h.hexdigest(), "written": True}
    buffer = bytearray()
    try:
        for chunk in chunks:
            if len(buffer) + len(chunk) > volatile_limit:
                raise Rejected("volatile_bound_exceeded", limit=volatile_limit)
            buffer += chunk
        result = consume(bytes(buffer))
        return {"file": fid, "sink": "volatile", "sha256": sha256(buffer).hexdigest(), "written": False,
                "consumed": result}
    finally:
        buffer[:] = b""


def queue_ocr(scan, decisions, queue):
    """R31.13 Add pages to the OCR queue only after a current allow for this file's extract action."""
    if not scan["url"].startswith(ORIGIN + "/"):
        return {"file": scan["file"], "queued": 0, "reason": "source_not_in_rights_record"}
    d = decisions.get((scan["file"], "extract"))
    if not allowed(d, "extract", scan["file"]):
        return {"file": scan["file"], "queued": 0, "reason": d["reason"] if d else "no_decision"}
    added = 0
    for page in range(1, scan["pages"] + 1):
        if (scan["file"], page) not in queue:
            queue.append((scan["file"], page))
            added += 1
    return {"file": scan["file"], "queued": added, "reason": None}


def quote(doc, span, decisions):
    """R31.14 Quote only inside the authorised clause span under a current quote grant."""
    fid = doc["file"]
    d = decisions.get((fid, "quote"))
    if not allowed(d, "quote", fid):
        raise Rejected("quote_not_permitted")
    lo, hi = doc["authorised"]["span"]
    start, end = span
    if not (lo <= start < end <= hi):
        raise Rejected("excerpt_beyond_clause", clause=doc["authorised"]["clause"])
    return {"file": fid, "clause": doc["authorised"]["clause"], "text": doc["text"][start:end],
            "attribution": d["display"]["attribution"]}


def expose_document(fid, decisions):
    """R31.14 Whole-document redistribution needs its own mirror grant; a quote grant never implies it."""
    d = decisions.get((fid, "mirror"))
    if not allowed(d, "mirror", fid):
        raise Rejected("redistribution_pending", grant=d["reason"] if d else "no_decision")
    return {"file": fid, "local_url": d["manifest"]["local_url"]}


def extract_text(fid, body, decisions):
    """R31 Local text extraction needs a current extract grant; a link grant is not enough."""
    if not allowed(decisions.get((fid, "extract")), "extract", fid):
        raise Rejected("extraction_not_permitted")
    return read(body)[1]


LOGIN = (b'type="password"', b"sign in", b"log in", b"login")


def accept_response(item, status, headers, body, parse):
    """R31.15 A sign-in page marks the listed file restricted and is never parsed as the attachment."""
    ctype = headers.get("content-type", "").split(";")[0].strip().lower()
    head = body[:4096].lower()
    if ctype == "text/html" or (b"<form" in head and any(m in head for m in LOGIN)):
        return dict(item, access="login_required", state="restricted", parsed=False, status=status)
    if ctype != item["expected_type"] or not body.startswith(b"%PDF-"):
        return dict(item, access=item.get("access", "unknown"), state="held_unexpected_content",
                    parsed=False, status=status)
    return dict(item, access="retrieved", state="parsed", parsed=True, status=status, pages=len(parse(body)))
