"""R32 group 2: decide from file signatures and container structure which reader may open a file."""
from inspection.archive import directory
from inspection.limits import Budget, Hold
from inspection.pdf import _index as pdf_objects
from inspection.report import _kind as inspected_kind

from .core import sha

# Leading bytes of executable formats; never routed to a document reader.
EXECUTABLES = ((b"MZ", "pe_executable"), (b"\x7fELF", "elf_executable"),
               (b"\xcf\xfa\xed\xfe", "macho_executable"), (b"\xce\xfa\xed\xfe", "macho_executable"),
               (b"\xca\xfe\xba\xbe", "macho_universal"), (b"#!", "script"))
EXECUTABLE_KINDS = {kind for _, kind in EXECUTABLES}
EXTENSIONS = {"pdf": "pdf", "xlsx": "xlsx", "xlsm": "xlsx", "zip": "zip", "dwg": "dwg"}
READERS = {"pdf": "pdf_text", "xlsx": "workbook", "zip": "archive", "dwg": "drawing"}
OUTCOMES = ("accepted", "locked", "isolated", "quarantined", "unsupported", "malformed")


def _zip_shape(data):
    """R32.06 Classify a ZIP container by its validated directory; flag protected members."""
    entries = directory(data, {}, Budget({}))
    names = {e.path for e in entries}
    kind = "xlsx" if {"[Content_Types].xml", "xl/workbook.xml"} <= names else "zip"
    locked = any(e.flags & 1 for e in entries)
    return kind, ("locked", "password_protected") if locked else ("ok", None)


def observe(data):
    """R32.06-08 Observed kind plus state (ok, locked, malformed) without decoding any page."""
    for magic, kind in EXECUTABLES:
        if data.startswith(magic):
            return kind, ("ok", None)
    kind = inspected_kind(data)
    try:
        if kind == "zip":
            return _zip_shape(data)
        if kind == "pdf":
            pdf_objects(data)  # trailer and object table only; refuses an /Encrypt trailer
    except Hold as hold:
        state = "locked" if hold.state == "encrypted" else "malformed"
        return kind, (state, hold.reason)
    return kind, ("ok", None)


def declared_type(name):
    ext = name.rpartition(".")[2].casefold() if "." in name else ""
    return EXTENSIONS.get(ext, ext or "none")


def admit(occurrence):
    """R32.06-10 One outcome per file occurrence; only `accepted` names a reader."""
    name, data = occurrence["name"], occurrence["data"]
    observed, (state, detail) = observe(data)
    declared = declared_type(name)
    decision = dict(occurrence=occurrence["id"], name=name, sha256=sha(data), bytes=len(data),
                    declared=declared, observed=observed, signature=data[:8].hex(), reader=None)
    if observed in EXECUTABLE_KINDS:
        outcome, reason = "quarantined", "executable_signature"
    elif observed not in READERS:
        outcome, reason = "unsupported", "unrecognised_signature"
    elif observed != declared:
        outcome, reason = "isolated", "signature_mismatch"
    elif state == "locked":
        outcome, reason = "locked", detail
    elif state == "malformed":
        outcome, reason = "malformed", detail
    else:
        outcome, reason = "accepted", None
        decision["reader"] = READERS[observed]
    decision.update(outcome=outcome, reason=reason)
    return decision


def dispatch(packet, readers):
    """R32.07/08 Run readers only for accepted files; every other outcome stays with its file."""
    results = []
    for occurrence in packet:
        decision = admit(occurrence)
        if decision["outcome"] == "accepted":
            decision["result"] = readers[decision["reader"]](occurrence["data"])
        results.append(decision)
    return results
