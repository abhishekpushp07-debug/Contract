"""Parse the small, inert listing dialect shared by recordings and Chromium."""
import re
from xml.etree import ElementTree as ET

from policy.model import require

# The browser never receives markup, actionable URLs, code or style from a caller.
# Each pair lists the permitted children and attributes of an element.
_SCHEMA = {
    "main": ("table select dialog", "lang"),
    "table": ("tbody tr", "aria-busy data-complete"),
    "tbody": ("tr", ""),
    "tr": ("td", ""),
    "td": ("a", ""),
    "a": ("", "href"),
    "dialog": ("button", "open data-kind"),
    "button": ("", "value type"),
    "select": ("option", "name"),
    "option": ("", "value selected"),
}
_VALUES = {
    "hidden": ("", "hidden"), "inert": ("", "inert"),
    "aria-hidden": ("true", "false"), "aria-busy": ("true", "false"),
    "data-complete": ("true", "false"), "open": ("", "open"),
    "selected": ("", "selected"), "type": ("button", "submit"),
}


def parse(markup):
    require(isinstance(markup, str) and len(markup.encode()) <= 256 * 1024
            and "<!" not in markup and "<?" not in markup, "Unsupported recording")
    try:
        root = ET.fromstring(markup)
    except ET.ParseError:
        raise ValueError("Invalid recording") from None
    require(root.tag == "main", "Missing main region")
    for i, element in enumerate(root.iter()):
        tag = element.tag
        children, attrs = _SCHEMA[tag]
        require(i < 4096 and all(child.tag in children.split() for child in element)
                and set(element.attrib) <= set(attrs.split() + ["aria-hidden", "hidden", "inert"]),
                "Unsupported element or attribute")
        require(not (element.tail or "").strip() and
                (tag in ("a", "td", "option", "button", "dialog") or not (element.text or "").strip()),
                "Unexpected text")
        for name, value in element.attrib.items():
            if name in _VALUES:
                require(value in _VALUES[name], "Invalid state")
            else:
                require(value.isprintable() and 0 < len(value) <= 2048, "Invalid attribute")
        if tag == "td":
            require(len(element) <= 1 and (not len(element) or not (element.text or "").strip()),
                    "Ambiguous table cell")
    return root


def active(element):
    return not ("hidden" in element.attrib or "inert" in element.attrib or
                element.get("aria-hidden") == "true")


def visible(parent, tag):
    return [e for e in parent if e.tag == tag and active(e)]


def boundary(main):
    """A prompt always wins over a table in the very same frame."""
    dialogs = [d for d in visible(main, "dialog") if "open" in d.attrib]
    kinds = [d.get("data-kind") for d in dialogs]
    for kind in ("challenge", "sign-in"):
        if kind in kinds:
            return kind
    if not dialogs:
        return None
    if len(dialogs) == 1:
        buttons = visible(dialogs[0], "button")
        if len(buttons) == 1 and buttons[0].get("type") == "button":
            choice = kinds[0], buttons[0].get("value")
            if choice == ("consent", "essential"):
                return "essential"
            if choice == ("notice", "dismiss"):
                return "dismiss"
    return "unknown"


def selections(main):
    result = {}
    for control in visible(main, "select"):
        name = control.get("name")
        chosen = [x for x in visible(control, "option") if "selected" in x.attrib]
        require(name in ("year", "locale", "date") and name not in result
                and len(chosen) == 1, "Ambiguous selection")
        value = chosen[0].get("value", "")
        pattern = {"year": r"[0-9]{4}", "date": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
                   "locale": r"[a-z]{2}(?:-[A-Z]{2})?"}[name]
        require(re.fullmatch(pattern, value), "Unsupported selection")
        result[name] = value
    return result


def listing(main):
    tables = visible(main, "table")
    require(len(tables) <= 1, "Ambiguous listing")
    if not tables:
        return "waiting", []
    table = tables[0]
    if table.get("aria-busy") != "false":
        return "loading", []
    records = []
    for child in table:
        if active(child):
            records.extend([child] if child.tag == "tr" else visible(child, "tr"))
    if table.get("data-complete") != "true":
        return "partial" if records else "waiting", records
    # This dialect does not attest an empty inventory. Wait for populated rows.
    return ("ready" if records else "waiting"), records


def extract(records, links):
    result = []
    for row in records:
        cells = visible(row, "td")
        values = []
        href = None
        for cell in cells:
            if len(cell) and not active(cell[0]):
                continue
            node = cell[0] if len(cell) else cell
            if node.tag == "a":
                # A query might carry a session key. The base must itself be
                # an independently reviewed, static public entry point.
                base = node.get("href", "").partition("?")[0]
                if base in links:
                    require(href is None, "Ambiguous detail link")
                    href = base
            value = (node.text or "").strip()
            if value:
                values.append(value)
        if values:
            result.append(dict(cells=values, href=href))
    return result
