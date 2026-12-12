"""Bind a single approved supplier stream to dated internal permissions."""
from policy.model import fields, require, rows, text
from rights import evaluate
from rights.schema import canonical_origin
from sources import onboarding
from validators.metadata import utc


SCOPE = "buyer source_id tenant selector"
STREAM = "source_key product contract"
ISSUER = "official_source issuer_tenant"


def label(value, name, limit=128):
    require(len(text(value, name)) <= limit and value.isprintable() and "://" not in value,
            "Expected plain text")
    return value


def bounded(value, minimum, maximum):
    require(type(value) is int and minimum <= value <= maximum, "Invalid counter")
    return value


def bind(panel):
    fields(panel, "agreement identity snapshots as_of first_sequence deliveries", "sample")
    utc(panel["as_of"])
    bounded(panel["first_sequence"], 1, 10**9)
    deliveries = rows(panel["deliveries"], "deliveries")
    bounded(len(deliveries), 1, 16)
    snapshots = rows(panel["snapshots"], "snapshots")
    require(len(snapshots) <= 16 and all(isinstance(s, dict)
            and len(rows(s.get("rules"), "rules")) <= 32 for s in snapshots),
            "Too many terms or rules")
    agreement = panel["agreement"]
    fields(agreement, f"{SCOPE} {STREAM} {ISSUER} url issuer_origin coverage cadence clock schemas")
    for name in (SCOPE + " " + STREAM + " " + ISSUER + " coverage").split():
        label(agreement[name], name)
    require(agreement["cadence"] in ("nightly", "weekly")
            and agreement["clock"] in ("source_visibility", "batch_observation"),
            "Undeclared delivery or freshness basis")
    require(agreement["schemas"] in (["v1"], ["v2"], ["v1", "v2"]), "Unsupported contract")
    canonical_origin(agreement["url"])
    require(len(agreement["url"]) <= 2048, "Supplier URL too long")
    require(canonical_origin(agreement["issuer_origin"]) == agreement["issuer_origin"],
            "Expected exact issuer origin")
    fields(panel["identity"], "candidates links")
    for name in ("candidates", "links"):
        bounded(len(rows(panel["identity"][name], name)), 1, 16)
    matches = [p for p in onboarding.evaluate(panel["identity"])["profiles"]
               if all(p[k] == agreement[k] for k in (SCOPE + " source_key url").split())]
    require(len(matches) == 1, "Supplier tenant not verified")
    evidence = matches[0]["evidence"]
    latest = None
    for item in deliveries:
        fields(item, f"{STREAM} sequence schema filename format encoding observed_at received_at "
                     "sha256 body_b64 count")
        require(all(item[k] == agreement[k] for k in STREAM.split()), "Wrong supplier stream")
        bounded(item["sequence"], 1, 10**9)
        bounded(item["count"], 0, 10**6)
        for key in ("schema", "filename", "format", "encoding"):
            label(item[key], key)
        require(utc(evidence["observed_at"]) <= utc(item["observed_at"])
                <= utc(item["received_at"]) <= utc(panel["as_of"]), "Invalid delivery clocks")
        require(not latest or latest <= item["received_at"], "Unordered receipts")
        latest = item["received_at"]
    return dict(agreement, evidence=evidence,
                expected_interval_days={"nightly": 1, "weekly": 7}[agreement["cadence"]])


def permissions(panel, scope, item):
    """Use only this product's licensed rules. A grant for a different contract cannot clear it."""
    resource = {"id": "feed", "owner": scope["buyer"], "url": scope["url"],
                "class": scope["product"], "captured_at": item["received_at"]}
    requests = [dict(id=a, at=panel["as_of"], action=a, resource="feed")
                for a in ("extract", "retain", "derivative")]
    audit = evaluate(dict(snapshots=panel["snapshots"], resources=[resource], requests=requests))
    scoped = {}
    for snapshot in panel["snapshots"]:
        for rule in snapshot["rules"]:
            scoped[snapshot["id"], rule["id"]] = rule.get("contract")
    checks = {}
    for decision in audit["decisions"]:
        licensed = decision["status"] == "allow" and all(
            scoped[decision["snapshot"], rid] == scope["contract"] for rid in decision["active"])
        checks[decision["action"]] = dict(licensed=licensed, reason=decision["reason"],
                                          snapshot=decision["snapshot"], rules=decision["active"])
    # Check the retention chain under the same contract, including at capture.
    licensed_history = [
        dict(s, rules=[r for r in s["rules"] if r["effect"] != "allow"
                       or r.get("contract") == scope["contract"]])
        for s in panel["snapshots"]]
    retention = evaluate(dict(snapshots=licensed_history, resources=[resource],
                              requests=[requests[1]]))["decisions"][0]
    checks["retain"].update(licensed=checks["retain"]["licensed"] and retention["status"] == "allow",
                            continuity=retention["reason"])
    until = audit["decisions"][1]["retain_until"]
    return dict(checks=checks, permitted=all(checks[a]["licensed"] for a in ("extract", "retain")),
                retain_until=until if checks["retain"]["licensed"] else None)
