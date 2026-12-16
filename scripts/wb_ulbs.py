"""Generate live/wb_ulbs.py, West Bengal's urban local bodies -> district, from a saved copy of the English Wikipedia page
"List of cities and towns in West Bengal" (CC BY-SA 4.0).

    python3 -I scripts/wb_ulbs.py PAGE.html > live/wb_ulbs.py
    python3 -I scripts/wb_ulbs.py PAGE.html --output live/wb_ulbs.py

PAGE.html is the page's HTML (https://en.wikipedia.org/wiki/List_of_cities_and_towns_in_West_Bengal), read as untrusted data.
The table whose header is "District", "Headquarters", "Municipal Corporations", "Municipalities" is read: each row's first
cell is a district, the third and fourth cells are comma-separated names of corporations and municipalities (a dash is none).
The page's district must be one of the labels of live.pin_areas.districts("West Bengal") (or one of DISTRICT_SPELLINGS), or the
generator fails (exit 1, nothing written). Only names and districts are read; nothing else of the page is kept. The output is
deterministic: equal input, equal bytes.

Names are normalised (NFKD without marks, casefolded, runs of letters and digits joined by one space). A name that two
districts share, or that SPANS lists, is not in BODIES but in AMBIGUOUS. A SPANS entry must be confirmed by the page's own table
of urban agglomerations (the "Name" and "District" columns list both districts), or the generator fails. ALIASES are spellings
the tenders use that differ from the source's; each has its reason and must point at a body of the source, or the generator
fails.
"""
import argparse
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from live import pin_areas  # noqa: E402  (districts: the labels the output may use)

SOURCE_URL = "https://en.wikipedia.org/wiki/List_of_cities_and_towns_in_West_Bengal"
REVISION = "1384032007"  # the page's revision, last edited 6 November 2026 06:34
RETRIEVED = "2026-12-16"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
# The words that name the kind of a body, as word tuples (normalised); the longest is tried first. "mc" is the portal's
# abbreviation (CHANDANNAGAR MC, SILIGURI MC).
KINDS = (("municipal", "corporation"), ("municipal", "corp"), ("municipality",), ("mc",))
# the source's spelling of a district -> the label of live.pin_areas.districts
DISTRICT_SPELLINGS = {"dakshin dinajpur": "South Dinajpur"}
# name -> its districts, for a body the page's urban agglomeration table puts in two districts
SPANS = {"siliguri": ("Darjeeling", "Jalpaiguri")}
# alias spelling -> (the body it spells, why). Only spellings seen in tenders.
ALIASES = {
    "bongaon": ("bangaon", "tenders spell it Bongaon (the source: Bangaon)"),
    "champdany": ("champdani", "tenders spell it Champdany"),
    "jhaldah": ("jhalda", "tenders spell it Jhaldah"),
    "kaliyaganj": ("kaliaganj", "tenders spell it Kaliyaganj"),
    "khardah": ("khardaha", "tenders spell it Khardah"),
    "north dum dum": ("north dumdum", "tenders write it as three words"),
    "south dum dum": ("south dumdum", "tenders write it as three words"),
    "hooghly": ("hooghly chinsurah", "the town is also called Hooghly"),
}
_WORD = re.compile(r"[^\W_]+")


class Failure(Exception):
    """The input cannot be turned into a table; args[0] says why."""


