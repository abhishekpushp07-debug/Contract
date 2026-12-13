"""Independent expected facts and deliberate defects for the offline examples."""
from copy import deepcopy
from hashlib import sha256
import json

from .classify import classify_work
from .fixtures import fixture


_CURRENT = "tenders.0.current."
_FIRST = _CURRENT + "assignments.0."
_SECOND = _CURRENT + "assignments.1."
_SUPPORT = _FIRST + "support.0."
_EXPECTED = {
    1: {_CURRENT + "roots": ["goods"], "tenders.1.current.roots": ["works"],
        "tenders.2.current.roots": ["services"], _SUPPORT + "role": "title"},
    2: {"tenders.1.current.assignments": [], _CURRENT + "primary": "civil",
        _SUPPORT + "rule": "local_alias", _CURRENT + "alias.label": "Civil Miscellaneous"},
    3: {_CURRENT + "categories": ["civil", "construction", "drainage", "road", "works"],
        _FIRST + "category": "road", _SECOND + "category": "drainage"},
    4: {_FIRST + "path": ["goods", "equipment", "generator"], _CURRENT + "roots": ["goods"]},
    5: {_FIRST + "path": ["services", "consultancy", "architectural_services"],
        _CURRENT + "roots": ["services"], _SUPPORT + "rule": "service_engagement"},
    6: {_CURRENT + "roots": ["goods", "works"], _CURRENT + "mixed": True,
        _FIRST + "category": "solar", _SECOND + "category": "installation",
        _SUPPORT + "excerpt": "Supply and install solar panels",
        _SECOND + "support.0.excerpt": "Supply and install solar panels"},
    7: {_CURRENT + "publisher_label.raw": "Services", _CURRENT + "publisher_code": "services",
        _CURRENT + "primary": "consultancy"},
    8: {_CURRENT + "roots": ["goods", "works"], _SUPPORT + "role": "schedule",
        _SUPPORT + "expansion": ["supply", "installation", "testing", "commissioning"],
        _SECOND + "support.0.rule": "sitc"},
    9: {_FIRST + "path": ["goods", "equipment", "it"], _SUPPORT + "excerpt": "Laptop purchase",
        "tenders.0.detail.fields.organization.raw": "Road Department"},
    10: {_FIRST + "support.0.excerpt": "नाली निर्माण", _FIRST + "support.1.excerpt": "Drain construction",
         _FIRST + "category": "drainage", _FIRST + "support.0.rule": "drain_hi"},
    11: {_CURRENT + "publisher_label.raw": "General Supply", _CURRENT + "primary": "it",
         "tenders.0.detail.fields.category.raw": "General Supply"},
    12: {_CURRENT + "primary": "road", _FIRST + "role": "primary", _SUPPORT + "role": "principal",
         _SECOND + "category": "drainage", _SECOND + "role": "secondary"},
    13: {_CURRENT + "categories": ["civil", "construction", "culvert", "road", "works"],
         _CURRENT + "primary": "road", _SECOND + "role": "secondary", _SECOND + "category": "culvert",
         _SECOND + "support.0.role": "schedule"},
    14: {_SUPPORT + "role": "item", _SUPPORT + "excerpt": "Pump supply", _SUPPORT + "page": 9,
         _SUPPORT + "evidence.cell.row": 4, _FIRST + "category": "pump"},
    15: {_FIRST + "path": ["goods", "equipment", "transport"], _SUPPORT + "role": "title",
         "tenders.0.detail.fields.organization.raw": "Education Department"},
    16: {"query.total": 1, _CURRENT + "searchable": True, _CURRENT + "status": "unclassified",
         _CURRENT + "assignments": [], "query.matches.0.official_id": "B-07"},
    17: {"tenders.0.t2.version": "T2", "tenders.0.t2.primary": "water", _CURRENT + "version": "T3",
         _CURRENT + "primary": "sewer"},
    18: {_CURRENT + "primary": "water", "tenders.1.current.primary": "potable",
         "tenders.2.current.primary": "sewer", "tenders.0.t2.primary": "water",
         "tenders.1.t2.primary": "water", "tenders.2.t2.primary": "water",
         "hierarchy_change.split": dict(parent="water", children=["potable", "sewer"],
                                        status="reviewed", citation="Revision minutes 3.2", bulk_relabel=False)},
    19: {_CURRENT + "proposals.0.production": False, _CURRENT + "proposals.0.status": "pending_review",
         _CURRENT + "proposals.0.raw": "QXFR", _CURRENT + "assignments": []},
    20: {"metrics.scope": "reviewed_sample", "metrics.size": 20, "metrics.by_category.0":
         dict(category="goods", predicted=20, positives=18, correct=18, precision=0.9, recall=1.0)},
    21: {"metrics.by_category.2": dict(category="drilling", predicted=2, positives=4,
                                       correct=2, precision=1.0, recall=0.5),
         "metrics.size": 4, "metrics.scope": "reviewed_sample"},
    22: {_CURRENT + "roots": ["goods", "works"], "tenders.0.previous.assignment.roots": ["goods"],
         "tenders.0.scope_change": dict(added=["pump_installation"], removed=[]),
         _SECOND + "support.0.role": "amendment", _SECOND + "category": "pump_installation"},
    23: {_SECOND + "support.0.role": "schedule", _SECOND + "support.0.excerpt": "Drain construction",
         _SECOND + "category": "drainage", _SECOND + "role": "secondary", _SUPPORT + "role": "title",
         _FIRST + "category": "road", _SUPPORT + "excerpt": "Road repair"},
    24: {"query.total": 1, "query.facets": dict(road=1, drainage=1, civil=1, works=1, construction=1),
         "query.matches.0.official_id": "B-07"},
    25: {"query.total": 1, "query.matches.0.official_id": "R-0", "query.require_all": ["road", "drainage"],
         "tenders.1.current.primary": "road", "tenders.2.current.primary": "drainage"},
    26: {"tenders.0.detail.fields.category.raw": "Plant class E", _CURRENT + "publisher_code": None,
         _CURRENT + "assignments": [], _CURRENT + "alias.revoked_by": "Correction 9",
         "reindex.0.ref.official_id": "B-07", "reindex.0.removed": "electrical",
         "reindex.0.source_label": "Plant class E", "tenders.1.current.publisher_label.raw": "Goods"},
}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()


