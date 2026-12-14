"""B10 group 3 controls: other public services (banks, postal and telecom, storage, research institutes, cleaning)."""
import re
from urllib.parse import urlsplit

from v3.b10.common import Rejected, comparison, scoped_key

DISPOSAL = re.compile(r"\b(sale|auction|e-auction|disposal)\b.*\b(property|premises|flat|land|vehicles?|assets?)\b"
                      r"|\bSARFAESI\b", re.I)
PURCHASE = re.compile(r"\binvites?\b.*\b(bids?|tenders?|quotations?)\b.*\bfor\b.*\b(providing|supply|hiring)\b", re.I)


def bank_board(entries):
    """B10.11 Transaction direction decides the category; an asset sale on a tender page is never a service purchase."""
    rows, cats = {}, {"service-purchase": [], "asset-disposal": [], "unclassified": []}
    for e in sorted(entries, key=lambda r: r["id"]):
        if DISPOSAL.search(e["text"]):
            direction, cat = "disposal", "asset-disposal"
        elif PURCHASE.search(e["text"]):
            direction, cat = "purchase", "service-purchase"
        else:
            direction, cat = "unknown", "unclassified"
        rows[e["id"]] = {"institution": e["institution"], "page_section": e["page_section"], "direction": direction,
                         "category": cat}
        cats[cat].append(e["id"])
    return {"rows": rows, "categories": cats}


DIVISION = re.compile(r"\((?:Division|SSA) code ([A-Z]{2}-\d{2})\)")
OFFICE = re.compile(r"^Office of the (.+?) \(", re.M)
LOCAL_REF = re.compile(r"^Ref:\s*(\S+)$", re.M)


def postal_roles(notices, networks):
    """B10.12 A local postal or telecom office keeps its own purchasing role keyed by network, division and reference."""
    out = {}
    for n in sorted(notices, key=lambda r: r["id"]):
        code = DIVISION.search(n["text"])
        if not code:
            raise Rejected("division-code-missing", notice=n["id"])
        net = networks.get(code.group(1))
        if net is None:
            raise Rejected("unknown-division", notice=n["id"], code=code.group(1))
        ref = LOCAL_REF.search(n["text"]).group(1)
        out[n["id"]] = {"network": net["network"], "parent": net["parent"], "division": code.group(1),
                        "ordering_office": OFFICE.search(n["text"]).group(1), "reference": ref,
                        "purchasing_role": "local-office",
                        "role_key": scoped_key("b10-local-office", net["network"], code.group(1), comparison(ref))}
    keys = {r["role_key"] for r in out.values()}
    return {"notices": out, "distinct_roles": len(keys),
            "shared_references": sorted({r["reference"] for r in out.values()
                                         if sum(1 for o in out.values() if o["reference"] == r["reference"]) > 1})}


PROCURER = re.compile(r"^Procuring entity:\s*(.+)$", re.M)
SELLER = re.compile(r"^Seller:\s*(.+)$", re.M)
SERVICE = re.compile(r"^Service:\s*(handling|transport|handling and transport) at (.+)$", re.M)
LOT = re.compile(r"^Open market sale of (\w+), (Lot \d+), (\d+) MT$", re.M)


def storage_register(entries, agencies):
    """B10.13 Handling bids name the agency as buyer; commodity sale lots go to a separate seller register."""
    handling, sales = [], []
    for e in sorted(entries, key=lambda r: r["id"]):
        proc, seller = PROCURER.search(e["text"]), SELLER.search(e["text"])
        if proc and SERVICE.search(e["text"]):
            agency = agencies.get(comparison(proc.group(1).strip()))
            if agency is None:
                raise Rejected("unregistered-agency", entry=e["id"])
            svc = SERVICE.search(e["text"])
            handling.append({"entry": e["id"], "buyer": agency, "service": svc.group(1), "depot": svc.group(2),
                             "provider": "to-be-selected"})
        elif seller and LOT.search(e["text"]):
            lot = LOT.search(e["text"])
            sales.append({"entry": e["id"], "seller": agencies.get(comparison(seller.group(1).strip())),
                          "commodity": lot.group(1), "lot": lot.group(2), "quantity_mt": int(lot.group(3))})
        else:
            raise Rejected("unclassified-storage-entry", entry=e["id"])
    return {"handling": handling, "commodity_sales": sales, "service_buyers": sorted({h["buyer"] for h in handling}),
            "procurement_count": len(handling)}


