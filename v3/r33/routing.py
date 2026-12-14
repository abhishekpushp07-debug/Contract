"""R33 Group 1 (OCR routing): page classes, OCR selection, orientation, script choice and budgets."""
from math import atan2, cos, degrees, radians, sin
import re

from ocr import match  # reuse the bundled glyph probe, model choice and transcriber
from v3.r33.core import Rejected, area, digest, overlap

INK = 128          # grey level below which a sample counts as ink
MIN_INK = 2        # ink samples needed for a row to join a line band
COVERED = 0.5      # share of a scanned line that a visible text span must cover
MAX_SKEW = 5.0     # residual tilt (degrees) accepted after the quarter turn
LINE_TOL = 4.0     # upright baseline tolerance when regrouping words into lines
AMOUNT = re.compile(r"₹[0-9][0-9,]*(?:\.[0-9]+)?")


def _bands(samples, width, height):
    """R33.01 Horizontal ink bands that look like text lines, in pixel coordinates."""
    rows = [sum(v < INK for v in samples[r*width:(r+1)*width]) >= MIN_INK for r in range(height)]
    out, start = [], None
    for r, inked in enumerate([*rows, False]):
        if inked and start is None:
            start = r
        elif not inked and start is not None:
            top, bottom = start, r
            cols = [c for c in range(width)
                    if any(samples[y*width+c] < INK for y in range(top, bottom))]
            h, w = bottom-top, cols[-1]-cols[0]+1
            if 4 <= h <= 64 and w >= 2*h:  # a solid logo or rule is not a text line
                out.append((cols[0], top, cols[-1]+1, bottom))
            start = None
    return out


def image_lines(page, samples):
    """R33.01 Map text-like bands of every placed scan to PDF boxes (left, bottom, right, top)."""
    lines = []
    for image in page["images"]:
        data = samples.get(image["sha256"])
        if data is None:
            raise Rejected("scan_samples_missing", page=page["page"])
        pw, ph = image["pixels"]
        x0, y0, x1, y1 = image["box"]
        sx, sy = (x1-x0)/pw, (y1-y0)/ph
        for l, t, r, b in _bands(data, pw, ph):
            lines.append([round(x0+l*sx, 2), round(y1-b*sy, 2), round(x0+r*sx, 2), round(y1-t*sy, 2)])
    return lines


def classify_page(page, samples):
    """R33.01 Compare visible text boxes with scanned text lines; mark uncovered lines."""
    visible = [s["box"] for s in page["spans"] if s["render_mode"] != 3 and s["role"] != "invisible"]
    lines = image_lines(page, samples)
    uncovered = [line for line in lines
                 if min(area(line), sum(overlap(line, box) for box in visible)) < COVERED*area(line)]
    if not visible:
        kind = "image" if lines else "blank"
    else:
        kind = "mixed" if uncovered else "text"
    return {"page": page["page"], "class": kind, "visible_spans": len(visible),
            "image_lines": len(lines), "uncovered": uncovered, "reader_status": page["status"]}


def select_ocr(file_sha, classes, fields, permitted, ledger=None):
    """R33.02 Queue only permitted regions where a required field meets an uncovered scan."""
    by_page = {c["page"]: c for c in classes}
    queue, held, readable = [], [], []
    for field in fields:
        cls = by_page[field["page"]]
        hits = [line for line in cls["uncovered"] if overlap(line, field["box"])]
        if not hits:
            readable.append(field["name"])
            continue
        region = [min(h[0] for h in hits), min(h[1] for h in hits),
                  max(h[2] for h in hits), max(h[3] for h in hits)]
        item = {"field": field["name"], "page": field["page"], "region": region}
        if field["page"] not in permitted:
            held.append(dict(item, reason="ocr_not_permitted"))
            continue
        queue.append(item)
        if ledger is not None:
            ledger.record("ocr_queue", f"{file_sha}:{field['page']}:{field['name']}", item)
    return {"file": file_sha, "queue": queue, "held": held, "readable": readable,
            "pages": sorted({q["page"] for q in queue}), "full_file": False}


def _turn(point, angle, centre):
    a = radians(angle)
    x, y = point[0]-centre[0], point[1]-centre[1]
    return [x*cos(a) - y*sin(a) + centre[0], x*sin(a) + y*cos(a) + centre[1]]


