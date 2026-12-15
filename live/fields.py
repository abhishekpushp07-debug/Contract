"""Normalize printed tender amounts and dates into fields with exact provenance (B03.16 - B03.20).

A reader hands over cells: the field a printed value belongs to, its exact wording and label, and
where it was found. Nothing here fetches, reads a clock or guesses: a value that needs a guess stays
"unresolved" with a reason, keeps its wording and is never filled from another field. Days and
wall-clock times are IST (UTC+05:30); instants are stored in UTC.

B03.16: amounts are integer paise. Figures take ₹, Rs., INR or रु. and /-, Indian (1,25,000) or
western (125,000) grouping, Devanagari digits and lakh, lac(s), crore, cr, लाख or करोड़. Mixed
grouping (1,2,5,000), 1.25.000, leading zeros, signs, sub-paisa fractions, mixed digit scripts,
other numeral forms (①, ²), words, other currencies, a unit only in the label and a missing rupee
mark (text or label) are unresolved.

B03.17: estimate, tender_fee, processing_fee and emd never stand in for each other. A money cell
whose label names one of them cannot be recorded as another, and one whose label names several is
refused; any fee or charge (fee, charges, शुल्क) is a tender_fee unless it is the processing fee,
so it never feeds the estimate or the EMD. An EMD is "amount"; "exempt" only on explicit
wording (exempted, Nil (exempted), EMD exemption, छूट); "unknown" when blank, "-" or NA; otherwise
"unresolved", as are cells that disagree. Decision: a bare zero ("0", "Nil", "₹ 0.00") is unresolved
"zero" in every money field. Portals print it for exempted deposits and for unfilled fields alike,
so it is neither an amount nor an exemption until the wording says which.

B03.18 and B03.19: published, submission_start, closing and opening are each read only from their
own cells. A numeric date is read day- or month-first only when the source profile declares "dmy"
or "mdy"; without one, only when the order cannot matter (a part above 12, or equal parts). ISO
dates and named months need no convention; two-digit years are not read. A time with no zone, or
marked IST, is IST. A submission start after the closing time is refused.

B03.20: each field lists every cell it was read from as a Source (source id, version = the
capture's SHA-256, page, locator, label, original text, character span, rule id), deduplicated and
sorted, so the same input always gives the same sources.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
import unicodedata

from live.accounting import _label
from normalize.money import _NUM  # the repository's Indian and western digit grouping
from pages import evidence
from policy.model import fields as _members, require

IST = timezone(timedelta(hours=5, minutes=30))
MONEY = ("estimate", "tender_fee", "processing_fee", "emd")
DATES = ("published", "submission_start", "closing", "opening")
FIELDS = MONEY + DATES
CONVENTIONS = ("dmy", "mdy")
SETTLED = ("amount", "exempt", "resolved")
_VALUE = ("state", "reason", "paise", "currency", "local", "utc")  # what a Field takes from a Reading
MAX_TEXT, MAX_CELLS = 512, 256


def _rx(pattern):
    return re.compile(unicodedata.normalize("NFKC", pattern))


_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_CUR = r"(?:₹|rs\.?|inr|रु\.?)"
_BLANK = _rx(rf"(?:{_CUR} ?)?(?:[-–—]{{1,3}}|na|n/a|n\.a\.?|not applicable)?")
_AMOUNT = _rx(rf"(?P<neg>[-−–] ?)?(?:(?P<cur>{_CUR}) ?)?(?P<neg2>[-−–] ?)?(?P<num>[0-9][0-9,.]*)"
              r"(?: ?(?P<unit>lakhs?|lacs?|crores?|cr|लाख|करोड़)\.?)?(?: ?/-)?(?: only)?")
_ZERO = _rx(rf"(?:{_CUR} ?)?(?:nil|zero)(?: ?/-)?")
_LABEL_CUR = _rx(r"₹|(?<![a-z])(?:rs|inr)(?![a-z])|रु|rupees")
_LABEL_UNIT = _rx(r"(?<![a-z])(?:lakhs?|lacs?|crores?|cr|thousands?)(?![a-z])|लाख|करोड़")
_EXEMPT = _rx(r"(?:(?:nil|0|zero) )?(?:emd )?(?:is )?(?:exempted|exempt|exemption)|(?:ईएमडी )?छूट")
_ROLES = {name: _rx(pattern) for name, pattern in (
    ("estimate", r"estimat|tender value|value of (?:the )?(?:work|tender)|put to tender|अनुमानित"),
    ("tender_fee", r"(?<!processing )\b(?:fees?|charges?)\b|शुल्क|(?:tender|document|form) cost"
                   r"|cost of (?:the )?(?:tender |bid )?documents?"),
    ("processing_fee", r"processing (?:fees?|charges?)"),
    ("emd", r"\bemd\b|earnest money|bid security|धरोहर"))}
_MONTHS = "january february march april may june july august september october november december"
_NAMES = {name: n for n, month in enumerate(_MONTHS.split(), 1)
          for name in (month, month[:3])} | {"sept": 9}
_CLOCK = (r"(?:(?:,? |t)(?P<h>[0-9]{1,2})[:.](?P<mi>[0-9]{2})(?::(?P<s>[0-9]{2}))?"
          r"(?: ?(?P<ap>[ap])\.?m\.?)?(?: ?hrs?\.?)?)?(?: ?\(?ist\)?)?")
_FORMS = tuple((kind, re.compile(pattern + _CLOCK)) for kind, pattern in (
    ("iso", r"(?P<y>[0-9]{4})-(?P<m>[0-9]{2})-(?P<d>[0-9]{2})"),
    ("numeric", r"(?P<a>[0-9]{1,2})(?P<sep>[/.-])(?P<b>[0-9]{1,2})(?P=sep)(?P<y>[0-9]{4})"),
    ("named", r"(?P<d>[0-9]{1,2})(?:st|nd|rd|th)?[ /-](?P<name>[a-z]{3,9})\.?[ ,/-]{1,2}"
              r"(?P<y>[0-9]{4})"),
    ("named", r"(?P<name>[a-z]{3,9})\.? (?P<d>[0-9]{1,2})(?:st|nd|rd|th)?,? (?P<y>[0-9]{4})")))
_SITE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9]{2}:[0-9]{2})?")  # lib/search.ts validLocalDate


@dataclass(frozen=True)
class Reading:
    """What one printed value says. state: amount, exempt, resolved, unknown or unresolved."""
    state: str
    reason: str | None = None
    rule: str = ""
    paise: int | None = None
    currency: str | None = None
    local: str | None = None   # IST wall clock "2026-04-03T17:00", or the day "2026-04-03"
    utc: str | None = None     # "2026-04-03T11:30:00Z", only when a time was printed


@dataclass(frozen=True)
class Source:
    """Where one printed value was read: enough to point at the exact wording."""
    source_id: str
    version: str                  # SHA-256 of the captured response
    page: int | None
    locator: str | None
    label: str | None
    text: str                     # the original wording, unchanged
    span: tuple[int, int] | None  # character offsets of text on its page, when known
    rule: str


@dataclass(frozen=True)
class Field:
    """One normalized field of one version and every cell it was read from."""
    name: str
    state: str
    reason: str | None
    paise: int | None
    currency: str | None
    local: str | None
    utc: str | None
    sources: tuple[Source, ...]

    @property
    def rupees(self):
        return None if self.paise is None else Decimal(self.paise).scaleb(-2)


def _fold(text):
    """NFKC, casefolded and single-spaced, with Devanagari digits in ASCII. For matching only."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().translate(_DIGITS).split())


