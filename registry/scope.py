"""A dated projection of named checks, with explicit exclusions and unknowns."""
from collections import defaultdict
from copy import deepcopy
from urllib.parse import urlsplit

from policy.model import fields, require
from .measure import measure, overlaps
from .model import EVENTS, bounded, items, key, label, validate_frame, validate_source


def _row(version, source, definition):
    validate_source(version, source)
    row = {k: source[k] for k in ("id", "family", "route", "state", "district", "level", "channel",
                                  "buyers", "since", "until", "proposed_on")}
    row.update(owned=source["owner"] is not None, monitored_events=[], event_gaps=sorted(EVENTS),
               file_capabilities={}, verified_on=None, evidence_sha256=None, measurement=None,
               status={"candidate": "unverified", "offline": "offline_only",
                       "excluded": "excluded"}.get(source["channel"]))
    if row["status"]:
        return row, {}
    audit = source["audit"]
    summary, units = measure(version, source, definition)
    row.update(verified_on=audit["reviewed_on"], evidence_sha256=audit["scope_sha256"])
    if not row["owned"]:
        row.update(status="unowned", measurement=summary)
        return row, {}
    row["status"] = "monitored" if summary["monitored_events"] else "unmeasured"
    row.update(file_capabilities=source["roles"], measurement=summary)
    for field in ("monitored_events", "event_gaps"):
        row[field] = summary.pop(field)
    return row, units


def _authorities(sources, matrix):
    """Resolve only reviewed identities. Keep each unresolved route label separate."""
    identity, by_scope = {}, {}
    for source in sources:
        for binding in source.get("authorities", []):
            identifier = binding["id"]
            details = {k: binding[k] for k in ("buyer", "state", "district")}
            require(identity.setdefault(identifier, details) == details,
                    "Conflicting authority label or location")
            by_scope[source["id"], binding["buyer"]] = identifier
    known, unknown, crosswalk_scope = {}, [], {}
    for row in matrix:
        row["authorities"] = []
        for buyer in row["buyers"]:
            identifier = by_scope.get((row["id"], buyer))
            details = identity[identifier] if identifier else dict(buyer=buyer, state=None, district=None)
            authority = dict(details, authority_id=identifier)
            row["authorities"].append(authority)
            # An explicit tender crosswalk can identify one notice even when
            # there is no legal authority ID. It cannot establish that ID.
            crosswalk_scope[row["id"], buyer] = ((identifier,) if identifier else
                                                (buyer, row["state"], row["district"]))
            if row["channel"] != "licensed" or row["status"] != "monitored":
                continue
            scope = dict(source_id=row["id"], state=row["state"], district=row["district"])
            if identifier:
                group = known.setdefault(identifier, dict(authority, publishers=[]))
                group["publishers"].append(scope)
            else:
                unknown.append(dict(authority, publishers=[scope]))
    groups = [known[identifier] for identifier in sorted(known)] + unknown
    count = len(known) if known and not unknown else None
    return crosswalk_scope, groups, count


def _day_totals(matrix):
    keys = ("selected", "checked", "missed", "uncertain")
    totals = dict.fromkeys(keys, 0)
    for row in matrix:
        if row["measurement"] is not None:
            days = row["measurement"]["source_days"]
            for field in keys:
                totals[field] += len(days[field])
    require(totals["selected"] == totals["checked"] + totals["missed"] + totals["uncertain"],
            "Inconsistent source-day totals")
    return totals


def _claims(claims, matrix):
    by_id = {row["id"]: row for row in matrix}
    result = []
    for claim in items(claims, 512):
        fields(claim, "source_id buyer event scope channel")
        row = by_id.get(key(claim["source_id"]))
        require(label(claim["buyer"]) and claim["event"] in EVENTS
                and claim["scope"] in ("route", "district", "statewide", "national")
                and claim["channel"] in ("direct", "licensed"), "Invalid claim")
        reasons = []
        if row is None or row["status"] != "monitored":
            reasons.append("unmeasured_source")
        if not row or claim["event"] not in row["monitored_events"]:
            reasons.append("event_not_monitored")
        if not row or claim["buyer"] not in row["buyers"]:
            reasons.append("buyer_outside_scope")
        if not row or claim["channel"] != row["channel"]:
            reasons.append("channel_mismatch")
        if claim["scope"] != "route":
            reasons.append("broader_than_sample")
        dates = [] if reasons else row["measurement"]["event_days"][claim["event"]]
        result.append(dict(request=claim, supported=not reasons, reasons=reasons, checked_days=dates))
    return result