def _get(value, path):
    for token in path.split("."):
        value = value[int(token) if token.isdigit() else token]
    return value


def verify(n, report):
    facts = {**_EXPECTED[n], "scope": "supplied_evidence_only", "fetch_allowed": False,
             "publication_allowed": False}
    for name, expected in facts.items():
        try:
            actual = _get(report, name)
        except (KeyError, IndexError, TypeError) as error:
            raise AssertionError("Missing " + name) from error
        if _encode(actual) != _encode(expected):
            raise AssertionError("Incorrect " + name)
    for row in report["tenders"]:
        current, detail = row["current"], row["detail"]
        if current["publisher_label"] != detail["fields"].get("category"):
            raise AssertionError("Publisher label mismatch")
        originals = [detail["fields"]["title"], *detail["unmapped"]]
        if current["publisher_label"]:
            originals.append(current["publisher_label"])
        for label in current["assignments"]:
            if not label["support"]:
                raise AssertionError("Missing support")
            for reason in label["support"]:
                if not any((reason["evidence"], reason["excerpt"], reason["label"]) ==
                           (raw["evidence"], raw["raw"], raw["label"]) for raw in originals):
                    raise AssertionError("Detached evidence")
    return deepcopy(facts)


def _replace(label, chain):
    label.update(path=chain, category=chain[-1])


