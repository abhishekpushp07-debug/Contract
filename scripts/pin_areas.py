"""Generate live/pin_areas.py, the PIN code -> (state, district) table, from GeoNames' India postal codes.

    python3 -I scripts/pin_areas.py IN.txt > live/pin_areas.py
    python3 -I scripts/pin_areas.py IN.txt --output live/pin_areas.py [--directory geo/data/directory.json]

IN.txt is the tab-separated file of https://download.geonames.org/export/zip/IN.zip (CC BY 4.0), read as
untrusted data: every line must have 12 columns and a six-digit PIN that does not start with 0, or the
generator fails (exit 1, nothing written). The output is deterministic: equal input, equal bytes.

States: GeoNames' name is mapped to the label of geo/data/directory.json (kind state or ut): three
renames ("Jammu & Kashmir", "Andaman & Nicobar Islands", "Pondicherry"); GeoNames lists the districts Leh and
Kargil under Jammu & Kashmir, and they are Ladakh's. A name that is neither a label nor one of those fails.
Districts: a trailing state tag such as "(BH)" or " (HP)" is removed and whitespace is normalised. Where the
directory has a verified district of that state whose label or ASCII alias equals the name (casefolded), the
directory's label is used ("Kaimur (Bhabua)" -> "Kaimur"); for Bihar, whose 38 districts the directory holds
completely, a name that matches none fails. Other states keep GeoNames' names.
Current names (L10.18): RENAMED maps (state, GeoNames name) to the district's current official name, each entry with
its source; the output carries the current name and lists the GeoNames name as an alias of it (with the spellings
of ALIASES), so `districts(state)` finds a district under either. For Bihar the directory's aliases are listed too.
A PIN in two states is left out; in two districts of one state it has the state only.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE_URL = "https://download.geonames.org/export/zip/IN.zip"
ZIP_SHA256 = "26aad189efe1c06c4960ae61d087c0527536f0661c302ed9fe0f8ba1dbce955c"
DOWNLOADED = "2026-12-15"
COMPLETE = ("Bihar",)  # states whose every district the directory holds: an unmapped name fails
RENAMES = {"Jammu & Kashmir": "Jammu and Kashmir", "Andaman & Nicobar Islands": "Andaman and Nicobar Islands",
           "Pondicherry": "Puducherry"}
LADAKH = ("Leh", "Kargil")  # listed by GeoNames under Jammu & Kashmir
# L10.18 Districts GeoNames still lists under a name they have since left. Only renames a district's own official site (or
# a state notification) states are listed; the source is beside each entry.
RENAMED = {
    ("Uttar Pradesh", "Allahabad"): "Prayagraj",  # https://prayagraj.nic.in/ ("District Prayagraj")
    ("Uttar Pradesh", "Faizabad"): "Ayodhya",  # https://ayodhya.nic.in/ ("District Ayodhya")
    ("Uttar Pradesh", "Jyotiba Phule Nagar"): "Amroha",  # https://amroha.nic.in/ ("District Amroha")
    ("Madhya Pradesh", "Hoshangabad"): "Narmadapuram",  # https://narmadapuram.nic.in/ ("District Narmadapuram")
    ("Maharashtra", "Ahmed Nagar"): "Ahilyanagar",  # https://ahmednagar.nic.in/ answers 301 to https://ahilyanagar.maharashtra.gov.in/
    ("Haryana", "Gurgaon"): "Gurugram",  # https://gurugram.gov.in/ ("District Gurugram")
}
# Other common spellings of the old name of a RENAMED district, listed as aliases of the current one.
ALIASES = {("Maharashtra", "Ahilyanagar"): ("Ahmednagar",)}
_TAG = re.compile(r"\s*\([A-Z]{2,4}\)$")
_PIN = re.compile(r"[1-9][0-9]{5}")


class Failure(Exception):
    """The input cannot be turned into a table; args[0] says why."""


def read_directory(path):
    """(state labels, {state: {casefolded label or alias: label}}) of the verified districts, from directory.json."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    regions, snapshot = data["regions"], data["snapshot"]
    states = {r["key"]: r["label"] for r in regions if r["kind"] in ("state", "ut")}
    names = {label: {} for label in states.values()}
    for r in regions:
        if r["kind"] == "district" and r["verified"] and r["start"] <= snapshot and (r["end"] is None or r["end"] > snapshot):
            table = names[states[r["parent"]]]
            for text in [r["label"]] + [a for a in r["aliases"] if a.isascii()]:
                table[" ".join(text.split()).casefold()] = r["label"]
    return set(states.values()), names


def area_of(row, labels, names):
    """(state, district, the name GeoNames gave) of one GeoNames row, or Failure."""
    state, district = " ".join(row[3].split()), _TAG.sub("", " ".join(row[5].split()))
    state = RENAMES.get(state, state)
    if state == "Jammu and Kashmir" and district in LADAKH:
        state = "Ladakh"
    if state not in labels:
        raise Failure(f"unknown state {state!r} for PIN {row[1]}")
    if district == "":
        raise Failure(f"empty district for PIN {row[1]}")
    label = names[state].get(district.casefold())
    if label is None and state in COMPLETE:
        raise Failure(f"{state} district {district!r} is not in the directory (PIN {row[1]})")
    return state, label or RENAMED.get((state, district), district), district


