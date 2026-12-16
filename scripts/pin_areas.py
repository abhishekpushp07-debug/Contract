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
Current names (L10.18, L10.24): RENAMED maps (state, GeoNames name) to the district's current official name, each entry with
its source; the output carries the current name and lists the GeoNames name as an alias of it (with the spellings
of ALIASES), so `districts(state)` finds a district under either. For Bihar the directory's aliases are listed too.
L10.24: ALIASES adds the spellings the portals use (and towns that hold another district's name, listed under the
district they lie in) to a district of the table or a NAMED one. NAMED lists the districts a state has today that GeoNames
has no PIN for, each with the official page that shows it; they are found by name (`districts(state)`) and never by PIN
(`area(pin)`), as is every verified directory district of a COMPLETE state that has no PIN (Bihar: Arwal, Sheohar). A RENAMED
or NAMED entry of an unknown state, or a NAMED district that has PINs, fails; an ALIASES entry naming no district of the input is skipped.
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
    # L10.24 (official sites fetched 2026-12-16; the title of each page names the district as shown)
    ("Madhya Pradesh", "East Nimar"): "Khandwa",  # https://khandwa.nic.in/ ("District Khandwa")
    ("Madhya Pradesh", "West Nimar"): "Khargone",  # https://khargone.nic.in/ ("District Khargone")
    ("Uttar Pradesh", "Kheri"): "Lakhimpur Kheri",  # https://kheri.nic.in/ ("District Lakhimpur Kheri")
    ("Uttar Pradesh", "Sant Ravidas Nagar"): "Bhadohi",  # https://bhadohi.nic.in/ ("District Sant Ravidasnagar Bhadohi")
    ("Maharashtra", "Raigarh"): "Raigad",  # https://raigad.gov.in/ (Raigad district, Maharashtra Government)
    ("West Bengal", "Darjiling"): "Darjeeling",  # https://darjeeling.gov.in/ ("Darjeeling District")
    ("West Bengal", "West Midnapore"): "Paschim Medinipur",  # https://paschimmedinipur.gov.in/ ("District Paschim Medinipur")
    ("West Bengal", "East Midnapore"): "Purba Medinipur",  # https://purbamedinipur.gov.in/ ("Purba Medinipur")
    ("West Bengal", "North Dinajpur"): "Uttar Dinajpur",  # https://uttardinajpur.gov.in/ ("Uttar Dinajpur District")
}
# L10.24 Other spellings of a district, listed as aliases of its label (a GeoNames district, a RENAMED one or a NAMED one):
# the old name's spellings and the spellings the portals' office names use (seen in the live exports). A spelling that is
# also a word ("Agar") or a name of two districts ("Burdwan") is not listed.
ALIASES = {
    ("Maharashtra", "Ahilyanagar"): ("Ahmednagar",),
    ("Maharashtra", "Aurangabad"): ("Chhatrapati Sambhajinagar",),  # official name; the label stays GeoNames' (not renamed)
    ("Maharashtra", "Osmanabad"): ("Dharashiv",),  # as above
    ("Uttar Pradesh", "Ambedkar Nagar"): ("Ambedkarnagar",),
    ("Uttar Pradesh", "Bulandshahr"): ("Bulandshahar",),
    ("Uttar Pradesh", "Budaun"): ("Badaun",),
    ("Uttar Pradesh", "Ballia"): ("Baliya",),
    ("Uttar Pradesh", "Raebareli"): ("Raibareilly",),
    ("Uttar Pradesh", "Sant Kabir Nagar"): ("Santkabirnagar",),
    ("Uttar Pradesh", "Bhadohi"): ("Santravidas Nagar",),
    ("Uttar Pradesh", "Farrukhabad"): ("Farukhabad",),
    ("Uttar Pradesh", "Pilibhit"): ("Pilibheet",),
    ("Uttar Pradesh", "Lakhimpur Kheri"): ("Lakhimpur",),
    ("Uttar Pradesh", "Kanpur Nagar"): ("Kanpur",),  # "Kanpur Dehat" still wins where both occur (the longer span)
    ("Madhya Pradesh", "Ashok Nagar"): ("Ashoknagar",),
    ("Madhya Pradesh", "Agar Malwa"): ("Aagar",),
    # Towns whose name holds another district's name; listed under the district they lie in, so the longer span wins.
    ("Uttar Pradesh", "Agra"): ("Fatehpur Sikri",),  # https://agra.nic.in/ (the district's site lists Fatehpur Sikri)
    ("Madhya Pradesh", "Narmadapuram"): ("Seoni Malwa",),  # https://narmadapuram.nic.in/ (its sub-divisions and blocks page lists Seoni Malwa)
    ("Uttar Pradesh", "Bagpat"): ("Baghpat",),  # the spelling of the portals; the district's own site was not reachable
}
# L10.24 NAMED: districts the state lists today that GeoNames has no PIN for, as (state, label): source. They are found by
# name (districts()) and never by PIN (area()). For COMPLETE states every verified directory district missing from GeoNames
# is named too, the directory being its source.
NAMED = {
    ("Uttar Pradesh", "Amethi"): "https://amethi.nic.in/",  # "District Amethi"
    ("Uttar Pradesh", "Hapur"): "https://hapur.nic.in/",  # "District Hapur"
    ("Uttar Pradesh", "Kasganj"): "https://kasganj.nic.in/",  # "Kasganj"
    ("Uttar Pradesh", "Sambhal"): "https://sambhal.nic.in/",  # "District Sambhal"
    ("Uttar Pradesh", "Shamli"): "https://shamli.nic.in/",  # "District Shamli"
    ("Madhya Pradesh", "Agar Malwa"): "https://agarmalwa.nic.in/",  # "जिला आगर मालवा"
    ("Madhya Pradesh", "Harda"): "https://harda.nic.in/",  # "जिला हरदा"
    ("Madhya Pradesh", "Maihar"): "https://maihar.nic.in/",  # "जिला मैहर"
    ("Madhya Pradesh", "Mauganj"): "https://mauganj.nic.in/",  # "जिला मऊगंज"
    ("Madhya Pradesh", "Niwari"): "https://niwari.nic.in/",  # "जिला प्रशासन निवाड़ी"
    ("Madhya Pradesh", "Pandhurna"): "https://pandhurna.nic.in/",  # "जिला पांढुर्णा"
    ("Maharashtra", "Palghar"): "https://palghar.gov.in/",  # "जिल्हा पालघर"
    ("West Bengal", "Jhargram"): "https://jhargram.gov.in/",  # "Jhargram District"
    ("Jharkhand", "Khunti"): "https://khunti.nic.in/",  # "District Khunti"
}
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
    named = set()  # (state, label) with no PIN
    for key in NAMED:
        if key[0] not in labels:
            raise Failure(f"NAMED entry {key!r} has an unknown state")
        if key in districts:
            raise Failure(f"NAMED entry {key!r} has PINs")
        named.add(key)
    for state in COMPLETE:  # every district the directory holds, with or without a PIN
        named.update((state, label) for label in set(names[state].values()) if (state, label) not in districts)
    for key in RENAMED:
        if key[0] not in labels:
            raise Failure(f"RENAMED entry {key!r} has an unknown state")
    known = set(districts) | named
    for key, spellings in ALIASES.items():
        if key in known:
            aliases.setdefault(key, set()).update(spellings)
    for state in COMPLETE:  # the directory's aliases of the districts it holds
        for key in known:
            if key[0] == state:
                aliases.setdefault(key, set()).update(a for a, label in names[state].items() if label == key[1])
    aliases = {key: sorted(a for a in found if " ".join(a.split()).casefold() != key[1].casefold())
               for key, found in aliases.items() if key in known}
    return render(sha256(raw).hexdigest(), districts, states, {k: v for k, v in aliases.items() if v}, sorted(named))