def normalise(text):
    """The words of `text` as a tuple: NFKD without combining marks, casefolded, runs of letters and digits."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return tuple(_WORD.findall(plain.casefold()))


class _Tables(HTMLParser):
    """Every table as a list of rows of cell texts (th and td); a nested table is read as its own."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.done, self._stack, self._skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append({"rows": [], "row": None, "cell": None})
        elif self._stack:
            top = self._stack[-1]
            if tag == "tr":
                top["row"] = []
            elif tag in ("td", "th") and top["row"] is not None:
                top["cell"] = []
            elif tag in ("style", "script"):
                self._skip += 1
            elif tag == "sup" and top["cell"] is not None:
                self._skip += 1  # a reference mark [8]
            elif tag == "br" and top["cell"] is not None:
                top["cell"].append(", ")

    def handle_endtag(self, tag):
        if not self._stack:
            return
        top = self._stack[-1]
        if tag in ("td", "th") and top["cell"] is not None and top["row"] is not None:
            top["row"].append(" ".join("".join(top["cell"]).split()))
            top["cell"] = None
        elif tag == "tr" and top["row"] is not None:
            top["rows"].append(top["row"])
            top["row"] = None
        elif tag == "table":
            self.done.append(self._stack.pop()["rows"])
        elif tag in ("style", "script", "sup") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._stack and not self._skip and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)


def district_label(text):
    labels = {k: v for k, v in pin_areas.districts("West Bengal").items()}
    key = normalise(re.sub(r"\s+district$", "", text.strip(), flags=re.I))
    if " ".join(key) in DISTRICT_SPELLINGS:
        return DISTRICT_SPELLINGS[" ".join(key)]
    label = labels.get(key)
    if label is None:
        raise Failure(f"district {text!r} is not one of West Bengal's districts")
    return label


def strip_kind(name):
    """The words of a source name without a kind word at its end (all of them when it has none)."""
    given = normalise(name)
    for kind in sorted(KINDS, key=lambda k: -len(k)):
        if len(given) > len(kind) and given[-len(kind):] == kind:
            return given[:-len(kind)]
    return given


def bodies(raw):
    """([(name words, district label)] in source order, {name: set of districts of the agglomeration table})."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Failure("not UTF-8") from None
    parser = _Tables()
    parser.feed(text)
    found, spans = [], {}
    for rows in parser.done:
        head = [c.casefold() for c in rows[0]] if rows else []
        if len(head) >= 4 and head[:4] == ["district", "headquarters", "municipal corporations", "municipalities"]:
            for row in rows[1:]:
                if len(row) < 4 or not row[0]:
                    raise Failure(f"short row {row!r}")
                label = district_label(row[0])
                for cell in row[2:4]:
                    for name in cell.split(","):
                        name = name.strip()
                        if name and name not in "-–—":
                            words = strip_kind(name)
                            if not words:
                                raise Failure(f"empty name in {cell!r}")
                            found.append((words, label))
        elif len(head) >= 3 and head[1] == "name" and head[2] == "district":
            for row in rows[1:]:
                if len(row) >= 3:
                    spans[" ".join(normalise(row[1]))] = {district_label(d) for d in row[2].split(",") if d.strip()}
    if not found:
        raise Failure("no table of bodies found")
    return found, spans


def build(raw, aliases=ALIASES, span_table=SPANS):
    """The module text for the bytes `raw` of the saved page; `aliases` and `span_table` are the constants unless a test gives its own."""
    found, agglomerations = bodies(raw)
    seen = {}
    for words, label in found:
        seen.setdefault(" ".join(words), set()).add(label)
    for name, labels in span_table.items():
        if name not in seen:
            raise Failure(f"span {name!r} is no body of the source")
        if agglomerations.get(name) != set(labels):
            raise Failure(f"span {name!r}: the source's agglomeration table does not list {sorted(labels)}")
        seen[name] = set(labels)
    kept = {}
    for alias, (target, reason) in aliases.items():
        if target not in seen:
            raise Failure(f"alias {alias!r} points at {target!r}, which is no body of the source")
        if alias in seen:
            raise Failure(f"alias {alias!r} is a body of the source")
        seen[alias] = set(seen[target])
        kept[alias] = (target, reason)
    table = {name: next(iter(labels)) for name, labels in seen.items() if len(labels) == 1}
    ambiguous = {name: sorted(labels) for name, labels in seen.items() if len(labels) > 1}
    return render(sha256(raw).hexdigest(), len(found), table, ambiguous, kept)


def render(digest, count, table, ambiguous, aliases):
    why = {alias: reason for alias, (_, reason) in aliases.items()}
    head = f'''"""West Bengal's urban local bodies -> district, generated by scripts/wb_ulbs.py; do not edit.