def _digits(text):
    """Why the digits of a printed value cannot be read, if they cannot: a numeral form NFKC would
    fold into a digit (①, ², fullwidth) or ASCII and Devanagari digits in one value."""
    if any(c.isnumeric() and c not in "0123456789०१२३४५६७८९" for c in text):
        return "digit_form"
    if any(c in "0123456789" for c in text) and any("०" <= c <= "९" for c in text):
        return "mixed_digits"


def _doubt(reason, rule):
    return Reading("unresolved", reason, rule)


def amount(text, label=None, currency=True):
    """Read one printed amount as integer paise. With `currency`, a rupee mark must be printed in
    the text or in its label."""
    folded = _fold(text)
    if _BLANK.fullmatch(folded):
        return Reading("unknown", rule="blank.v1")
    if _ZERO.fullmatch(folded):
        return _doubt("zero", "amount.v1")
    if _digits(text):
        return _doubt(_digits(text), "amount.v1")
    match = _AMOUNT.fullmatch(folded)
    if not match:
        return _doubt("unrecognized", "amount.v1")
    if match["neg"] or match["neg2"]:
        return _doubt("negative", "amount.v1")
    if not re.fullmatch(_NUM, match["num"]):
        return _doubt("grouping", "amount.v1")
    if re.match("0[0-9,]", match["num"]):
        return _doubt("leading_zero", "amount.v1")  # "₹00012"; "₹0.50 lakh" stays readable
    unit = match["unit"] or ""
    if not unit and label and _LABEL_UNIT.search(_fold(label)):
        return _doubt("unit_in_label", "amount.v1")  # "Estimated Cost (Rs. in lakhs)": 1.25
    places = 7 if unit.startswith(("cr", "क")) else 5 if unit else 0
    _, digits, exponent = Decimal(match["num"].replace(",", "")).as_tuple()
    paise = Decimal((0, digits, exponent + places + 2))  # an exact shift, no context rounding
    if paise != paise.to_integral_value():
        return _doubt("fraction_of_paisa", "amount.v1")
    if not paise:
        return _doubt("zero", "amount.v1")
    inr = bool(match["cur"] or label and _LABEL_CUR.search(_fold(label)))
    if currency and not inr:
        return _doubt("no_currency", "amount.v1")
    return Reading("amount", rule="amount.v1", paise=int(paise), currency="INR" if inr else None)