def corrupt(n, report):
    """Inject the named defect in a copy. Check the specific failed fact."""
    changed = deepcopy(report)
    tenders, query = changed["tenders"], changed["query"]
    first = tenders[0]
    now = first["current"]
    labels = now["assignments"]
    if n == 1:
        now["roots"] = ["works"]
        labels[0]["support"][0]["role"] = "buyer"
        action = "Use the road buyer to assign works to steel supply"
    elif n == 2:
        tenders[1]["current"] = deepcopy(now)
        action = "Apply the same civil class to every tenant"
    elif n == 3:
        now["categories"] = ["construction", "works"]
        labels.pop()
        _replace(labels[0], ["works", "construction"])
        action = "Reduce civil children to generic construction"
    elif n == 4:
        _replace(labels[0], ["works", "construction", "civil"])
        action = "Call the generator order civil works"
    elif n == 5:
        _replace(labels[0], ["works", "construction", "civil", "building"])
        action = "Classify design as building construction"
    elif n == 6:
        now.update(roots=["services"], mixed=False, assignments=[])
        action = "Return one unsupported services root"
    elif n == 7:
        now["publisher_label"]["raw"] = "consultancy"
        action = "Overwrite the explicit services label with a generated category"
    elif n == 8:
        now.update(roots=["supply", "installation", "testing", "commissioning"],
                   assignments=[dict(category=x, support=[]) for x in
                                ("supply", "installation", "testing", "commissioning")])
        action = "Emit four unexplained categories for SITC"
    elif n == 9:
        _replace(labels[0], ["works", "construction", "civil", "road"])
        action = "Return highway work based on the department"
    elif n == 10:
        labels[0]["support"].pop(0)
        action = "Match only English and lose the Hindi drainage clause"
    elif n == 11:
        now.update(publisher_label=None, publisher_code=None)
        return changed, "Keep only the derived IT label", "Missing " + _CURRENT + "publisher_label.raw"
    elif n == 12:
        now["primary"] = "drainage"
        labels[0]["role"], labels[1]["role"] = "secondary", "primary"
        action = "Promote secondary drainage above principal road renewal"
    elif n == 13:
        labels.pop()
        now["categories"].remove("culvert")
        action = "Return an exclusive road label"
    elif n == 14:
        buyer = first["detail"]["fields"]["organization"]
        labels[0]["support"] = [dict(role="buyer", excerpt=buyer["raw"], evidence=buyer["evidence"])]
        action = "Cite buyer instead of page nine"
    elif n == 15:
        _replace(labels[0], ["services", "education"])
        action = "Return education services for buses"
    elif n == 16:
        now["searchable"] = False
        query.update(total=0, matches=[])
        action = "Exclude the unclassified tender"
    elif n == 17:
        first["t2"] = deepcopy(now)
        action = "Overwrite the T2 assignment retroactively"
    elif n == 18:
        for row in tenders:
            row["current"]["primary"] = "potable"
        action = "Relabel every former water record potable"
    elif n == 19:
        now["proposals"][0].update(production=True, status="active")
        action = "Promote an unknown acronym immediately"
    elif n == 20:
        changed["metrics"].update(scope="national", by_category=[dict(category="goods", recall=0.9)])
        action = "Present sample precision as national recall"
    elif n == 21:
        changed["metrics"].update(by_category=[], aggregate_recall=0.5)
        action = "Supply only an aggregate, hiding drilling recall"
    elif n == 22:
        first["current"] = deepcopy(first["previous"]["assignment"])
        action = "Retain stale labels after the pump amendment"
    elif n == 23:
        labels[1]["support"].clear()
        return changed, "Show a drainage label without a source reason", "Missing " + _SECOND + "support.0.role"
    elif n == 24:
        query["matches"] *= 2
        query["total"] = 2
        action = "Count the tender twice in total results"
    elif n == 25:
        query.update(matches=[row["ref"] for row in tenders], total=3)
        action = "Accept either category by default"
    elif n == 26:
        del first["detail"]["fields"]["category"]
        now["publisher_label"] = None
        return changed, "Delete the source label on revocation", "Missing tenders.0.detail.fields.category.raw"
    else:
        raise ValueError("Unknown case")
    reason = "Missing " if n == 21 else "Incorrect "
    target = {
        1: _CURRENT + "roots", 2: "tenders.1.current.assignments", 3: _CURRENT + "categories",
        4: _FIRST + "path", 5: _FIRST + "path", 6: _CURRENT + "roots", 7: _CURRENT + "publisher_label.raw",
        8: _CURRENT + "roots", 9: _FIRST + "path", 10: _SUPPORT + "excerpt", 12: _CURRENT + "primary",
        13: _CURRENT + "categories", 14: _SUPPORT + "role", 15: _FIRST + "path", 16: "query.total",
        17: "tenders.0.t2.version", 18: _CURRENT + "primary", 19: _CURRENT + "proposals.0.production",
        20: "metrics.scope", 21: "metrics.by_category.2", 22: _CURRENT + "roots",
        24: "query.total", 25: "query.total",
    }
    return changed, action, reason + target[n]


def prove(n):
    panel = fixture(n)
    data = _encode(panel)
    result = classify_work(panel)
    expected = verify(n, result)
    baseline = _encode(result)
    repeated = classify_work(json.loads(data))
    verify(n, repeated)
    if baseline != _encode(repeated):
        raise AssertionError("Replay differs")
    damaged, action, reason = corrupt(n, result)
    if baseline != _encode(result) or data != _encode(panel):
        raise AssertionError("Modified baseline")
    try:
        verify(n, damaged)
    except AssertionError as error:
        if str(error) != reason:
            raise
        return dict(case=f"P073.{n:02}", pocket=f"C073.{n - (n > 12):02}",
                    kind="synthetic", fixture=panel, expected=expected, decision=result,
                    input_sha256=sha256(data).hexdigest(), mutation_detected=f"{action} ({reason})",
                    replay="pass", result="pass")
    raise AssertionError("Undetected mutation")
