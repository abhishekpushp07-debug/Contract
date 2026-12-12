"""Turn reviewed, scoped conflict panels into replayable observations."""
from hashlib import sha256
import json

from amendment.extract import LABELS
from conflicts import resolve
from identity.model import encode, key, MAX_INPUT
from lots import scope as invitation_scope
from lots.model import bounded, code
from network.rules import identifier
from policy.model import fields, require


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def scope(panel, lot):
    """Obtain the exact watch key from the founding invitation."""
    delivery = panel["invitation"]["delivery"]
    base = invitation_scope(delivery)
    return dict(tenant=delivery["profile"]["tenant"], lot=code(lot),
                **{k: base[k] for k in ("source_key", "selector", "tender_id")})


def stream(scope):
    fields(scope, "source_key tenant selector tender_id lot")
    for name in ("source_key", "tenant", "selector", "tender_id"):
        identifier(scope[name])
    code(scope["lot"])
    return key("stream", scope)


def watch_id(watcher, channel):
    identifier(watcher)
    require(channel in ("email", "inbox", "push"), "Unrecognized channel")
    return watcher, channel


def _watches(watches, target):
    matched = set()
    for watch in bounded(watches, "watches", 128):
        fields(watch, "scope watcher channel")
        owner = watch_id(watch["watcher"], watch["channel"])
        stream(watch["scope"])
        if watch["scope"] == target:
            matched.add(owner)
    return [dict(watcher=w, channel=c) for w, c in sorted(matched)]


def _chain(panel, orders):
    # Retain the founding register and the ordered evidence for this lot.
    return digest([panel["invitation"], orders, panel.get("timezone")])


def prepare(request):
    raw = encode(request).encode()
    require(len(raw) <= MAX_INPUT, "Publication too large")
    item = json.loads(raw)
    fields(item, "id scope prior kind mode panel watches", "corrects parser")
    identifier(item["id"])
    target = item["scope"]
    stream(target)
    require(type(item["prior"]) is int and 0 <= item["prior"] < 256, "Invalid prior")
    kind = item["kind"]
    require(kind in ("notice", "amendment", "official_correction", "platform_correction")
            and item["mode"] in ("current", "backfill"), "Unknown publication mode")
    require((kind == "notice") == (item["prior"] == 0), "Supply a founding notice first")
    require(kind.endswith("_correction") == ("corrects" in item), "Missing correction binding")
    if "corrects" in item:
        identifier(item["corrects"])
    require((kind == "platform_correction") == ("parser" in item), "Missing parser binding")
    if "parser" in item:
        identifier(item["parser"])

    panel = item.pop("panel")
    require(isinstance(panel, dict) and panel.get("policy") == "v2", "Use current resolution policy")
    report = resolve(panel)
    local = target["lot"]
    lot = report["lots"].get(local)
    require(lot and target == dict(tenant=report["issuer"]["tenant"], lot=local,
            **{k: report["scope"][k] for k in ("source_key", "selector", "tender_id")}),
            "Wrong source or lot")
    facts, citations = {}, {}
    for name, result in lot["fields"].items():
        require(result["state"] == "resolved" and not result["warnings"], "Review disputed fields")
        primary = result["primary"]
        require(primary["source"] == target["source_key"], "Review secondary claims separately")
        chosen, = [v for v in result["comparison"] if v["id"] == primary["id"]]
        citations[name] = chosen
        facts[name] = result["value"]
    require(facts and lot["issuer_schedule"]["deadline"] == facts.get("deadline"),
            "No resolved register facts")
    base, = panel["invitation"]["events"]
    require(all(row["processed_at"] <= panel["known_at"] for row in panel["orders"]),
            "Unavailable amendment")
    # C037 has checked the complete register. Scope the predecessor chain
    # using all its signed comparisons, including superseded values. The
    # current winners alone would lose an earlier edit to the same field.
    signed = {row["id"] for result in lot["fields"].values() for row in result["comparison"]
              if row["role"] == "signed_amendment"}
    orders = [order for order in panel["orders"] if order["id"] in signed]
    if kind == "amendment":
        require(orders, "Missing change for selected lot")
    else:
        require(not orders, "Supply a register without changes to this lot")
    source = orders[-1]["id"] if orders else base["id"]
    current = [v for v in citations.values() if v["id"] == source]
    require(current, "Missing change for selected lot")
    evidence = current[0]
    require(evidence["effective_on"] <= panel["as_of"][:10], "Future notice")
    if "boq" in citations:
        doc = citations["boq"]
        version = (doc["raw"].split(" | ")[4] if "raw" in doc else doc["extra"]["current_boq"])
        facts["boq"] = dict(version=version, url=doc["value"], access="official_link_only")
    warnings = [w for w in report["register_warnings"] if w.get("lot", local) == local]
    # Preserve only the selected lot's evidence and reviewed facts. The caller
    # retains the complete register and competing claims for independent review.
    matches = _watches(item.pop("watches"), target)
    item.setdefault("parser", panel["invitation"]["delivery"]["observation"]["parser_version"])
    prepared = dict(
        item, request_sha256=sha256(raw).hexdigest(), panel_sha256=digest(panel),
        chain=_chain(panel, orders), parent_chain=_chain(panel, orders[:-1]) if orders else None,
        identity=report["identity"], reference=report["scope"]["reference"],
        source_event=source, facts=facts, citations=citations, matches=matches,
        warnings=warnings, effective_on=evidence["effective_on"],
        first_seen=evidence["receipt"]["observed_at"], processed_at=evidence["processed_at"],
        known_at=report["known_at"], as_of=report["as_of"],
        zone=panel.get("timezone"), schedule=lot["issuer_schedule"],
        alert=lot["fields"].get("deadline", {}).get("definitive_alert_eligible"))
    require(len(encode(prepared).encode()) <= 128 * 1024, "Selected evidence too large")
    return prepared