def _lines(pins):
    """The sorted PINs as string literals of 10 PINs each, space-separated across the joins."""
    pins = sorted(pins)
    chunks = [" ".join(pins[i:i + 10]) for i in range(0, len(pins), 10)]
    return [json.dumps(c + " " if i < len(chunks) - 1 else c) for i, c in enumerate(chunks)]


def render(digest, districts, states, aliases, named=()):
    head = f'''"""PIN code -> (state, district) for India, generated by scripts/pin_areas.py; do not edit.

PIN areas © GeoNames, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/), https://www.geonames.org/.
Source: {SOURCE_URL} (sha256 {ZIP_SHA256}, downloaded {DOWNLOADED}),
file IN.txt (sha256 {digest}). Changed: GeoNames state and district names are mapped to the site's labels
(geo/data/directory.json); Leh and Kargil are Ladakh's; a PIN in two states is left out and a PIN in two
districts of one state has its state only. A few districts carry their current name (RENAMED), with the
GeoNames name as an alias; Bihar's carry the directory's aliases. NAMED districts have no PIN and are listed by name only.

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
    body += [")", "", "_NAMED = ("]  # districts with no PIN: found by name only
    body += [f"    ({json.dumps(state)}, {json.dumps(label)})," for state, label in named]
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
             "        for s, label in _NAMED:", "            _names.setdefault(s, {})[words(label)] = label",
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