def deposit(text, label=None):
    """Read an EMD: an amount, an explicit exemption, unknown when blank, or unresolved."""
    words = " ".join(re.sub(r"[()\[\]:;,.\-–—/]", " ", _fold(text)).split())
    if _EXEMPT.fullmatch(words):
        return Reading("exempt", rule="exempt.v1")
    if "exempt" in words or "छूट" in words:
        return _doubt("qualified_exemption", "exempt.v1")  # "Exempted for MSEs", "Not exempted"
    return amount(text, label)


def moment(text, dates=None):
    """Read one printed date or time. `dates` is the source profile's numeric order, if declared."""
    folded = _fold(text)
    if _BLANK.fullmatch(folded):
        return Reading("unknown", rule="blank.v1")
    if _digits(text):
        return _doubt(_digits(text), "date.v1")
    found = next(((kind, m) for kind, form in _FORMS if (m := form.fullmatch(folded))), None)
    if not found:
        return _doubt("unrecognized", "date.v1")
    kind, match = found
    if kind == "numeric":
        a, b = int(match["a"]), int(match["b"])
        if dates:
            (day, month), rule = (a, b) if dates == "dmy" else (b, a), f"date.{dates}.v1"
        elif a == b or (a > 12) != (b > 12):  # the order cannot change the date
            (day, month), rule = (a, b) if b <= 12 else (b, a), "date.unambiguous.v1"
        else:
            return _doubt("ambiguous_date" if a <= 12 else "invalid_date", "date.numeric.v1")
    else:
        rule, day = f"date.{kind}.v1", int(match["d"])
        month = int(match["m"]) if kind == "iso" else _NAMES.get(match["name"])
        if month is None:
            return _doubt("unrecognized", rule)
    year, ap = int(match["y"]), match["ap"]
    clock = match["h"] and [int(match["h"]), int(match["mi"]), int(match["s"] or 0)]
    if not 2000 <= year <= 2099:
        return _doubt("out_of_range", rule)
    if ap and not 1 <= clock[0] <= 12:
        return _doubt("invalid_time", rule)
    if ap:
        clock[0] = clock[0] % 12 + 12 * (ap == "p")
    try:
        at = datetime(year, month, day, *(clock or ()), tzinfo=IST)
    except ValueError:
        return _doubt("invalid_date", rule)
    if not clock:
        return Reading("resolved", rule=rule, local=at.date().isoformat())
    local = at.strftime("%Y-%m-%dT%H:%M") + (f":{clock[2]:02}" if clock[2] else "")
    return Reading("resolved", rule=rule, local=local,
                   utc=at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))