def _cosmetic(name, old, new):
    if name not in ("specification", "eligibility") or old is None:
        return False

    def display(s):
        return " ".join(s.split()).removesuffix(".")

    return display(old) == display(new)


def describe(material):
    parts = []
    for name, pair in material.items():
        label = LABELS.get(name, name.capitalize())
        if name in ("deadline", "opening", "estimate", "emd"):
            before = " from " + pair["before"] if pair["before"] else ""
            parts.append(f'{label} changed{before} to {pair["after"]}.')
        else:
            parts.append(f"{label} changed.")
    return " ".join(parts)


def project(item, last):
    """Fold one observation. Also used to reproject from an empty history."""
    prior = last["revision"] if last else 0
    require(item["prior"] == prior, "Stale prior revision")
    kind, event = item["kind"], item["source_event"]
    corrected = None
    if last:
        require(item["scope"] == last["scope"] and item["reference"] == last["reference"]
                and item["identity"] == last["identity"] and item["zone"] == last["zone"],
                "Changed issuer, identity or clock")
        require(item["known_at"] >= last["known_at"] and item["effective_on"] >= last["effective_on"],
                "Reversed revision clocks")
        require(item["facts"].keys() == last["facts"].keys(), "Changed register coverage")
        if kind == "amendment":
            require(item["parent_chain"] == last["chain"], "Detached amendment")
        else:
            require(last["kind"] != "amendment" and item["corrects"] == last["id"],
                    "Detached correction")
            old = next(iter(last["citations"].values()))
            new = next(iter(item["citations"].values()))
            if kind == "platform_correction":
                require(old["receipt"] == new["receipt"] and event == last["source_event"]
                        and item["effective_on"] == last["effective_on"]
                        and item["parser"] != last["parser"], "Parser correction changed source")
            else:
                require(old["receipt"]["sha256"] != new["receipt"]["sha256"]
                        and event != last["source_event"], "Missing replacement notice")
            corrected = last["event_id"]

    material, cosmetic = {}, {}
    for field, after in sorted(item["facts"].items()):
        before = last["facts"][field] if last else None
        if before != after:
            require(item["citations"][field]["id"] == event, "Mixed change events")
            group = cosmetic if _cosmetic(field, before, after) else material
            group[field] = dict(before=before, after=after)
    require(material or cosmetic, "No new facts")
    reason = None
    if item["mode"] == "backfill":
        reason = "silent_backfill"
    elif not material:
        reason = "cosmetic_only"
    elif "deadline" in material and not item["alert"]:
        reason = "deadline_ineligible"
    return dict(item, revision=prior + 1, predecessor=last["event_id"] if last else None,
                event_id=key("event", item["scope"], prior + 1, item["id"], item["chain"]),
                material=material, cosmetic=cosmetic, summary=describe(material),
                correction_of=corrected, attribution="platform" if kind == "platform_correction" else
                "official_correction" if kind == "official_correction" else "issuer",
                suppressed=reason, eligible=item["matches"] if reason is None else [])
