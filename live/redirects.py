"""Hold every redirect to the same policy as the first request.

A route declares the catalogue resources it may be redirected to. Each hop must
be declared and must pass the source's own allowlist on its own: a redirect that
was permitted earlier in the chain never authorises the next one. The network
client receives exact per-hop grants, a rights panel holding only those resources
and a redirect limit equal to the declared hops, so it rechecks every hop.
"""
from network.policy import Blocked, parse, select
from network.rules import review


def scope(policy, panel, urls):
    """Return the narrowed policy, panel, hop URLs and the allowlist entry behind each hop.

    Raise Blocked for any hop outside the source's allowlist.
    """
    hops, targets, entries = [], [], {}
    for n, url in enumerate(urls):
        target = parse(url, policy["limits"]["url_bytes"])
        if target.port != 443 or target.query:
            raise Blocked("destination_review", target.host)
        grant = select(policy["grants"], target)
        key = f"h{n}-{grant['id']}"[:128]
        entries[key] = grant["id"]
        hops.append(dict(id=key, origin=target.origin, path=target.path,
                         addresses=grant["addresses"]))
        targets.append(target.origin + target.path)
    limits = dict(policy["limits"], redirects=len(urls) - 1)
    narrowed = review(dict(policy, grants=hops, limits=limits))
    resources = [item for item in panel["resources"] if item["url"] in urls]
    return dict(policy=narrowed, panel=dict(snapshots=panel["snapshots"], resources=resources),
                urls=targets, entries=entries)


def follows(audit, urls):
    """True only if the first request was the entry and every hop was declared."""
    seen = [request["url"] for request in audit["requests"]]
    return bool(seen) and seen[0] == urls[0] and all(url in urls for url in seen)