def _cell(item):
    """A validated cell as (field, text, label, page, locator, span)."""
    _members(item, "field text", "label page locator span")
    name, text, label = item["field"], item["text"], item.get("label")
    page, locator, span = item.get("page"), item.get("locator"), item.get("span")
    require(name in FIELDS, "Unknown field")
    require(type(text) is str and len(text) <= MAX_TEXT, "Printed text must be at most 512 characters")
    text.encode("utf-8")  # a lone surrogate raises UnicodeEncodeError, a ValueError
    label = None if label is None else _label(label, "label")
    locator = None if locator is None else _label(locator, "locator")
    require(page is None or type(page) is int and page >= 1, "Invalid page")
    require(page is not None or locator is not None, "A cell needs a page or a locator")
    if span is not None:
        require(isinstance(span, (list, tuple)) and len(span) == 2
                and all(type(n) is int for n in span) and 0 <= span[0]
                and span[1] - span[0] == len(text), "Span does not fit the printed text")
        span = tuple(span)
    roles = sorted(role for role, pattern in _ROLES.items()
                   if label and pattern.search(_fold(label)))
    require(name not in MONEY or len(roles) < 2, f"Label names several roles: {'/'.join(roles)}")
    require(name not in MONEY or not roles or name in roles, f"Label names {'/'.join(roles)}, not {name}")
    return name, text, label, page, locator, span


def _field(name, cells, source_id, version, dates):
    read = [moment(c[1], dates) if name in DATES else deposit(c[1], c[2]) if name == "emd"
            else amount(c[1], c[2]) for c in cells]
    sources = tuple(Source(source_id, version, page, locator, label, text, span, r.rule)
                    for r, (_, text, label, page, locator, span) in zip(read, cells))
    settled = [r for r in read if r.state in SETTLED]
    doubts = [r for r in read if r.state == "unresolved"]
    if len({tuple(getattr(r, k) for k in _VALUE) for r in settled}) > 1:
        reading = Reading("unresolved", "conflict")
    else:
        reading = (doubts or settled or read)[0]
    return Field(name, **{k: getattr(reading, k) for k in _VALUE}, sources=sources)


def _after(a, b):
    """Whether resolved reading a falls after b: by instant when both have one, else by IST day."""
    return a.utc > b.utc if a.utc and b.utc else a.local[:10] > b.local[:10]


