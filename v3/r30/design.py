"""R30 group 3: contrast on the glass gradient, overlap, keyboard, motion/large text and wrapping checks."""
from math import sqrt
from pathlib import Path
import re

from v3.r30.core import Rejected

CSS = Path(__file__).resolve().parents[2] / "app" / "globals.css"  # read-only
GLASS = re.compile(r"--glass:\s*radial-gradient\((\d+)% (\d+)% at (\d+)% (\d+)%?,\s*white,\s*transparent (\d+)%\),\s*"
                   r"linear-gradient\(180deg,([^;]+)\);")


def rgb(hex_colour):
    """R30.11 '#rrggbb' to an (r, g, b) tuple of 0-255 integers."""
    value = hex_colour.strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", value):
        raise Rejected("colour_not_hex", colour=hex_colour)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def luminance(colour):
    """R30.11 WCAG 2 relative luminance of an sRGB colour."""
    def channel(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in colour)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """R30.11 WCAG contrast ratio between two opaque colours."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def read_glass(css_text=None):
    """R30.11 Parse the pale-teal glass token (radial white highlight over a vertical teal gradient)."""
    found = GLASS.search(CSS.read_text(encoding="utf-8") if css_text is None else css_text)
    if not found:
        raise Rejected("glass_token_unreadable")
    rx, ry, cx, cy, fade, linear = found.groups()
    stops = [part.split() for part in linear.split(",")]
    positions = [float(p[1].rstrip("%")) / 100 if len(p) > 1 else None for p in stops]
    positions[0] = 0.0 if positions[0] is None else positions[0]
    positions[-1] = 1.0 if positions[-1] is None else positions[-1]
    return {"radial": {"rx": int(rx) / 100, "ry": int(ry) / 100, "cx": int(cx) / 100, "cy": int(cy) / 100,
                       "fade": int(fade) / 100},
            "linear": [(pos, rgb(p[0])) for pos, p in zip(positions, stops)]}


def background_at(glass, x, y, width, height, highlight=None):
    """R30.11 Composited glass colour at (x, y) of a width x height box; highlight centre in px (default token)."""
    t = min(max(y / height, 0.0), 1.0)
    stops = glass["linear"]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if p0 <= t <= p1:
            f = 0 if p1 == p0 else (t - p0) / (p1 - p0)
            base = [a + (b - a) * f for a, b in zip(c0, c1)]
            break
    r = glass["radial"]
    hx, hy = highlight if highlight else (r["cx"] * width, r["cy"] * height)
    d = sqrt(((x - hx) / (r["rx"] * width)) ** 2 + ((y - hy) / (r["ry"] * height)) ** 2)
    alpha = max(0.0, 1 - d / r["fade"])  # white -> transparent, premultiplied interpolation
    return tuple(round(alpha * 255 + (1 - alpha) * c) for c in base)


def threshold(font_px, weight):
    """R30.11 WCAG AA: 3.0 for large text (>= 24 px, or >= 18.66 px at weight >= 700), else 4.5."""
    return 3.0 if font_px >= 24 or (font_px >= 18.66 and weight >= 700) else 4.5


def label_contrast(label, glass, highlight=None, grid=(7, 5)):
    """R30.11 Lowest contrast between a label's colour and the glass sampled across its text box."""
    x0, y0, w, h = label["text_box"]
    width, height = label["element"]
    text = rgb(label["color"])
    samples = []
    for i in range(grid[0]):
        for j in range(grid[1]):
            x, y = x0 + w * i / (grid[0] - 1), y0 + h * j / (grid[1] - 1)
            samples.append((contrast(text, background_at(glass, x, y, width, height, highlight)), (round(x, 1), round(y, 1))))
    worst, at = min(samples)
    need = threshold(label["font_px"], label["weight"])
    return {"id": label["id"], "min_ratio": round(worst, 2), "at": at, "threshold": need, "ok": worst >= need}


def contrast_report(labels, glass, highlight_under=None):
    """R30.11 Per-label lowest ratio; optionally move the highlight centre under one label's text box."""
    rows = []
    for label in labels:
        highlight = None
        if label["id"] == highlight_under:
            x0, y0, w, h = label["text_box"]
            highlight = (x0 + w / 2, y0 + h / 2)
        rows.append(label_contrast(label, glass, highlight))
    return {"rows": rows, "lowest": min(r["min_ratio"] for r in rows), "passed": all(r["ok"] for r in rows)}


