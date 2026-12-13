"""Small controlled vocabulary for affirmative procurement clauses."""
import re
from unicodedata import normalize

from policy.model import require, text


PARENT = {
    "goods": None, "works": None, "services": None,
    "steel": "goods", "equipment": "goods", "it": "equipment",
    "transport": "equipment", "generator": "equipment", "pump": "equipment",
    "solar": "equipment", "installation": "works", "electrical": "works",
    "pump_installation": "installation", "construction": "works",
    "civil": "construction", "building": "civil", "road": "civil",
    "drainage": "civil", "culvert": "civil", "drilling": "civil",
    "water": "civil", "potable": "water", "sewer": "water",
    "consultancy": "services", "architectural_services": "consultancy",
}
SPLIT = ("potable", "sewer")
# The four operations in SITC are explained together, not four inferred roots.
SITC = ["supply", "installation", "testing", "commissioning"]


def path(label, version):
    require(text(label, "category") in PARENT and not (version == "T2" and label in SPLIT),
            "Unknown category for release")
    chain = []
    while label:
        chain.append(label)
        label = PARENT[label]
    return chain[::-1]


def key(value):
    return " ".join(normalize("NFC", value).casefold().split())


def publisher_code(field):
    if field.get("code"):
        if key(field["raw"]) == "civil construction":
            return "civil"
        return field["code"]
    if key(field["raw"]) == "general supply":
        return "goods"
    return None


# Rules are anchored at the subject of the procurement. A design engagement
# may describe a project that will be built later by somebody else.
_SERVICE = (
    (r"(?:architectural(?: (?:and|&) (?:engineering|structural))?"
     r"(?: design| consultancy| consulting| services?| assistance| consultants?| firms?)"
     r"|architects?|architectural(?:/engineering)?[- ]cum[- ]engineering"
     r"|architectural planning)", "architectural_services"),
    (r"(?:design (?:services?|consultancy)|consultancy|consultants?|consulting services?)",
     "consultancy"),
)
# A project's name can precede the service being purchased. Inspect the
# object of the order, excluding contextual phrases such as "under the
# supervision of ..." and "for a consultancy office".
_CONTEXT = re.compile(
    r"\s+(?:for|at|on|along|during|near|from|in|under|by|as per|with|subject to|according to|"
    r"supervised by|managed by|overseen by)\s+")
_PROFESSIONAL = re.compile(
    r"\b(?:supervision|supervisory|inspection|monitoring|project management|"
    r"quality assurance|technical audit|design services?|advisory services?|"
    r"architectural (?:design|planning|services?|consultancy|consultants?)|consultancy|consultants?|consulting)"
    r"(?:[ -](?:services?|consultancy|consultants?|consulting|contract|firm)){0,3}"
    r"(?=$|[,(:;]|\s+(?:[-–—(]|lot |phase |package |stage |zone |section ))")
_CONSULTANCY = re.compile(r"\b(?:consultancy|consultants?|consulting|design services?)\b")
_COORDINATED = re.compile(r"\s+(?:and|plus|&|including)\s+$")
# Only a complete service order may introduce a second construction
# obligation. A phrase introduced by "for" describes the design project.
_SERVICE_ORDER = re.compile(
    r"(?:architectural(?: (?:and|&) (?:engineering|structural))? "
    r"(?:services?|design(?: services?)?|planning(?: services?)?|consultancy(?: services?)?|"
    r"consulting services?)|design services?|consultancy(?: services?)?|consulting services?|"
    r"supervision services?|inspection services?)")
_JOIN = re.compile(r" (?:and|plus|&|including) ")
_OBJECTS = (
    (r"(?:steel|steel products?)", "steel"),
    (r"(?:diesel )?(?:generators?|generator sets?|dg sets?)", "generator"),
    (r"(?:solar (?:panels?|modules?)|photovoltaic panels?)", "solar"),
    (r"(?:pumps?|pump sets?|water pumps?)", "pump"),
    (r"(?:laptops?|computers?|desktops?|printers?|it equipment)", "it"),
    (r"(?:buses|bus|vehicles?|minibuses)", "transport"),
)
# Do not skip arbitrary intervening words to find a building keyword.
_BUILDING = (r"(?:(?:an?|the|one) )?(?:new )?"
             r"(?:(?:(?:primary|secondary|high) )?school |(?:(?:government|municipal) )?office |"
             r"(?:(?:district|general) )?hospital )?buildings?")