def orient(words, centre):
    """R33.03 Estimate quarter turn plus residual skew from word baselines, then rebuild upright lines."""
    if not words:
        raise Rejected("no_words")
    s = sum(sin(atan2(w["end"][1]-w["start"][1], w["end"][0]-w["start"][0])) for w in words)
    c = sum(cos(atan2(w["end"][1]-w["start"][1], w["end"][0]-w["start"][0])) for w in words)
    angle = round(degrees(atan2(s, c)) % 360, 2)
    quarter = round(angle/90)*90
    skew = round(angle-quarter, 2)
    upright = [dict(w, upright=[round(v, 6) for v in _turn(w["start"], -angle, centre)]) for w in words]
    lines = []
    for w in sorted(upright, key=lambda w: (w["upright"][1], w["upright"][0])):
        if lines and abs(lines[-1][0] - w["upright"][1]) <= LINE_TOL:
            lines[-1][1].append(w)
        else:
            lines.append((w["upright"][1], [w]))
    text, amounts = [], []
    for i, (_, members) in enumerate(lines):
        members.sort(key=lambda w: w["upright"][0])
        text.append(" ".join(w["text"] for w in members))
        for w in members:
            if AMOUNT.fullmatch(w["text"]):
                back = _turn(w["upright"], angle, centre)
                amounts.append({"text": w["text"], "line": i, "upright": w["upright"], "source": w["start"],
                                "inverse": {"rotate_degrees": angle, "centre": list(centre)},
                                "aligned": all(abs(p-q) < 1e-6 for p, q in zip(back, w["start"]))})
    status = "upright" if abs(skew) <= MAX_SKEW and all(a["aligned"] for a in amounts) else "review"
    return {"angle": angle, "quarter_turn": quarter % 360, "skew": skew, "lines": text,
            "amounts": amounts, "status": status}


def read_clause(lines, locale):
    """R33.04 Probe scripts per line; read the whole clause jointly when Hindi and English both occur."""
    probes, per_line = [], []
    for line in lines:
        probe = "".join(match.probe(s) for word in line for s in word)
        scripts, _ = match.select_model(probe, locale)
        per_line.append([s for s in scripts if s != "Common"])
        probes.append(probe)
    scripts, model = match.select_model("".join(probes), locale)
    read = []
    for line, found in zip(lines, per_line):
        words = [match.transcribe(word, scripts, "V1")["raw"] for word in line]
        read.append({"scripts": found, "text": " ".join(words)})
    tokens = [t for line in read for t in line["text"].split()]
    return {"model": model, "scripts": scripts, "lines": read,
            "hindi": [t for t in tokens if any("ऀ" <= ch <= "ॿ" for ch in t)],
            "english": [t for t in tokens if any(ch.isascii() and ch.isalpha() for ch in t)],
            "unreadable": sum(t.count("�") for t in tokens)}


def dispatch(file_id, costs, page_limit, cpu_budget_ms, workers=2, ledger=None):
    """R33.05 Reserve a page slot and CPU share per page before dispatch; keep the rest pending."""
    if page_limit < 0 or cpu_budget_ms < 0 or workers < 1:
        raise Rejected("invalid_budget")
    pages = sorted(costs)
    done, pending, reason = [], [], None
    reserved, cpu, per_worker = 0, 0, {w: 0 for w in range(1, workers+1)}
    for i, page in enumerate(pages):
        cost = costs[page]
        if reserved + 1 > page_limit:
            reason = "page_limit"
        elif cpu + cost > cpu_budget_ms:
            reason = "cpu_budget"
        if reason:
            pending = pages[i:]
            break
        reserved, cpu = reserved + 1, cpu + cost
        worker = i % workers + 1
        per_worker[worker] += cost
        done.append(page)
        if ledger is not None:
            ledger.record("ocr_page", f"{file_id}:{page}", {"worker": worker, "cpu_ms": cost})
    state = {p: "done" for p in done} | {p: "pending" for p in pending}
    result = {"file": file_id, "done": done, "pending": pending, "reason": reason,
              "cpu_ms": cpu, "per_worker": per_worker, "pages": {str(p): state[p] for p in pages}}
    return dict(result, digest=digest(result))
