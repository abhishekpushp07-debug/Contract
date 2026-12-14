"""B10 group 2 controls: health and education (hospital boards, supply orders, institutes, purchase units, corrigenda)."""
import re
from copy import deepcopy
from urllib.parse import urlsplit

import buyers  # reuse the edition-scoped legal buyer and office resolver
from rights import evaluate  # reuse the dated, per-action permission engine

from v3.b10.common import Rejected, comparison


def hospital_boards(edition, campus_of, units, notices):
    """B10.06 Each notice maps to a (legal institution, campus) board through its issuing unit, never its host."""
    obs = []
    for n in notices:
        row = {"id": n["id"], "printed_name": n["issuing_unit"], "source": urlsplit(n["url"]).hostname}
        unit = units.get(comparison(n["issuing_unit"]))
        if unit:
            row["office_id"] = unit
        obs.append(row)
    decided = {d["observation"]["id"]: d for d in buyers.evaluate(dict(edition, observations=obs))["results"]}
    per, boards, hosts = {}, {}, {}
    for n in sorted(notices, key=lambda r: r["id"]):
        d, host = decided[n["id"]], urlsplit(n["url"]).hostname
        if d["status"] != "resolved":
            per[n["id"]] = {"status": "unattributed", "printed_unit": n["issuing_unit"], "host": host,
                            "institution": None, "campus": None}
            continue
        board = "%s|%s" % (d["buyer_id"], campus_of[d["office_id"]])
        per[n["id"]] = {"status": "resolved", "institution": d["buyer_id"], "campus": campus_of[d["office_id"]],
                        "unit": d["office_id"], "host": host, "board": board}
        boards.setdefault(board, []).append(n["id"])
        hosts.setdefault(host, set()).add(board)
    shared = {h: sorted(b) for h, b in sorted(hosts.items()) if len(b) > 1}
    return {"notices": per, "boards": boards, "shared_hosts": shared}


PLACED = re.compile(r"^Purchase order placed by:\s*(.+)$", re.M)
ORDER = re.compile(r"^Order No:\s*(\S+)$", re.M)
CONSIGNEE = re.compile(r"^Consignee:\s*([^,]+),\s*(.+?)\s+-\s+(\d+)\s+(\w+)$", re.M)


def supply_order(order, agencies, hospitals):
    """B10.07 The ordering agency is the buyer; each receiving hospital is a consignee row under that order."""
    placed = PLACED.search(order["text"])
    if not placed:
        raise Rejected("ordering-authority-missing", order=order["id"])
    buyer = agencies.get(comparison(placed.group(1).strip()))
    if buyer is None:
        raise Rejected("unregistered-ordering-authority", order=order["id"], printed=placed.group(1).strip())
    rows = []
    for name, address, qty, unit in CONSIGNEE.findall(order["text"]):
        hid = hospitals.get(comparison(name.strip()))
        if hid == buyer:
            raise Rejected("buyer-as-consignee", order=order["id"], party=hid)
        rows.append({"hospital": hid, "printed": name.strip(), "address": address.strip(), "quantity": int(qty),
                     "unit": unit, "role": "consignee", "status": "registered" if hid else "unregistered"})
    if not rows:
        raise Rejected("consignee-missing", order=order["id"])
    return {"order": ORDER.search(order["text"]).group(1), "buyer": buyer, "buyer_role": "ordering-authority",
            "consignees": rows, "total": sum(r["quantity"] for r in rows)}


INVITE = re.compile(r"\binvites?\b.*\b(bids?|quotations?|tenders?|e-tenders?|offers?)\b.*\bfor\b.*"
                    r"\b(supply|providing|purchase|hiring)\b\s+(?:of\s+)?(.+?)\.", re.I)
ADMISSION = re.compile(r"\badmissions?\b", re.I)
REF = re.compile(r"\bRef:\s*(\S+?)\.?(?:\s|$)")