_WORKS = (
    (r"(?:roads?|highways?|roadways?)", "road"),
    (r"(?:storm ?water )?(?:drains?|drainage|drainage systems?)", "drainage"),
    (r"culverts?", "culvert"),
    (_BUILDING, "building"),
    (r"(?:potable|drinking) water", "potable"),
    (r"(?:sewers?|sewerage|wastewater)", "sewer"),
    (r"water", "water"),
    (r"(?:borewell |well )?drilling", "drilling"),
)
_BUY = r"(?:supply(?:[- ]only)?|purchase|procurement|requests?)(?: of)? "
_INSTALL = r"(?:install(?:ation)?|erection)(?: of)? "
_BUILD = r"(?:construction|construct|repair|repairs|renewal|renovation|improvement|widening)(?: of)? "
_WORK_SUFFIX = r"(?:works?|construction|repairs?|renewal|renovation|widening|improvement|maintenance)"
_EXCLUSIONS = re.compile(
    r"\b(?:not|no(?!\.?\s+[0-9])|without|except|excluding|excluded|exclude|excludes|cancelled|"
    r"canceled|withdrawn|deleted|optional|or|neither|nor|omitted|removed|out of scope|"
    r"by others|by another contractor|separate contract)\b")
_INTRO = re.compile(
    r"^(?:(?:tender|bids?|expression of interest|request for proposals?|rfp|eoi|"
    r"invitation|inviting bids?|engagement|appointment|selection|hiring|empanelment|"
    r"providing|provision|services|comprehensive|rendering|contracts?) (?:for |of |to )?){1,4}")
_ARTICLE = re.compile(r"^(?:the |an? |one )")


def _which(rules, subject):
    for pattern, code in rules:
        if re.match(pattern + r"\b", subject):
            return code
    return None


def _clause(value):
    """Return categories, a reason and any explicit abbreviation expansion."""
    if re.match(r"^sitc(?: of .+)?$", value):
        item = _which(_OBJECTS, re.sub(r"^sitc(?: of)? ?", "", value))
        return [item or "goods", "pump_installation" if item == "pump" else "installation"], "sitc", SITC[:]
    both = re.match(r"^supply (?:and|&) " + _INSTALL, value)
    if both:
        item = _which(_OBJECTS, value[both.end():])
        return [item or "goods", "pump_installation" if item == "pump" else "installation"], "supply_install", []
    install = re.match(_INSTALL, value)
    if install or re.match(r"^(?:water )?pumps? installation\b", value):
        subject = value[install.end():] if install else value
        return ["pump_installation" if _which(_OBJECTS, subject) == "pump" else "installation"], "install", []
    buy = re.match(_BUY, value)
    if buy:
        subject = value[buy.end():]
        item = _which(_OBJECTS, subject)
        return ([item], "goods_order", []) if item else ([], None, [])
    for pattern, item in _OBJECTS:
        if re.match(pattern + r" (?:supply|procurement|purchase)\b", value):
            return [item], "goods_order", []
    if re.match(r"^नाली निर्माण(?:\s|$)", value):
        return ["drainage"], "drain_hi", []
    if re.match(r"^(?:civil |building )?construction(?: works?)?$", value):
        return [{"civil": "civil", "building": "building"}.get(value.split()[0], "construction")], "construction", []
    build = re.match(_BUILD, value)
    subject = value[build.end():] if build else value
    codes = []
    collective = re.search(r" " + _WORK_SUFFIX + r"$", subject)
    for part in re.split(r"\s+(?:and|plus|&|with|including)\s+|,\s*", subject):
        for pattern, code in _WORKS:
            # Bare objects need an explicit operation or a coordinated list
            # introduced by one. A buyer such as Road Department is not work.
            match = re.match(pattern + r"\b", part)
            if not match:
                continue
            tail = part[match.end():]
            explicit = re.match(r" " + _WORK_SUFFIX + r"\b", tail)
            # Restrict the newly recognized building subjects. Materials,
            # plans or supervision following a project name are not works.
            if code == "building" and explicit and explicit.end() != len(tail):
                continue
            if explicit or (not tail and (build or codes or collective or code == "drilling")):
                if code not in codes:
                    codes.append(code)
                break
    return codes, "civil_scope" if codes else None, []


