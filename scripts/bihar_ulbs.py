"""Generate live/bihar_ulbs.py, Bihar's urban local bodies -> district, from a saved copy of the English Wikipedia page
"List of urban local bodies in Bihar" (CC BY-SA 4.0).

    python3 -I scripts/bihar_ulbs.py PAGE.html > live/bihar_ulbs.py
    python3 -I scripts/bihar_ulbs.py PAGE.html --output live/bihar_ulbs.py

PAGE.html is the page's HTML (https://en.wikipedia.org/wiki/List_of_urban_local_bodies_in_Bihar), read as untrusted data. The
tables whose header has "ULB Name" (or "Corporation Name") and "District" are read; a row whose first cell is a number is a
body, its second cell the name (which must end in one of KINDS) and its fourth the district, which must be one of the labels or
aliases of live.eproc2_export.DISTRICTS (Bihar's 38), or the generator fails (exit 1, nothing written). Only names, kinds and
districts are read; nothing else of the page is kept. The output is deterministic: equal input, equal bytes.

Names are normalised (NFKD without marks, casefolded, runs of letters and digits joined by one space) with the kind words
removed. A name that two bodies of different districts share is not in BODIES but in AMBIGUOUS. ALIASES are spellings the
tenders use that differ from the source's; each has its reason and must point at a body of the source, or the generator fails.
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
from live import eproc2_export as ee  # noqa: E402  (DISTRICTS: the labels the output may use)

SOURCE_URL = "https://en.wikipedia.org/wiki/List_of_urban_local_bodies_in_Bihar"
REVISION = "1388264836"  # the page's revision, last edited 27 November 2026 09:44
RETRIEVED = "2026-12-15"
LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
# The words that name the kind of a body, as word tuples (normalised); the longest is tried first.
KINDS = (
    ("municipal", "corporation"), ("municipal", "corp"), ("nagar", "nigam"), ("mahanagar", "nigam"),
    ("municipal", "council"), ("municipality",), ("nagar", "parishad"), ("nagar", "parisad"), ("nagar", "parishat"),
    ("nagar", "panchayat"), ("nagar", "panchyat"), ("nagar", "panchayet"), ("notified", "area", "committee"),
    ("notified", "area", "council"),
)
# alias spelling -> (the body it spells, why). Only spellings seen in tenders or in the source's own City column.
ALIASES = {
    "biharsharif": ("bihar sharif", "tenders write the city as one word (Biharsharif Municipal Corporation)"),
    "khushrupur": ("khusrupur", "tenders spell it with an h (Khushrupur Nagar Panchayat)"),
    "muzaffpapur": ("muzaffarpur", "typo seen in a tender division (Muzaffpapur Municipal Corporation)"),
    "pakri dayal": ("pakari dayal", "the source's City column spells it Pakri Dayal"),
    "macchargawan": ("macchargawan yogapatti", "the source's City column gives Macchargawan alone"),
    "shekhopursarai": ("shekhopur sarai", "the source's City column writes it as one word"),
    "kusheshwar asthan": ("kusheshwar asthan east", "the source's City column gives Kusheshwar Asthan"),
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
            elif tag == "br" and top["cell"] is not None:
                top["cell"].append(" ")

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
        elif tag in ("style", "script") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._stack and not self._skip and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)


def district_label(text):
    labels = {normalise(s): label for label, spellings in ee.DISTRICTS.items() for s in spellings}
    label = labels.get(normalise(re.sub(r"\s+district$", "", text.strip(), flags=re.I)))
    if label is None:
        raise Failure(f"district {text!r} is not one of Bihar's 38")
    return label


def strip_kind(name):
    """(words of the name without its kind, the kind) for a source name, or Failure."""
    given = normalise(name)
    for kind in sorted(KINDS, key=lambda k: -len(k)):
        if len(given) > len(kind) and given[-len(kind):] == kind:
            return given[:-len(kind)], kind
    raise Failure(f"{name!r} does not end in a kind word")


def bodies(raw):
    """[(name words, kind, district label)] of the source bytes, in source order."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise Failure("not UTF-8") from None
    parser = _Tables()
    parser.feed(text)
    found = []
    for rows in parser.done:
        head = [c.casefold() for c in rows[0]] if rows else []
        if len(head) < 4 or head[1] not in ("ulb name", "corporation name") or head[3] != "district":
            continue
        for row in rows[1:]:
            if not row or not row[0].isdigit():
                continue
            if len(row) < 4 or not row[1] or not row[3]:
                raise Failure(f"short row {row!r}")
            words, kind = strip_kind(row[1])
            found.append((words, kind, district_label(row[3])))
    if not found:
        raise Failure("no table of bodies found")
    return found


