"""B11 group 3 controls: district board paths, BSBCCL orders, sealed proposals, local bodies and bilingual editions."""
import re

from values.fields import _DIGITS  # reuse the repository's Devanagari digit table
from v3.b11.common import Rejected, comparison, host

CATEGORIES = ("active", "archive", "public-notice")


def district_checklist(districts, paths):
    """B11.11 District-by-category checklist; a moved board keeps its old locator and holds until the successor is checked."""
    by_cell = {}
    for path in paths:
        by_cell.setdefault((path["district"], path["category"]), []).append(path)
    cells = {}
    for district in districts:
        for category in CATEGORIES:
            versions = by_cell.get((district, category), [])
            if not versions:
                cells["%s|%s" % (district, category)] = {"state": "missing", "locator": None, "checked_on": None,
                                                         "successor": None}
                continue
            current = versions[0]
            while current["successor"]:
                nxt = [v for v in versions if v["locator"] == current["successor"] and v["checked_on"]]
                if not nxt:
                    break
                current = nxt[0]
            held = current["successor"]
            cells["%s|%s" % (district, category)] = {
                "state": "held" if held else "covered", "locator": current["locator"],
                "checked_on": current["checked_on"], "successor": held}
    counts = {s: sum(c["state"] == s for c in cells.values()) for s in ("covered", "held", "missing")}
    return {"cells": cells, "counts": counts, "total": len(cells)}


def apply_board_orders(notices, orders):
    """B11.12 Apply a BSBCCL order only to works it lists in districts it names; every other work keeps its value."""
    works = {}
    for notice in notices:
        for work in notice["works"]:
            works["%s|%s" % (notice["ref"], work["work"])] = {"district": work["district"], "close": work["close"],
                                                              "orders": [], "issuer": notice["issuer"]}
    skipped = []
    for order in sorted(orders, key=lambda o: (o["issued"], o["id"])):
        for work_id in order["works"]:
            key = "%s|%s" % (order["ref"], work_id)
            if key not in works:
                raise Rejected("unknown-work", order=order["id"], work=key)
            work = works[key]
            if work["district"] not in order["districts"]:
                skipped.append({"order": order["id"], "work": key, "reason": "district-not-named"})
                continue
            if order["id"] not in work["orders"]:
                work["orders"].append(order["id"])
                work["close"] = order["close"]
    return {"works": works, "skipped": skipped}


PHYSICAL = re.compile(r"\b(sealed|by hand|registered post|speed post|in person|hard copy)\b", re.I)
ELECTRONIC = re.compile(r"\b(online|e-?proc\w*|electronically|uploaded on the portal)\b", re.I)


def submission_mode(notice):
    """B11.13 Read the submission mode from the receipt clause only; a download link never changes it."""
    clause = notice["receipt_clause"]
    physical, electronic = bool(PHYSICAL.search(clause)), bool(ELECTRONIC.search(clause))
    mode = "physical" if physical and not electronic else "electronic" if electronic and not physical else "review"
    queue = {"physical": "sealed", "electronic": "electronic", "review": "review"}[mode]
    return {"id": notice["id"], "issuer": notice["issuer"], "mode": mode, "queue": queue,
            "download": notice.get("download_url")}


def local_authorities(notices, codes):
    """B11.14 Identify a local-body buyer by the dated code its signing block names; an address never merges two."""
    prefix = {"municipal": "LB-", "company": "CO-"}
    out, authorities = {}, {}
    for notice in notices:
        code = codes.get(notice["code"])
        if code is None:
            raise Rejected("unknown-code", notice=notice["id"], code=notice["code"])
        if not notice["code"].startswith(prefix[code["kind"]]):
            raise Rejected("code-kind-mismatch", notice=notice["id"], code=notice["code"], kind=code["kind"])
        if not (code["from"] <= notice["date"] and (code["to"] is None or notice["date"] <= code["to"])):
            raise Rejected("code-not-in-force", notice=notice["id"], code=notice["code"])
        if comparison(notice["signed_by"]).casefold() != comparison(code["authority"]).casefold():
            raise Rejected("signing-code-mismatch", notice=notice["id"], code=notice["code"])
        out[notice["id"]] = {"authority": code["authority"], "code": notice["code"], "kind": code["kind"],
                             "address": notice["address"], "worksite": notice["worksite"]}
        authorities.setdefault(notice["code"], {"authority": code["authority"], "kind": code["kind"], "notices": []})
        authorities[notice["code"]]["notices"].append(notice["id"])
    return {"notices": out, "authorities": authorities}


def pr_key(text):
    """B11.15 Normalise Devanagari digits and read the PR number and financial year from a publicity reference."""
    plain = text.translate(_DIGITS)
    number = re.search(r"\d{4,}", plain)
    year = re.search(r"\b(20\d\d-\d\d)\b", plain)
    if not number or not year:
        raise Rejected("unreadable-pr", pr=text)
    return "%s|%s" % (number.group(0), year.group(1))


def merge_editions(orders, ads):
    """B11.15 Attach an English edition only on matching issuer, PR issue and lot; lot amounts stay separate."""
    records = {}
    for order in orders:
        for lot in order["lots"]:
            key = "%s|%s|%s" % (order["issuer"], pr_key(order["pr"]), lot["lot"])
            records[key] = {"issuer": order["issuer"], "amount": lot["amount"], "citations": [order["id"]],
                            "conflicts": []}
    unmatched = []
    for ad in ads:
        key = "%s|%s|%s" % (ad["issuer"], pr_key(ad["pr"]), ad["lot"])
        record = records.get(key)
        if record is None:
            unmatched.append(ad["id"])
            continue
        if ad["id"] not in record["citations"]:
            record["citations"].append(ad["id"])
        if ad.get("amount") is not None and ad["amount"] != record["amount"]:
            record["conflicts"].append({"citation": ad["id"], "amount": ad["amount"]})
    return {"records": records, "unmatched": unmatched}


def neutral_title_buyers(notices, local, orders, editions):
    """B11-3 A department-neutral title gets a buyer only from cited issuer evidence, never from its hosting board."""
    out = {}
    for notice in notices:
        cites, basis = notice["cites"], {}
        if "signing" in cites and cites["signing"] in local["notices"]:
            basis["signing-block"] = local["notices"][cites["signing"]]["authority"]
        if "order_ref" in cites:
            issuers = {w["issuer"] for k, w in orders["works"].items() if k.split("|")[0] == cites["order_ref"]}
            if len(issuers) == 1:
                basis["orders-register"] = issuers.pop()
        if "pr" in cites:
            prefix = pr_key(cites["pr"])
            issuers = {r["issuer"] for k, r in editions["records"].items() if k.split("|", 1)[1].startswith(prefix)}
            if len(issuers) == 1:
                basis["pr-edition"] = issuers.pop()
        named = sorted(set(basis.values()))
        state = "assigned" if len(named) == 1 else "issuer-unresolved" if not named else "issuer-conflict"
        out[notice["id"]] = {"title": notice["title"], "host": host(notice["url"]), "state": state,
                             "buyer": named[0] if state == "assigned" else None, "basis": sorted(basis)}
    return out