class Book:
    """Normalized fields per (source id, tender) and version, in recorded order.

    Each call validates its whole input before changing anything. A version binds its cells:
    sending them again writes nothing, and other cells under it are refused. A source profile is
    fixed once declared, since reading stored dates in another order would change what they say.
    """

    def __init__(self):
        self._profiles = {}  # source id -> declared numeric date order, or None
        self._versions = {}  # (source id, version) -> (tender, cells)
        self._history = {}   # (source id, tender) -> [(version, {name: Field})]
        self._writes = []

    @property
    def writes(self):
        """Every recorded change, in order."""
        return tuple(self._writes)

    def declare(self, profile):
        """Register a source profile: its id and the numeric date order it declares, if any."""
        _members(profile, "source_id", "dates")
        source, dates = _label(profile["source_id"], "source_id"), profile.get("dates")
        require(dates is None or dates in CONVENTIONS, "Unknown date convention")
        require(self._profiles.get(source, dates) == dates, "Conflicting profile for source")
        if source not in self._profiles:
            self._profiles[source] = dates
            self._writes.append(("profile", source, dates))

    def record(self, capture):
        """Normalize the cells of one captured version of a tender page."""
        _members(capture, "source_id version tender cells")
        source, version = _label(capture["source_id"], "source_id"), capture["version"]
        require(source in self._profiles, "Undeclared source")
        require(type(version) is str and re.fullmatch("[0-9a-f]{64}", version),
                "Expected the capture's SHA-256 as version")
        tender, items = _label(capture["tender"], "tender"), capture["cells"]
        require(isinstance(items, list) and len(items) <= MAX_CELLS, "Expected at most 256 cells")
        cells = tuple(sorted(set(map(_cell, items)), key=lambda c: (  # field, then place on the page
            FIELDS.index(c[0]), c[3] or 0, c[4] or "", c[5] or (-1, -1), c[1], c[2] or "")))
        receipt = dict(source_id=source, tender=tender, version=version, new=False)
        if (source, version) in self._versions:
            require(self._versions[source, version] == (tender, cells),
                    "Version reused for different content")
            return receipt
        dates = self._profiles[source]
        found = {name: _field(name, mine, source, version, dates) for name in FIELDS
                 if (mine := [c for c in cells if c[0] == name])}
        merged = {**self.current(source, tender), **found}
        start, close = merged.get("submission_start"), merged.get("closing")
        require(not (start and close and start.state == close.state == "resolved"
                     and _after(start, close)), "Submission start after closing")
        self._versions[source, version] = tender, cells
        self._history.setdefault((source, tender), []).append((version, found))
        self._writes.append(("version", source, tender, version))
        self._writes.extend(("field", source, tender, version, name, evidence.digest(asdict(field)))
                            for name, field in found.items())
        return dict(receipt, new=True)

    def current(self, source_id, tender):
        """Each field as the latest version that printed it reads, with that version's sources."""
        merged = {}
        for _, found in self._history.get((source_id, tender), ()):
            merged.update(found)
        return merged

    def history(self, source_id, tender, name):
        """Every recorded reading of one field, oldest first."""
        versions = self._history.get((source_id, tender), ())
        return tuple(found[name] for _, found in versions if name in found)

    def encode(self):
        """Canonical bytes of every profile and recorded field. Equal books give equal bytes."""
        return evidence.encode(dict(profiles=self._profiles, records=[
            dict(source_id=source, tender=tender, version=version,
                 fields={name: asdict(field) for name, field in found.items()})
            for (source, tender), versions in self._history.items() for version, found in versions]))


def site(current):
    """The values lib/catalogue.ts shows: Tender.issued and a Lot's deadline, timeZone,
    submissionStart, estimate and emd. Only resolved readings in rupees appear: a fee never stands
    in for an estimate, an exempt EMD is not a zero and an unresolved closing is no deadline. The
    caller cites submissionStartEvidence. Whole rupees are ints, other amounts exact Decimals."""
    def when(name):
        field = current.get(name)
        if field and field.state == "resolved" and _SITE.fullmatch(field.local):
            return field.local
    view = {}
    if when("published"):
        view["issued"] = when("published")[:10]
    if when("closing"):
        view.update(deadline=when("closing"), timeZone="IST")
    if when("submission_start"):
        view["submissionStart"] = when("submission_start")
    for name in ("estimate", "emd"):
        field = current.get(name)
        if field and field.state == "amount" and field.currency == "INR":
            view[name] = field.paise // 100 if field.paise % 100 == 0 else field.rupees
    return view