def build(raw, aliases=ALIASES):
    """The module text for the bytes `raw` of the saved page; `aliases` is ALIASES unless a test gives its own."""
    found = bodies(raw)
    seen = {}
    for words, _, label in found:
        seen.setdefault(" ".join(words), set()).add(label)
    for alias, (target, reason) in aliases.items():
        if target not in seen:
            raise Failure(f"alias {alias!r} points at {target!r}, which is no body of the source")
        if alias in seen:
            raise Failure(f"alias {alias!r} is a body of the source")
        seen[alias] = set(seen[target])
    table = {name: next(iter(labels)) for name, labels in seen.items() if len(labels) == 1}
    ambiguous = {name: sorted(labels) for name, labels in seen.items() if len(labels) > 1}
    return render(sha256(raw).hexdigest(), len(found), table, ambiguous, aliases)


def render(digest, count, table, ambiguous, aliases):
    why = {alias: reason for alias, (_, reason) in aliases.items()}
    head = f'''"""Bihar's urban local bodies -> district, generated by scripts/bihar_ulbs.py; do not edit.

Body names and districts from the English Wikipedia page "List of urban local bodies in Bihar", CC BY-SA 4.0
({LICENCE_URL}), {SOURCE_URL}
(revision {REVISION}, retrieved {RETRIEVED}, sha256 of the saved page
{digest}). Changed: the page's districts are mapped to the
labels of live.eproc2_export.DISTRICTS, names are normalised and stripped of their kind word, a few spellings are added as
ALIASES, and a name two districts share is left out of BODIES (AMBIGUOUS). {count} bodies were read.

    district_of_body("PIPRA NAGAR PANCHAYAT") == ("Supaul", "pipra"); a text that is not exactly a body gives (None, None).
"""
'''
    lines = ["import re", "import unicodedata", "", "KINDS = ("]
    lines += [f"    ({', '.join(json.dumps(w) for w in k)}{',' if len(k) == 1 else ''})," for k in sorted(KINDS)]
    lines += [")", "", "BODIES = {"]
    for name, label in sorted(table.items()):
        lines.append(f"    {json.dumps(name)}: {json.dumps(label)}," + (f"  # alias: {why[name]}" if name in why else ""))
    lines += ["}", "", "# a name that two bodies of different districts share: no district", "AMBIGUOUS = {"]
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
              '    """(district, body) when `text`, without one kind word group at its start or its end, is exactly the name of one body;',
              "    body is the normalised name. (None, None) for anything else, a name two districts share included.\"\"\"",
              "    if not isinstance(text, str):", "        return None, None",
              "    given, found = normalise(text), set()",
              "    for kind in _KINDS:", "        size = len(kind)",
              "        for rest in (given[size:] if given[:size] == kind else None, given[:-size] if given[-size:] == kind else None):",
              "            name = \" \".join(rest) if rest else \"\"",
              "            if name in AMBIGUOUS:", "                return None, None",
              "            if name in BODIES:", "                found.add(name)",
              "    if len(found) != 1:", "        return None, None",
              "    (name,) = found", "    return BODIES[name], name", ""]
    return head + "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bihar_ulbs", description="Generate live/bihar_ulbs.py from the saved Wikipedia page.")
    ap.add_argument("source", help="the saved HTML of the page")
    ap.add_argument("--output", help="write here instead of stdout")
    args = ap.parse_args(argv)
    try:
        text = build(Path(args.source).read_bytes())
    except Failure as failure:
        print(f"bihar_ulbs: {failure.args[0]}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