Body names and districts from the English Wikipedia page "List of cities and towns in West Bengal", CC BY-SA 4.0
({LICENCE_URL}), {SOURCE_URL}
(revision {REVISION}, retrieved {RETRIEVED}, sha256 of the saved page
{digest}). Changed: the page's districts are mapped to the
labels of live.pin_areas.districts("West Bengal"), names are normalised and stripped of their kind word, a few spellings are
added as ALIASES, and a name two districts share (Siliguri) is left out of BODIES (AMBIGUOUS). {count} bodies were read.

    district_of_body("SILIGURI MC") == (None, None); district_of_body("CHAMPDANY") == ("Hooghly", "champdany"); a text that is
    not exactly a body, with or without its kind word, gives (None, None).
"""
'''
    lines = ["import re", "import unicodedata", "", "KINDS = ("]
    lines += [f"    ({', '.join(json.dumps(w) for w in k)}{',' if len(k) == 1 else ''})," for k in sorted(KINDS)]
    lines += [")", "", "BODIES = {"]
    for name, label in sorted(table.items()):
        lines.append(f"    {json.dumps(name)}: {json.dumps(label)}," + (f"  # alias: {why[name]}" if name in why else ""))
    lines += ["}", "", "# a name that two districts share, or that the source's agglomeration table puts in two: no district", "AMBIGUOUS = {"]
    lines += [f"    {json.dumps(n)}: {json.dumps(l)}," for n, l in sorted(ambiguous.items())]
    lines += ["}", "", "# alias -> (the body it spells, why)", "ALIASES = {"]
    lines += [f"    {json.dumps(a)}: ({json.dumps(t)}, {json.dumps(r)})," for a, (t, r) in sorted(aliases.items())]
    lines += ["}", f"SOURCE_URL = {json.dumps(SOURCE_URL)}", f"RETRIEVED = {json.dumps(RETRIEVED)}",
              f"SOURCE_SHA256 = {json.dumps(digest)}", "", "_WORD = re.compile(r\"[^\\W_]+\")", "_KINDS = sorted(KINDS, key=lambda k: -len(k))",
              "", "", "def normalise(text):",
              '    """The words of `text` as a tuple: NFKD without combining marks, casefolded, runs of letters and digits."""',
              '    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))',
              "    return tuple(_WORD.findall(plain.casefold()))", "", "",
              "def district_of_body(text):",
              '    """(district, body) when `text`, with or without one kind word at its end, is exactly the name of one body;',
              "    body is the normalised name. (None, None) for anything else, a name two districts share included.\"\"\"",
              "    if not isinstance(text, str):", "        return None, None",
              "    given, found = normalise(text), set()",
              "    candidates = [given]",
              "    for kind in _KINDS:", "        size = len(kind)",
              "        if len(given) > size and given[-size:] == kind:", "            candidates.append(given[:-size])",
              "    for rest in candidates:", "        name = \" \".join(rest)",
              "        if name in AMBIGUOUS:", "            return None, None",
              "        if name in BODIES:", "            found.add(name)",
              "    if len(found) != 1:", "        return None, None",
              "    (name,) = found", "    return BODIES[name], name", ""]
    return head + "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="wb_ulbs", description="Generate live/wb_ulbs.py from the saved Wikipedia page.")
    ap.add_argument("source", help="the saved HTML of the page")
    ap.add_argument("--output", help="write here instead of stdout")
    args = ap.parse_args(argv)
    try:
        text = build(Path(args.source).read_bytes())
    except Failure as failure:
        print(f"wb_ulbs: {failure.args[0]}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
