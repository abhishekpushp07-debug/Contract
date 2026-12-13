"""Decode the recorded cell contents. No formula interpreter or formatting engine."""
from datetime import date, timedelta
from decimal import Context, Decimal, ROUND_HALF_UP, localcontext
import re

from ingestion.packages import OFFICE
from inspection.workbook import _MAIN as M
from policy.model import require

RID = "{" + OFFICE + "}id"
DATE_IDS = {14: "mm-dd-yy", 15: "d-mmm-yy", 16: "d-mmm", 17: "mmm-yy", 22: "m/d/yy h:mm"}
BUILTIN = {0: "General", 1: "0", 2: "0.00", 9: "0%", 10: "0.00%", 49: "@", **DATE_IDS}
ADDRESS = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
TEXT_ESCAPE = re.compile(r"_x([0-9A-Fa-f]{4})_")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?")


def single(parent, tag):
    matches = parent.findall(M + tag)
    require(len(matches) <= 1, "Ambiguous " + tag)
    return matches[0] if matches else None


def flag(node, name, default=False):
    raw = node.get(name) if node is not None else None
    if raw is None:
        return default
    require(raw in ("true", "false", "0", "1"), "Invalid flag")
    return raw in ("true", "1")


def integer(raw, high=65535, low=0):
    require(isinstance(raw, str) and re.fullmatch("[0-9]{1,10}", raw)
            and low <= int(raw) <= high, "Invalid index")
    return int(raw)


def address(ref):
    match = ADDRESS.fullmatch(ref or "")
    require(match, "Missing or invalid coordinate")
    column = 0
    for letter in match[1]:
        column = column * 26 + ord(letter) - 64
    row = int(match[2])
    require(column <= 16384 and row <= 1048576, "Coordinate outside worksheet")
    return column, row


def bounds(ref):
    parts = (ref or "").split(":")
    require(len(parts) in (1, 2), "Invalid range")
    x, y = address(parts[0])
    right, bottom = address(parts[-1])
    require(x <= right and y <= bottom, "Reversed range")
    return x, y, right, bottom


def rich_text(node):
    # Phonetic annotations are not part of the displayed string.
    plain = single(node, "t")
    runs = node.findall(M + "r")
    require(plain is None or not runs, "Ambiguous rich text")
    texts = [single(run, "t") for run in runs] if runs else [plain]
    require(all(item is not None and not len(item) for item in texts), "Invalid text")
    # Each <t> is a separate SpreadsheetML string. Replace UTF-16 units
    # once, so _x005F_x0041_ becomes literal _x0041_ and stays that way.
    raw = [item.text or "" for item in texts]
    source = "".join(raw)
    if "_x" not in source:
        return dict(value=source)
    decoded = "".join(TEXT_ESCAPE.sub(lambda m: chr(int(m[1], 16)), text) for text in raw)
    if decoded == source:
        return dict(value=source)
    # Join valid pairs and reject isolated surrogates before UTF-8 JSON output.
    try:
        value = decoded.encode("utf-16le", "surrogatepass").decode("utf-16le")
    except UnicodeDecodeError:
        raise ValueError("Invalid SpreadsheetML text escape") from None
    return dict(value=value, escaped_text=source)


def _style(xf, custom):
    identifier = integer(xf.get("numFmtId", "0")) if xf is not None else 0
    code = custom.get(identifier, BUILTIN.get(identifier))
    protection = single(xf, "protection") if xf is not None else None
    applies = flag(xf, "applyProtection", True)
    return dict(number_format_id=identifier, number_format=code,
                locked=flag(protection, "locked", True) if applies else True,
                formula_hidden=applies and flag(protection, "hidden"))


def styles(root):
    if root is None:
        return [_style(None, {})]
    require(root.tag == M + "styleSheet", "Invalid stylesheet")
    custom = {}
    formats = single(root, "numFmts")
    if formats is not None:
        for item in formats:
            identifier = integer(item.get("numFmtId"))
            code = item.get("formatCode")
            require(item.tag == M + "numFmt" and identifier not in custom and code
                    and len(code) <= 256, "Invalid number format")
            custom[identifier] = code
    xfs = single(root, "cellXfs")
    require(xfs is not None and 1 <= len(xfs) <= 4096
            and all(x.tag == M + "xf" for x in xfs), "Invalid cell formats")
    return [_style(xf, custom) for xf in xfs]