def _civil_order(work):
    """Require an entire operation and object before inferring civil work."""
    verb = re.match(_BUILD, work)
    for pattern, category in _WORKS:
        if ((verb and re.fullmatch(pattern, work[verb.end():]))
                or re.fullmatch(pattern + " " + _WORK_SUFFIX, work)):
            return category
    return None


def _direct_pair(value):
    """Recognize two complete, coordinated commitments in either order."""
    head = _CONTEXT.split(value, maxsplit=1)[0]
    # Two orders plus a possible internal conjunction (e.g. architectural
    # and engineering). Keep matching bounded even for long lists of words.
    for n, join in enumerate(_JOIN.finditer(head)):
        if n == 2:
            break
        left, right = head[:join.start()], head[join.end():]
        for service, work in ((left, right), (right, left)):
            if not _SERVICE_ORDER.fullmatch(service):
                continue
            category = _civil_order(work)
            if category:
                service_code = _which(_SERVICE, service) or "services"
                orders = [(service_code, "service_engagement", []), (category, "civil_scope", [])]
                return orders if service == left else orders[::-1]
    return []


def _professional_scope(value):
    subject = _CONTEXT.split(value, maxsplit=1)[0].strip(" ,:().-")
    professional = _PROFESSIONAL.search(subject)
    if not professional and " of " in subject:
        # The service may also lead, as in "supervision of road construction".
        subject = subject.partition(" of ")[0]
        professional = _PROFESSIONAL.search(subject)
    if not professional:
        return []

    # "Road construction supervision" procures oversight. A separate
    # affirmative order in "road construction plus supervision services"
    # also supports work, while coordinated project names alone do not.
    prefix = subject[:professional.start()]
    conjunction = _COORDINATED.search(prefix)
    obligations = []
    if conjunction:
        prior = prefix[:conjunction.start()]
        if not _PROFESSIONAL.search(prior):
            codes, rule, expansion = _clause(prior)
            obligations = [(code, rule, expansion) for code in codes]
    if re.search(r"\barchitectural\b", subject):
        service = "architectural_services"
    elif _CONSULTANCY.search(subject):
        service = "consultancy"
    else:
        service = "services"
    obligations.append((service, "professional_scope", []))
    return obligations


def _orders(value):
    # "Procurement of" introduces a scope but also serves as the purchase
    # verb for bare commodities. Keep that verb for the goods matcher.
    subject = value.removeprefix("procurement of ")
    pair = _direct_pair(subject)
    if pair:
        return pair
    # A service engagement dominates its descriptive project context.
    service = _which(_SERVICE, subject)
    if service == "consultancy" and re.search(
            r"\barchitectural(?: (?:and|&) (?:engineering|structural))?"
            r" (?:design|planning|consultancy|services?)\b", value):
        service = "architectural_services"
    if service:
        return [(service, "service_engagement", [])]

    if subject != value:
        category = _civil_order(_CONTEXT.split(subject, maxsplit=1)[0])
        if category:
            return [(category, "civil_scope", [])]
    obligations = _professional_scope(subject)
    if not obligations:
        codes, rule, expansion = _clause(value)
        if not codes:
            # "Construction of buildings under consultant supervision" still
            # orders construction. Evaluate that explicit verb and subject.
            subject = _CONTEXT.split(value, maxsplit=1)[0]
            if subject != value:
                codes, rule, expansion = _clause(subject)
        obligations = [(code, rule, expansion) for code in codes]
    return obligations


def read_scope(raw, version):
    """Analyze a single, bounded source field without consulting issuer data."""
    value = key(raw).strip(" .")
    if not value or _EXCLUSIONS.search(value):
        return [], "uncertain_scope"
    obligations = _orders(_ARTICLE.sub("", _INTRO.sub("", value)))
    if not obligations:
        return [], "unknown_scope"
    return [("water" if version == "T2" and code in SPLIT else code, rule, expansion)
            for code, rule, expansion in obligations], None
