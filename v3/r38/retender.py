"""R38 group 3 controls: replacement links need cited re-invitation evidence; titles never create edges."""
import re
from urllib.parse import urlsplit

from v3.r38.core import Rejected, copy

REINVITE = re.compile(r"\bre-?invit\w*|\bre-?tender\w*|\bsecond call\b|\bthird call\b|\binvited afresh\b", re.I)
PRIOR = re.compile(r"\bNIT\s*(?:No\.?\s*)?(\d+/\d{4}-\d{2})\b", re.I)


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def confirm_edge(new, prior):
    """R38.11 Confirm a replacement only from the issuer's cited prior reference and re-invitation wording."""
    wording = new.get("wording") or {}
    text, locator = wording.get("text", ""), wording.get("locator")
    ref = PRIOR.search(text)
    reasons = []
    if not (ref and ref.group(1) == prior["notice"] and new["issuer"] == prior["issuer"]):
        reasons.append("no_prior_reference")
    if not (locator and REINVITE.search(text)):
        reasons.append("no_reinvitation_wording")
    a, b = _words(new["title"]), _words(prior["title"])
    similarity = round(len(a & b) / len(a | b), 3) if a | b else 0.0  # reported for review only
    confirmed = not reasons
    return {"from": new["key"], "candidate": prior["key"], "to": prior["key"] if confirmed else None,
            "status": "confirmed" if confirmed else "unconfirmed", "reasons": reasons,
            "title_similarity": similarity,
            "evidence": {"prior_notice": ref.group(1), "locator": locator, "text": text} if confirmed else None}


class Identities:
    """R38.12 Identity follows the official invitation number; a renumbered retender gets its own key."""

    def __init__(self):
        self.tenders, self.relations = {}, {}

    @staticmethod
    def tender_key(issuer, number):
        return f"{issuer.lower()}:{number}"

    def assign(self, notice, edge=None, prior=None):
        tk = self.tender_key(notice["issuer"], notice["notice"])
        rk = f"{tk}#r{notice['round']}"
        fresh = tk not in self.tenders
        record = self.tenders.setdefault(tk, {"issuer": notice["issuer"], "number": notice["notice"],
                                              "title": notice["title"], "rounds": []})
        added = rk not in record["rounds"]
        if added:
            record["rounds"].append(rk)
        if edge is not None:
            if edge["status"] != "confirmed" or prior is None or edge["to"] != prior["key"]:
                raise Rejected("unconfirmed_retender", edge=edge["from"])
            before = self.tender_key(prior["issuer"], prior["notice"])
            if before != tk:
                if self.relations.get(tk, before) != before:
                    raise Rejected("relation_conflict", tender=tk)
                self.relations[tk] = before
        return {"tender_key": tk, "round_key": rk, "new_identity": fresh, "new_round": added,
                "retender_of": self.relations.get(tk)}

    def snapshot(self):
        return copy({"tenders": self.tenders, "relations": self.relations})


def chain(start, links):
    """R38.13 Walk immediate predecessors with a visited set; flag a cycle or a broken reference."""
    seen, path, node = set(), [], start
    while node is not None:
        if node in seen:
            return {"chain": path, "status": "cycle", "at": node}
        if node not in links:
            return {"chain": path, "status": "broken", "at": node}
        seen.add(node)
        path.append(node)
        node = links[node]
    return {"chain": path, "status": "complete", "at": None}


def lot_edges(prior, replacement, cited):
    """R38.14 Build lot-to-lot edges only from the replacement order's cited package list."""
    edges, used_old, used_new = [], set(), set()
    for row in cited:
        old, new = row["prior"], row["new"]
        if old not in prior["lots"] or new not in replacement["lots"]:
            raise Rejected("uncited_or_unknown_lot", prior=old, new=new)
        if old in used_old or new in used_new or not row.get("locator"):
            raise Rejected("bad_package_list", prior=old, new=new)
        used_old.add(old)
        used_new.add(new)
        edges.append({"prior": f"{prior['key']}/{old}", "new": f"{replacement['key']}/{new}",
                      "locator": row["locator"]})
    return {"edges": sorted(edges, key=lambda e: e["prior"]),
            "no_successor": sorted(f"{prior['key']}/{c}" for c in prior["lots"] if c not in used_old),
            "no_predecessor": sorted(f"{replacement['key']}/{c}" for c in replacement["lots"] if c not in used_new)}


def replacement_link(edge, link, registry):
    """R38.15 Bind the official detail URL to the verified replacement and its displayed procurement round."""
    if edge.get("status") != "confirmed":
        raise Rejected("unverified_replacement", edge=edge.get("from"))
    target = registry.get(edge["from"])
    if target is None:
        raise Rejected("unknown_replacement", edge=edge["from"])
    if link["url"] != target["url"] or urlsplit(link["url"]).hostname != target["host"]:
        raise Rejected("link_target_mismatch", url=link["url"])
    if link["round"] != target["round"]:
        raise Rejected("round_mismatch", shown=link["round"], expected=target["round"])
    return {"replacement": edge["from"], "replaces": edge["to"], "url": target["url"], "round": target["round"]}
