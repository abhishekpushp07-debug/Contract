"""Project a cited register of procurement endpoints without contacting publishers."""

from datetime import date, datetime
import re
from urllib.parse import unquote, urlsplit

from policy.model import fields, require, rows, text


_STEPS = ("notice", "submission", "amendment")
_LINKS = {"attachment": "hosted_for", "referral": "refers_to", "mirror": "mirror_of"}
_ROLES = {*_STEPS, *_LINKS, "award", "archive", "export", "syndication"}
_SUCCESSION = {"redirects_from", "migrates_from"}


def _label(value, name):
    text(value, name)
    require("://" not in value and value.isprintable(), f"Expected plain text in {name}")
    return value


def _ids(values, name):
    result = [_label(key, name) for key in rows(values, name)]
    require(len(result) == len(set(result)), f"Repeated ID in {name}")
    return result


def _host(url):
    """Accept static HTTPS paths only. Do not retain credentials or signed links."""
    text(url, "url")
    error = "Expected a public HTTPS host and path"
    require(re.fullmatch(r"https://[a-zA-Z0-9.-]+(?:/(?:[a-zA-Z0-9._~/-]|%[a-fA-F0-9]{2})*)?",
                         url), error)
    parts = urlsplit(url)
    host = parts.hostname
    labels = host.split(".")
    require(len(host) <= 253 and len(labels) >= 2 and labels[-1].isalpha()
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
                    for part in labels), error)
    path = unquote(parts.path, errors="strict")
    require(path.isprintable() and not set(path) & set("@?#\\:;%=&")
            and not {".", ".."}.intersection(path.split("/")), error)
    return host


def _evidence(citation):
    fields(citation, "kind observed_at source", "page")
    _label(citation["source"], "source")
    require(citation["kind"] in ("official", "licensed", "third_party"), "Unknown evidence kind")
    when = text(citation["observed_at"], "observed_at")
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", when),
            "Expected observation time in UTC with seconds")
    datetime.fromisoformat(when)
    if "page" in citation:
        require(type(citation["page"]) is int and citation["page"] > 0, "Invalid evidence page")
    return citation.copy()


def _edge(row, buyers):
    fields(row, "id buyer publisher role url evidence",
           "scope sector tenant adapter landing cadence contract_id related_to relation "
           "issuer invitation review_on")
    for field, value in row.items():
        if field == "issuer":
            require(isinstance(value, str) and value.strip() and "://" not in value,
                    "Expected an original issuer")
        elif field not in ("url", "landing", "evidence"):
            _label(value, field)
    require(row["buyer"] in buyers, "Unknown channel buyer")
    host = _host(row["url"])
    if "landing" in row:
        _host(row["landing"])
    evidence = _evidence(row["evidence"])
    role, kind = row["role"], evidence["kind"]
    require(role in _ROLES, "Unknown channel role")
    require((role == "syndication") == (kind == "licensed"), "Syndication needs a licensed feed")
    for field, allowed in (("cadence", "export"), ("contract_id", "syndication"),
                           ("issuer", "referral")):
        require((field in row) == (role == allowed), f"Expected {field} only for {allowed}")
    if "review_on" in row:
        require(kind == "third_party" and date.fromisoformat(row["review_on"]).isoformat()
                == row["review_on"], "Expected discovery review date YYYY-MM-DD")
    status = {"official": "verified", "licensed": "approved_syndication",
              "third_party": "discovery"}[kind]
    return dict(row, evidence=evidence, host=host, status=status,
                confidence="low" if status == "discovery" else "high")


def _check_link(edge, edges, added):
    """A relationship cites an explicit destination, irrespective of hostname or layout."""
    role, relation = edge["role"], edge.get("relation")
    if role in _LINKS:
        require(relation == _LINKS[role], f"Expected {_LINKS[role]} on {role}")
    require(("related_to" in edge) == bool(relation), "Incomplete channel relationship")
    if not relation:
        return
    key = edge["related_to"]
    target = edges.get(key)
    require(target and key != edge["id"] and target["buyer"] == edge["buyer"]
            and target["status"] == "verified", "Expected a verified target for the same buyer")
    if relation in _SUCCESSION:
        require(key not in added and edge["status"] == "verified",
                "A change of endpoint needs a verified predecessor in an earlier edition")
        require(edge["evidence"]["observed_at"] >= target["evidence"]["observed_at"],
                "A successor cannot predate its predecessor")
        return
    require(target["role"] == "notice", "Expected a notice channel as origin")
    if relation == "instructions_for":
        require(role in ("submission", "amendment") and "page" in edge["evidence"],
                "Expected bidding or amendment instructions with a page")
    elif relation == "archive_of":
        require(role == "archive", "Expected an archive")
    else:
        require(relation == _LINKS.get(role), "Unsupported channel relationship")
    if role == "mirror":
        require("invitation" in edge and edge["invitation"] == target.get("invitation"),
                "Mirror must identify the original invitation")