def institute_boards(directory, parent_links, own_links):
    """B10.14 A research institute keeps its own board under its directory department, listed by the parent or not."""
    out = {}
    for inst, link in sorted(own_links.items()):
        row = directory.get(inst)
        if row is None:
            raise Rejected("not-in-directory", institute=inst)
        entry = {"department": row["department"], "directory_citation": row["citation"], "buyer": inst}
        if link is None:
            entry.update(board=None, procurement="via-parent", parent_listing=None)
        else:
            if urlsplit(link).hostname != row["host"]:
                raise Rejected("route-not-on-institute-host", institute=inst, link=link)
            entry.update(board=link, procurement="independent",
                         parent_listing="listed" if link in parent_links else "absent")
        out[inst] = entry
    return out


AUTHORITY = re.compile(r"^Issuing authority:\s*(.+)$", re.M)
SUBMISSION = re.compile(r"^Submission:\s*(.+)$", re.M)
CUTOFF = re.compile(r"\bby (\d{4}-\d{2}-\d{2} \d{2}:\d{2} IST)")
AT_PLACE = re.compile(r"\bat the (Office of .+?), by\b")
LOCATIONS = re.compile(r"^\d+\. (.+)$", re.M)


def service_notice(notice, annexure):
    """B10.15 A cleaning contract keeps its issuing authority, annexed service area and official submission method."""
    auth, sub = AUTHORITY.search(notice["text"]), SUBMISSION.search(notice["text"])
    if not auth:
        raise Rejected("issuing-authority-missing", notice=notice["id"])
    if not sub:
        raise Rejected("submission-instruction-missing", notice=notice["id"])
    text = sub.group(1).strip()
    sealed, online = re.search(r"\bsealed envelopes?\b", text, re.I), re.search(r"\bonline\b", text, re.I)
    method = "online-and-sealed" if sealed and online else "offline-sealed" if sealed else "online" if online \
        else "unstated"
    place = AT_PLACE.search(text)
    area = LOCATIONS.findall(annexure["text"])
    if not area:
        raise Rejected("service-area-missing", notice=notice["id"])
    return {"notice": notice["id"], "authority": auth.group(1).strip(), "reference": LOCAL_REF.search(
        notice["text"]).group(1), "service_area": area, "area_source": annexure["id"],
        "submission": {"method": method, "instruction": text, "cutoff": CUTOFF.search(text).group(1),
                       "delivery_office": place.group(1) if place else None}}


def service_purchases(bank_entries, postal, storage, institutes, notice, annexure):
    """B10-3 Combine the five controls; only buying directions enter the verified service-purchase list."""
    bank = bank_board(bank_entries)
    roles = postal_roles(*postal)
    store = storage_register(*storage)
    inst = institute_boards(*institutes)
    clean = service_notice(notice, annexure)
    purchases = ([("bank", i) for i in bank["categories"]["service-purchase"]]
                 + [("postal", i) for i in sorted(roles["notices"])]
                 + [("storage", h["entry"]) for h in store["handling"]]
                 + [("cleaning", clean["notice"])])
    return {"service_purchases": ["%s:%s" % p for p in purchases], "count": len(purchases),
            "outside": {"asset-disposal": bank["categories"]["asset-disposal"],
                        "commodity-sale": [s["entry"] for s in store["commodity_sales"]]},
            "independent_boards": sorted(i for i, r in inst.items() if r["procurement"] == "independent"),
            "submission": clean["submission"]["method"]}