def smallest(labels):
    """R30.11 The label with the smallest font size (ties broken by ID)."""
    return min(labels, key=lambda label: (label["font_px"], label["id"]))["id"]


def _intersects(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return min(ax + aw, bx + bw) - max(ax, bx) > 0.5 and min(ay + ah, by + bh) - max(ay, by) > 0.5


def overlap_report(controls, width):
    """R30.12 Filter hit areas must not overlap each other, leave the viewport or fail to open."""
    problems = []
    for i, a in enumerate(controls):
        for b in controls[i + 1:]:
            if _intersects(a["box"], b["box"]):
                problems.append(f"overlap:{a['id']}/{b['id']}")
        x, _, w, _ = a["box"]
        if x < -0.5 or x + w > width + 0.5:
            problems.append(f"outside_viewport:{a['id']}")
        if a.get("opens") is False:
            problems.append(f"does_not_open:{a['id']}")
    return {"width": width, "controls": len(controls), "problems": problems, "ok": not problems}


def keyboard_trace(steps):
    """R30.13 Every step keeps a visible focus ring; one tab is selected, named, and follows activation."""
    problems = []
    for i, step in enumerate(steps):
        if step["focus_ring_px"] <= 0:
            problems.append(f"focus_not_visible@{i}:{step['focused']}")
        if step["role"] == "tab" and not step["name"].strip():
            problems.append(f"no_accessible_name@{i}")
        if len(step["selected"]) != 1:
            problems.append(f"selection_not_single@{i}")
    last = steps[-1]
    if last["role"] == "tab" and last["selected"] != [last["focused"]]:
        problems.append("selection_not_announced")
    return {"final_selected": last["selected"], "final_focused": last["focused"], "problems": problems,
            "ok": not problems}


def readability(observed):
    """R30.14 With reduced motion and enlarged text nothing animates, clips, scrolls sideways or becomes unusable."""
    problems = ["horizontal_scroll"] if observed["page_overflow_px"] > 0 else []
    for element in observed["elements"]:
        if observed["reduced_motion"] and element["animating"] and element.get("moves", True):
            problems.append("animates:" + element["id"])  # an opacity-only fade is reported, not refused
        if element["clipped"]:
            problems.append("clipped:" + element["id"])
        if not element["usable"]:
            problems.append("unusable:" + element["id"])
    return {"text_scale": observed["text_scale"], "problems": problems, "ok": not problems}


def _visible(text):
    return " ".join(text.replace("­", "").split())


def wrap_check(fields):
    """R30.15 Each narrow card field shows its whole source string and wraps inside its box."""
    problems = []
    for f in fields:
        if _visible(f["visible"]) != _visible(f["source"]):
            problems.append("characters_lost:" + f["field"])
        if f["scroll_width"] > f["client_width"] + 1:
            problems.append("overflows:" + f["field"])
        if f.get("clips_y") and f["scroll_height"] > f["client_height"] + 1:
            problems.append("clipped:" + f["field"])
    return {"fields": [f["field"] for f in fields], "problems": problems, "ok": not problems}


def tab_cues(selected, other):
    """R30-3 Cues that mark the selected tab without colour or animation (weight, outline, shape, underline)."""
    cues = []
    if selected["font_weight"] - other["font_weight"] >= 100:
        cues.append("weight")
    if selected["outline_px"] > other["outline_px"]:
        cues.append("outline")
    if selected["underline"] and not other["underline"]:
        cues.append("underline")
    if selected["indicator_under"] and not other["indicator_under"] and not selected["indicator_animating"]:
        cues.append("indicator_shape")
    return {"cues": cues, "aria": selected["aria_selected"] and not other["aria_selected"],
            "ok": bool(cues) and selected["aria_selected"] and not other["aria_selected"]}


def truncation_safe(trigger):
    """R30.12 A one-line truncated label keeps its height and exposes the full name to pointer and reader users."""
    problems = []
    if trigger["white_space"] == "nowrap" and trigger["text_overflow"] != "ellipsis":
        problems.append("label_spills")
    if trigger["title"] != trigger["label"] or trigger["described_by_text"] != trigger["label"]:
        problems.append("full_name_hidden")
    return {"height": trigger["height"], "problems": problems, "ok": not problems}