def tender_register(notices, offices):
    """B10.08 Only a request to supply a named good or service enters its purchasing office's tender register."""
    register, excluded = {}, {}
    for n in sorted(notices, key=lambda r: r["id"]):
        if ADMISSION.search(n["text"]):
            excluded[n["id"]] = "admission-notice"
            continue
        m = INVITE.search(n["text"])
        if not m:
            excluded[n["id"]] = "no-invitation"
            continue
        office = offices.get(n["institute"])
        if office is None:
            raise Rejected("institute-without-procurement-office", notice=n["id"], institute=n["institute"])
        register.setdefault(office, []).append({"notice": n["id"], "reference": REF.search(n["text"]).group(1),
                                                "requested": m.group(3).strip()})
    return {"register": register, "excluded": excluded,
            "count": sum(len(v) for v in register.values())}


SIGNED = re.compile(r"^Signed:\s*[^,]+,\s*([^,]+),\s*([^,]+),\s*(.+)$", re.M)


def institutional_tender(notice, units, terms, at):
    """B10.09 A permitted equipment notice links its signing purchase unit to its official URL and reference."""
    resources = [{"id": notice["id"], "url": notice["url"], "owner": notice["owner"], "class": "notice"}]
    asks = [{"id": notice["id"], "resource": notice["id"], "action": "extract", "at": at}]
    d = evaluate(dict(terms, resources=resources, requests=asks))["decisions"][0]
    if d["status"] != "allow":
        raise Rejected("not-permitted", notice=notice["id"], rights=d["reason"])
    signed = SIGNED.search(notice["text"])
    if not signed:
        raise Rejected("purchase-section-unsigned", notice=notice["id"])
    section, institution, campus = (s.strip() for s in signed.groups())
    unit = units.get((comparison(institution), comparison(campus), comparison(section)))
    if unit is None:
        raise Rejected("unregistered-purchase-unit", notice=notice["id"], section=section)
    return {"notice": notice["id"], "reference": REF.search(notice["text"]).group(1), "url": notice["url"],
            "unit_id": unit["id"], "institution": unit["institution"], "campus": campus, "section": section,
            "permission": {"snapshot": d["snapshot"], "rules": d["rules"]}}


def attach_corrigendum(corrigendum, tenders):
    """B10.10 A campus corrigendum versions the eligibility clause of the one tender its institution and reference name."""
    hits = [t for t in tenders if t["institution"] == corrigendum["institution"]
            and comparison(t["reference"]) == comparison(corrigendum["cites"])]
    if not hits:
        raise Rejected("no-matching-invitation", corrigendum=corrigendum["id"], cites=corrigendum["cites"])
    if len(hits) > 1:
        raise Rejected("ambiguous-invitation", corrigendum=corrigendum["id"], keys=[t["key"] for t in hits])
    target = hits[0]
    if target["campus"] != corrigendum["campus"]:
        raise Rejected("campus-mismatch", corrigendum=corrigendum["id"], tender=target["key"])
    if corrigendum["clause"] not in target["clauses"]:
        raise Rejected("clause-not-in-invitation", corrigendum=corrigendum["id"], clause=corrigendum["clause"])
    out = deepcopy(tenders)
    for t in out:
        if t["key"] == target["key"]:
            versions = t["clauses"][corrigendum["clause"]]
            versions.append({"version": versions[-1]["version"] + 1, "text": corrigendum["text"],
                             "from": corrigendum["id"], "dated": corrigendum["date"]})
    return {"attached_to": target["key"], "tenders": out}


def campus_check(board_inputs, register_inputs, units, terms, at, corrigenda, tenders):
    """B10-2 An admission notice gets no board tender, register entry, purchase unit or corrigendum attachment."""
    boards = hospital_boards(*board_inputs)
    reg = tender_register(*register_inputs)
    in_register = {e["notice"] for rows in reg["register"].values() for e in rows}
    linked, refused = [], {}
    for n in register_inputs[0]:
        if n["id"] in in_register and n.get("url"):
            linked.append(institutional_tender(n, units, terms, at)["unit_id"])
    current = tenders
    for c in corrigenda:
        try:
            current = attach_corrigendum(c, current)["tenders"]
        except Rejected as err:
            refused[c["id"]] = err.reason
    return {"boards": boards["boards"], "shared_hosts": boards["shared_hosts"], "register": reg["register"],
            "excluded": reg["excluded"], "units": sorted(linked), "corrigenda_refused": refused,
            "tender_keys": sorted(t["key"] for t in current),
            "versions": {t["key"]: [v["version"] for v in t["clauses"]["4.2"]] for t in current}}