def _monthly(matrix):
    months = defaultdict(lambda: dict(proposed=[], verified_effective=[], monitored=[]))
    for row in matrix:
        months[row["proposed_on"][:7]]["proposed"].append(row["id"])
        if row["verified_on"] and row["owned"]:
            months[row["since"][:7]]["verified_effective"].append(row["id"])
        if row["status"] == "monitored":
            first = row["measurement"]["source_days"]["checked"][0]
            months[first[:7]]["monitored"].append(row["id"])
    return dict(sorted(months.items()))


def _regions(matrix):
    districts = defaultdict(list)
    for row in matrix:
        districts[row["state"], row["district"] or ""].append(row)
    result = []
    for (state, district), group in sorted(districts.items()):
        gaps = [r["id"] for r in group if r["status"] != "monitored"]
        local = [r["id"] for r in group if r["level"] == "municipal"]
        caveat = "Only the named routes and checked dates are measured. Other publishers are unmeasured."
        if gaps:
            caveat += " Excluded from monitored routes are " + ", ".join(gaps) + "."
        result.append(dict(state=state, district=district or None, excluded=gaps, municipal_sources=local,
                           municipal_rate=None, caveat=caveat))
    return result


def _audit(version):
    definition = validate_frame(version)
    matrix, observed = [], {}
    identifiers, routes = set(), set()
    for source in items(version["sources"], 512):
        row, units = _row(version, source, definition)
        identifier = row["id"]
        require(identifier not in identifiers, "Duplicate instance")
        identifiers.add(identifier)
        if row["route"]:
            route = row["route"]
            if not urlsplit(route).path:
                route += "/"
            require(route not in routes, "Duplicate route")
            routes.add(route)
        matrix.append(row)
        if row["status"] == "monitored":
            observed[identifier] = units
    matrix.sort(key=lambda row: row["id"])
    crosswalk_scope, licensed_groups, licensed_count = _authorities(version["sources"], matrix)
    monitored = [r for r in matrix if r["status"] == "monitored"]
    licensed = [r for r in monitored if r["channel"] == "licensed"]
    selected = [r["id"] for r in matrix if r["measurement"] and r["measurement"]["source_days"]["selected"]]
    return dict(edition=version["edition"], tenant=version["tenant"], effective_on=version["effective_on"],
                observation_window=version["window"], frame=version["frame"],
                definition=definition, definition_history=version["definitions"],
                eligibility=dict(notices="Approved public works notices for the listed buyers only.",
                                 amendments="Approved public deadline, value or scope changes only.",
                                 other_events="Approved public awards and cancellations on checked days.",
                                 files="Distinct open attachments by role. Gated, restricted and unknown "
                                       "attachments are counted separately.",
                                 units="Distinct buyer and tender within a route, plus package when specified.",
                                 denominator="All selected source-days count, including downtime. "
                                             "Checks without an owner remain uncertain."),
                trend_rebased=False, matrix=matrix, monthly_review=_monthly(matrix),
                direct_routes=[r["id"] for r in monitored if r["channel"] == "direct"],
                licensed_routes=[r["id"] for r in licensed],
                licensed_authorities=licensed_groups, licensed_authority_count=licensed_count,
                source_day_totals=_day_totals(matrix),
                selected_routes=selected, monitored_routes=len(monitored),
                exclusions=[dict(id=r["id"], reason=r["status"]) for r in matrix if r["status"] != "monitored"],
                overlaps=overlaps(observed, crosswalk_scope), claims=_claims(version["claims"], matrix),
                regions=_regions(matrix))


def publish_scope(version):
    """Return a new JSON-ready offline statement. No authorization is conveyed."""
    digest = bounded(version)
    require(type(version) is dict, "Expected one scope edition")
    if version.get("kind") == "inventory":
        from .inventory import inventory
        statement = inventory(version)
    else:
        statement = _audit(version)
    statement.update(schema=2, kind=version["kind"], input_sha256=digest, offline=True,
                     publication_allowed=False, fetch_allowed=False, live=False,
                     population=dict(national_sources=None, national_rate=None, rural_sources=None,
                                     rural_rate=None, municipal_sources=None, municipal_rate=None),
                     warnings=["The sample excludes the unsampled long tail of publishers.",
                               "Municipal coverage is unknown, even where a state portal was checked.",
                               "A directory entry, a listing check and a notice recall audit are separate facts.",
                               "Publisher identity, review authority and access rights need independent verification."])
    return deepcopy(statement)