def _snapshot(editions, buyers, revision):
    """Check the entire chain. A demotion replaces a row only in later views."""
    edges, history, seen = {}, [], set()
    selected = None
    previous = None
    for edition in rows(editions, "editions"):
        fields(edition, "id previous" if previous else "id", "edges demote")
        current = _label(edition["id"], "edition.id")
        require(current not in seen and edition.get("previous") == previous,
                "Invalid edition chain")
        seen.add(current)
        demoted = _ids(edition.get("demote", []), "demote")
        for key in demoted:
            require(key in edges and edges[key]["status"] != "discovery",
                    "Only a previously approved or verified channel can return to discovery")
            edges[key] = dict(edges[key], status="discovery", confidence="low")
        added = {}
        for row in rows(edition.get("edges", []), "edges"):
            edge = _edge(row, buyers)
            key = edge["id"]
            require(key not in edges, "Duplicate channel ID")
            added[key] = edges[key] = edge
        for edge in added.values():
            _check_link(edge, edges, added)
        history.append(dict(id=current, previous=previous, added=list(added), demoted=demoted))
        previous = current
        if revision == current:
            selected = edges.copy(), history.copy()
    require(history, "Expected at least one edition")
    if revision is None:
        return edges, history
    require(selected, "Unknown source revision")
    return selected


def _scope(edge):
    return edge["buyer"], edge.get("tenant"), edge["url"], edge["role"]


def _review(edges):
    families, candidates = {}, {}
    verified = {_scope(row) for row in edges if row["status"] != "discovery"}
    for edge in edges:
        if "adapter" in edge:
            families.setdefault(edge["adapter"], []).append(edge["id"])
        key = _scope(edge)
        if key in verified:
            continue
        item = candidates.setdefault(key, dict(
            buyer=edge["buyer"], role=edge["role"], url=edge["url"], tenant=edge.get("tenant"),
            channels=[], reason="official_evidence_required", due=False))
        item["channels"].append(edge["id"])
        if edge["evidence"]["kind"] != "third_party":
            item["reason"] = "returned_to_discovery"
        if "review_on" in edge and edge["evidence"]["observed_at"][:10] >= edge["review_on"]:
            item["due"] = True
    adapters = [dict(family=name, channels=ids) for name, ids in families.items()]
    return adapters, list(candidates.values())


def _traces(notices, buyers, edges):
    traces, seen = [], set()
    for item in rows(notices, "notices"):
        fields(item, "id buyer notice submission amendment")
        for key, value in item.items():
            _label(value, key)
        buyer, invitation = item["buyer"], item["id"]
        require(buyer in buyers and invitation not in seen, "Unknown buyer or duplicate notice")
        seen.add(invitation)
        steps, missing = [], []
        for role in _STEPS:
            edge = edges.get(item[role])
            if (not edge or edge["buyer"] != buyer or edge["role"] != role
                    or edge["status"] != "verified" or edge.get("invitation", invitation) != invitation
                    or (role == "submission" and "page" not in edge["evidence"])
                    or (edge.get("relation") == "instructions_for"
                        and edge["related_to"] != item["notice"])):
                missing.append(role)
                continue
            steps.append(dict(role=role, channel=edge["id"], publisher=edge["publisher"],
                              url=edge["url"], evidence=edge["evidence"].copy()))
        traces.append(dict(id=invitation, buyer=buyer, complete=not missing, missing=missing, steps=steps))
    return traces


def evaluate(panel, revision=None):
    """Return one JSON-compatible discovery report, restricted to supplied evidence."""
    fields(panel, "buyers editions", "notices")
    buyers = _ids(panel["buyers"], "buyers")
    known = set(buyers)
    edges, history = _snapshot(panel["editions"], known, revision)
    active = {row["buyer"] for row in edges.values()
              if row["role"] == "notice" and row["status"] == "verified"}
    adapters, candidates = _review(edges.values())
    traces = _traces(panel.get("notices", []), known, edges)
    return dict(revision=history[-1]["id"], previous=history[-1]["previous"], history=history,
                buyers=buyers, edges=list(edges.values()), adapters=adapters,
                orphans=[key for key in buyers if key not in active], candidates=candidates,
                traces=traces, complete=all(row["complete"] for row in traces),
                onboarded=False, fetch_allowed=False)