def build(raw, directory):
    """The module text for the bytes `raw` of IN.txt, using the directory.json at `directory`."""
    labels, names = read_directory(directory)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Failure("not UTF-8") from None
    areas = {}  # pin -> set of (state, district)
    aliases = {}  # (state, district) -> set of other names
    for number, row in enumerate(csv.reader(text.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE), 1):
        if len(row) != 12 or row[0] != "IN" or not _PIN.fullmatch(row[1]):
            raise Failure(f"line {number} is not a GeoNames India row")
        state, label, given = area_of(row, labels, names)
        areas.setdefault(row[1], set()).add((state, label))
        if given != label and (state, given) in RENAMED:
            aliases.setdefault((state, label), set()).add(given)
    districts, states = {}, {}
    for pin, found in areas.items():
        if len({state for state, _ in found}) > 1:
            continue  # in two states: left out
        (state,) = {state for state, _ in found}
        if len(found) == 1:
            districts.setdefault((state, next(iter(found))[1]), []).append(pin)
        else:
            states.setdefault(state, []).append(pin)
    if not districts:
        raise Failure("no PIN with a state and district")
    for key, spellings in ALIASES.items():
        if key in districts:
            aliases.setdefault(key, set()).update(spellings)
    for state in COMPLETE:  # the directory's aliases of the districts it holds
        for key in districts:
            if key[0] == state:
                aliases.setdefault(key, set()).update(a for a, label in names[state].items() if label == key[1])
    folded = {(state, label): {label.casefold()} for state, label in districts}
    aliases = {key: sorted(a for a in found if " ".join(a.split()).casefold() not in folded[key])
               for key, found in aliases.items() if key in districts}
    return render(sha256(raw).hexdigest(), districts, states, {k: v for k, v in aliases.items() if v})


def _lines(pins):
    """The sorted PINs as string literals of 10 PINs each, space-separated across the joins."""
    pins = sorted(pins)
    chunks = [" ".join(pins[i:i + 10]) for i in range(0, len(pins), 10)]
    return [json.dumps(c + " " if i < len(chunks) - 1 else c) for i, c in enumerate(chunks)]


def render(digest, districts, states, aliases):
    head = f'''"""PIN code -> (state, district) for India, generated by scripts/pin_areas.py; do not edit.

PIN areas © GeoNames, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), https://www.geonames.org/.
Source: {SOURCE_URL} (sha256 {ZIP_SHA256}, downloaded {DOWNLOADED}),
file IN.txt (sha256 {digest}). Changed: GeoNames state and district names are mapped to the site's labels
(geo/data/directory.json); Leh and Kargil are Ladakh's; a PIN in two states is left out and a PIN in two
districts of one state has its state only. A few districts carry their current name (RENAMED), with the
GeoNames name as an alias; Bihar's carry the directory's aliases.

    area("670141") == ("Kerala", "Kannur"); area("201301") == ("Uttar Pradesh", None); an unlisted PIN gives None.
"""
'''.replace("©", "(c)")  # ASCII file; the credit line below keeps the (c) mark in words
    head = head.replace("PIN areas (c) GeoNames", "PIN areas © GeoNames")
    body = ["import re", "", "_DISTRICTS = ("]
    for (state, district), pins in sorted(districts.items()):
        chunks = _lines(pins)
        body.append(f"    ({json.dumps(state)}, {json.dumps(district)},")
        body += [f"        {c}" for c in chunks[:-1]] + [f"        {chunks[-1]}),"]
    body += [")", "", "_STATES = ("]
    for state, pins in sorted(states.items()):
        chunks = _lines(pins)
        body.append(f"    ({json.dumps(state)},")
        body += [f"        {c}" for c in chunks[:-1]] + [f"        {chunks[-1]}),"]
    body += [")", "", "_ALIASES = ("]
    for (state, district), found in sorted(aliases.items()):
        body.append(f"    ({json.dumps(state)}, {json.dumps(district)}, {json.dumps(found)}),".replace("[", "(").replace("]", ",)"))
    body += [")", "", "_table = None", "_names = None", "_WORD = re.compile(r\"[^\\W_]+\")  # a run of letters or digits", "", "",
             "def words(text):", '    """The casefolded words of `text` (runs of letters and digits) as a tuple."""',
             "    return tuple(_WORD.findall(text.casefold()))", "", "",
             "def _build():", "    table = {}",
             "    for state, district, pins in _DISTRICTS:",
             "        for pin in pins.split():", "            table[pin] = (state, district)",
             "    for state, pins in _STATES:",
             "        for pin in pins.split():", "            table[pin] = (state, None)",
             "    return table", "", "",
             "def area(pin):",
             '    """(state, district or None) of a six-digit PIN, or None when it is unknown or lies in two states."""',
             "    global _table", "    if _table is None:", "        _table = _build()",
             "    return _table.get(pin) if isinstance(pin, str) else None", "", "",
             "def districts(state):",
             '    """{word tuple: district label} of the districts of `state`, each under its label and its aliases (empty for none)."""',
             "    global _names", "    if _names is None:", "        _names = {}",
             "        for s, label, _ in _DISTRICTS:", "            _names.setdefault(s, {})[words(label)] = label",
             "        for s, label, spellings in _ALIASES:", "            for spelling in spellings:",
             "                _names.setdefault(s, {})[words(spelling)] = label",
             "    return _names.get(state, {})", ""]
    return head + "\n".join(body)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pin_areas", description="Generate live/pin_areas.py from GeoNames IN.txt.")
    ap.add_argument("source", help="GeoNames IN.txt")
    ap.add_argument("--output", help="write here instead of stdout")
    ap.add_argument("--directory", default=str(ROOT / "geo" / "data" / "directory.json"))
    args = ap.parse_args(argv)
    try:
        text = build(Path(args.source).read_bytes(), args.directory)
    except Failure as failure:
        print(f"pin_areas: {failure.args[0]}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
