"""Validate one source's reviewed live profile. Loading a profile opens no connection.

The source key comes from exactly one verified onboarding identity. Destinations
are the source's own HTTPS allowlist with pinned public addresses, reviewed by
the existing network rules. Routes name catalogue resources and never carry a URL.
"""
from copy import deepcopy

import rights
from network.policy import parse
from network.rules import identifier, review
from policy.model import fields, require
from sources.onboarding import evaluate as onboard

from .gate import KINDS
from .limits import check_hosts, check_limits


def _source_key(panel):
    """A shadow profile with a matching official link supplies the source key."""
    fields(panel, "candidates links")
    require(isinstance(panel["candidates"], list) and len(panel["candidates"]) == 1,
            "Expected one source identity")
    report = onboard(panel)
    require(len(report["profiles"]) == 1, "Source identity lacks an official link")
    return report["profiles"][0]["source_key"]


def _routes(routes, catalogue):
    require(isinstance(routes, dict) and routes, "Expected routes")
    loaded = {}
    for key, route in routes.items():
        identifier(key)
        fields(route, "resource kind interval_minutes", "redirects alternatives")
        require(route["resource"] in catalogue, "Unknown route resource")
        require(route["kind"] in KINDS, "Unknown route kind")
        minutes = route["interval_minutes"]
        require(type(minutes) is int and 0 < minutes <= 525600, "Expected whole minutes")
        # Expected redirect targets, in any order. Undeclared hops stop retrieval.
        hops = route.setdefault("redirects", [])
        require(isinstance(hops, list) and len(hops) <= 3 and len(set(hops)) == len(hops)
                and all(hop in catalogue and hop != route["resource"] for hop in hops),
                "Expected up to three distinct catalogue redirects")
        urls = [catalogue[route["resource"]], *(catalogue[hop] for hop in hops)]
        loaded[key] = dict(route, url=urls[0], urls=urls,
                           hosts=sorted({url.split("/")[2] for url in urls}))
    for key, route in loaded.items():
        # Separately reviewed routes of the same kind, tried in order after a block.
        others = route.setdefault("alternatives", [])
        require(isinstance(others, list) and len(set(others)) == len(others)
                and all(other in loaded and other != key
                        and loaded[other]["kind"] == route["kind"] for other in others),
                "Expected distinct alternative routes of the same kind")
    return loaded


def load(profile):
    """Return a private, validated copy. Invalid input raises ValueError."""
    profile = deepcopy(profile)
    fields(profile, "onboarding revision agent allowlist panel routes", "hosts limits")
    policy = review(dict(source=_source_key(profile["onboarding"]), revision=profile["revision"],
                         agent=profile["agent"], grants=profile["allowlist"]))
    require(all(g["origin"].startswith("https://") for g in policy["grants"]),
            "Allowlist entries must be HTTPS")
    panel = profile["panel"]
    fields(panel, "snapshots resources")
    rights.evaluate(dict(panel, requests=[]))
    catalogue = {item["id"]: item["url"] for item in panel["resources"]}
    # Requested URLs as the network audit spells them, back to catalogue resources.
    locations = {}
    for key, url in catalogue.items():
        target = parse(url, 8192)
        locations[target.origin + target.path] = key
    hosts = sorted({grant["origin"].split("/")[2] for grant in policy["grants"]})
    return dict(source=policy["source"], policy=policy, panel=panel,
                routes=_routes(profile["routes"], catalogue), locations=locations, hosts=hosts,
                capacity=check_hosts(profile.get("hosts", {}), hosts),
                limits=check_limits(profile.get("limits", {})))
