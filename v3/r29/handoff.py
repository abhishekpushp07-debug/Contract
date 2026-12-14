"""R29 group 4 (issuer handoff): permitted document links, access labels, phone layout and official fallback."""
import re
from urllib.parse import parse_qsl, urlsplit

from v3.r29.core import Rejected

ACCESS = ("public", "login", "link_only", "unavailable")
TIME_LIMITED = ("expires", "x-amz-expires", "signature", "sig", "token", "se")
BREAK_AFTER = "/-_.:"


def document_link(doc, allowed):
    """R29.16 Render a link only when attachment ID and revision map to this exact permitted official URL."""
    permitted = allowed.get((doc["id"], doc["revision"]))
    if permitted is None:
        raise Rejected("attachment_not_permitted", attachment=doc["id"], revision=doc["revision"])
    if doc["url"] != permitted:
        raise Rejected("attachment_url_mismatch", attachment=doc["id"], revision=doc["revision"])
    return {"attachment": doc["id"], "revision": doc["revision"], "href": permitted}


def document_label(doc):
    """R29.17 The label states sign-in before the visitor follows a login-only link."""
    access = doc.get("access")
    if access not in ACCESS:
        raise Rejected("access_unclassified", attachment=doc["id"])
    name = f"{doc['kind'].capitalize()} {doc['id']} (rev {doc['revision']})"
    if access == "login":
        return {"text": name + " · Sign-in required", "aria": name + ", sign-in required on the issuer portal",
                "warns": True}
    return {"text": name, "aria": name, "warns": False}


def document_entry(doc, notice, allowed):
    """R29.18 One rendering branch: file link, permitted source link, or an unavailable label with no link."""
    label = document_label(doc)
    access = doc["access"]
    if access in ("public", "login"):
        return dict(label, kind="file", href=document_link(doc, allowed)["href"])
    if access == "link_only":
        return dict(label, kind="source", href=notice["official_url"],
                    text=label["text"] + " · Open on the official notice page")
    return dict(label, kind="unavailable", href=None, text=label["text"] + " · File unavailable")


def wrap(text, columns):
    """R29.19 Break a long reference after separators, and hard-break unbroken runs at the column limit."""
    if columns < 4:
        raise Rejected("too_narrow", columns=columns)
    pieces = re.findall(rf"[^{re.escape(BREAK_AFTER)}]*[{re.escape(BREAK_AFTER)}]?", text)
    lines, line = [], ""
    for piece in filter(None, pieces):
        while len(piece) > columns:
            if line:
                lines.append(line)
                line = ""
            lines.append(piece[:columns])
            piece = piece[columns:]
        if len(line) + len(piece) > columns:
            lines.append(line)
            line = ""
        line += piece
    if line:
        lines.append(line)
    return lines


def phone_layout(reference, viewport, *, char_px=9, gutter=16, action_width=150, wrapping=True):
    """R29.19 Lay out the reference and the official action at a viewport width; report horizontal overflow."""
    columns = (viewport - 2 * gutter) // char_px
    lines = wrap(reference, columns) if wrapping else [reference]
    content = max(len(line) for line in lines) * char_px + 2 * gutter
    page = max(viewport, content)
    # The official action is right-aligned to the laid-out page, so an overflowing row pushes it off screen.
    action = {"x": page - gutter - action_width, "right": page - gutter}
    return {"viewport": viewport, "lines": lines, "page_width": page, "horizontal_scroll": page > viewport,
            "action": action, "action_reachable": action["x"] >= 0 and action["right"] <= viewport}


def canonical(url):
    """R29.20 The canonical official notice URL must not be a time-limited link."""
    parts = urlsplit(url)
    keys = {k.casefold() for k, _ in parse_qsl(parts.query)}
    if parts.scheme != "https" or keys & set(TIME_LIMITED):
        raise Rejected("canonical_not_stable", url=url)
    return url


def handoff(notice, doc, response, allowed):
    """R29.20 On a failed or expired attachment, render the separate canonical official notice route."""
    official = canonical(notice["official_url"])
    entry = document_entry(doc, notice, allowed)
    expired = response.get("status") in (403, 410) and response.get("reason") == "expired"
    if entry["kind"] == "file" and (expired or response.get("status") != 200):
        entry = dict(entry, kind="failed", href=None,
                     text=entry["text"] + (" · Link expired" if expired else " · File could not be opened"))
    return {"attachment": entry, "official": {"href": official, "label": "Official notice page"},
            "fallback": entry["kind"] in ("failed", "unavailable")}