def _number(raw, result, epoch, warnings):
    require(len(raw) <= 64 and DECIMAL.fullmatch(raw), "Invalid numeric value")
    number = Decimal(raw)
    require(-324 <= number.adjusted() <= 308, "Numeric magnitude outside bounds")
    # Keep non-integer lexemes exact through JSON, including supplied precision.
    result.update(value=int(raw) if re.fullmatch("[+-]?[0-9]+", raw) else raw)
    code = result["number_format"]
    if code is None:
        warnings.add("unknown_number_format")
        return
    percentage = re.fullmatch(r"0(?:\.(0{1,10}))?%", code)
    if percentage:
        with localcontext(Context(prec=80, rounding=ROUND_HALF_UP)):
            places = len(percentage[1] or "")
            result["display"] = f"{number * 100:.{places}f}%"
    elif code in DATE_IDS.values() or re.fullmatch(
            r"(?:yyyy[-/]mm[-/]dd|(?:m{1,2}[-/]d{1,2}|d{1,2}[-/]m{1,2})[-/](?:yy|yyyy))"
            r"(?: h{1,2}:mm(?::ss)?)?",
            code, re.I):
        # Report the day in ISO form. No locale, time zone or time-of-day inference.
        if not 0 <= number < 3_000_000:
            warnings.add("date_out_of_range")
            return
        days = int(number)
        if epoch == "1900" and days in (0, 60):
            warnings.add("ambiguous_1900_serial")
            return
        if epoch == "1900" and days > 60:
            days -= 1  # Excel reserves a day for the nonexistent 1900-02-29.
        origin = date(1904, 1, 1) if epoch == "1904" else date(1899, 12, 31)
        try:
            result["date"] = (origin + timedelta(days=days)).isoformat()
            if code.lower() == "yyyy-mm-dd":
                result["display"] = result["date"]
        except OverflowError:
            warnings.add("date_out_of_range")


def cell(node, formats, strings, epoch, warnings):
    style = integer(node.get("s", "0"), len(formats)-1)
    formula = single(node, "f")
    value = single(node, "v")
    inline = single(node, "is")
    kind = node.get("t", "n")
    require(kind in ("n", "b", "d", "s", "str", "inlineStr", "e")
            and (value is None or not len(value))
            and (inline is None or kind == "inlineStr")
            and (kind != "inlineStr" or (value is None and formula is None)), "Invalid cell")
    raw = value.text if value is not None else None
    result = dict(type=kind, style=style, **formats[style], raw=raw, value=None,
                  formula=None, cache=None, display=None, date=None)
    if formula is not None:
        require(not len(formula), "Invalid formula")
        result["formula_attributes"] = dict(formula.attrib)
        if formula.text:
            result["formula"] = formula.text if formula.text.startswith("=") else "=" + formula.text
            result["formula_text"] = formula.text
            if re.search(r"\[[^\]]{1,255}\][^!]{0,64}!", formula.text):
                result["external_reference"] = True
                warnings.add("external_formula_inert")
        else:
            require(formula.get("t") in ("shared", "dataTable"), "Empty formula")
            warnings.add("formula_text_unavailable")
        result.update(cache="supplied" if raw is not None else "absent", result_verified=False)
        warnings.add("cache_unverified" if raw is not None else "cache_absent")
    if kind == "inlineStr" and inline is not None:
        result.update(rich_text(inline))
    elif raw is None:
        result["blank"] = formula is None
    elif kind == "s":
        index = integer(raw, len(strings)-1)
        result.update(strings[index], shared_index=index)
    elif kind == "n":
        _number(raw, result, epoch, warnings)
    elif kind == "b":
        require(raw in ("0", "1"), "Invalid boolean")
        result.update(value=raw == "1")
    else:
        result.update(value=raw)
        if kind == "e":
            warnings.add("source_error")
    result.setdefault("blank", False)
    return result
