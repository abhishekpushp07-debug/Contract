"""B24 group 3 (West Bengal): dated host migration, printed citations, local buyers, copy joins and language copies."""
from v3.b24.common import Rejected, day, digit_scripts, fold_digits, host, printed_date, ref_key, scoped_key


# ---------------------------------------------------------------- B24.11
def host_assignments(order):
    """B24.11 Dated host moves for exactly the authorities named in the migration order."""
    return {"order": order["id"],
            "moves": {auth: {"from": host(order["from"]), "to": host(order["to"]), "cutover": cutover}
                      for auth, cutover in sorted(order["authorities"].items())}}


def check_hosts(notices, assignments, current_hosts):
    """B24.11 Compare each notice date to its own authority's cutover; authorities outside the order stay put."""
    out, counts = [], {}
    for notice in sorted(notices, key=lambda n: (n["authority"], n["dated"], n["id"])):
        auth = notice["authority"]
        move = assignments["moves"].get(auth)
        if move:
            expected = move["from"] if day(notice["dated"]) < day(move["cutover"]) else move["to"]
            basis = "order:%s" % assignments["order"]
        elif auth in current_hosts:
            expected, basis = host(current_hosts[auth]), "outside-order"
        else:
            raise Rejected("authority-host-unknown", authority=auth, notice=notice["id"])
        status = "consistent" if host(notice["url"]) == expected else "host-mismatch"
        out.append({"id": notice["id"], "authority": auth, "dated": notice["dated"], "expected": expected,
                    "basis": basis, "status": status})
        counts.setdefault(auth, {"consistent": 0, "host-mismatch": 0})[status] += 1
    return {"notices": out, "by_authority": counts}


# ---------------------------------------------------------------- B24.12
def cite_invitation(captures):
    """B24.12 The printed departmental reference stays the citation; each host's record ID goes in a linked table."""
    printed = sorted({ref_key(c["printed_ref"]) for c in captures})
    if len(printed) != 1:
        raise Rejected("printed-reference-conflict", refs=printed)
    signed = sorted({c["signed_digest"] for c in captures})
    if len(signed) != 1:
        raise Rejected("different-signed-documents", refs=printed)
    depts = sorted({c["dept"] for c in captures})
    links = sorted({(host(c["url"]), c["host_record_id"]) for c in captures})
    hosts = [h for h, _ in links]
    if len(hosts) != len(set(hosts)):
        raise Rejected("two-record-ids-on-one-host", ref=printed[0])
    return {"key": scoped_key("B24-WBINV", depts, printed[0]), "citation": printed[0], "dept": depts,
            "signed_digest": signed[0], "host_records": [{"host": h, "record_id": r} for h, r in links]}


# ---------------------------------------------------------------- B24.13
def irrigation_buyer(doc, offices):
    """B24.13 The signing office is the buyer; the scheme sponsor is stored beside it and never replaces it."""
    sig = doc.get("signatory") or {}
    if not sig.get("office_id"):
        raise Rejected("signatory-missing", ref=doc["ref"])
    if sig["office_id"] not in offices:
        raise Rejected("signatory-office-unknown", ref=doc["ref"], office=sig["office_id"])
    return {"ref": ref_key(doc["ref"]), "buyer": sig["office_id"], "buyer_kind": offices[sig["office_id"]],
            "sponsor": doc["scheme"]["sponsor"], "programme": doc["scheme"]["name"], "title": doc["title"]}


# ---------------------------------------------------------------- B24.14
def _title(text):
    return " ".join(text.casefold().split())


def join_copies(signed, copies):
    """B24.14 Join copies to signed notices by issuing organisation and full ID; titles are compared afterwards."""
    index = {}
    for notice in signed:
        index[(notice["org_id"], ref_key(notice["ref"]))] = {"notice": notice["id"], "org_id": notice["org_id"],
                                                              "ref": ref_key(notice["ref"]), "title": notice["title"],
                                                              "copies": []}
    unjoined = []
    for copy in sorted(copies, key=lambda c: c["id"]):
        target = index.get((copy["org_id"], ref_key(copy["ref"])))
        if target is None:
            unjoined.append(copy["id"])
            continue
        target["copies"].append({"copy": copy["id"], "board": copy["board"],
                                 "title_matches": _title(copy["title"]) == _title(target["title"])})
    notices = sorted(index.values(), key=lambda n: n["notice"])
    return {"notices": notices, "unjoined": unjoined, "buyers": sorted({n["org_id"] for n in notices})}


# ---------------------------------------------------------------- B24.15
def merge_language_copies(files):
    """B24.15 One dated change per original ID, amendment number and printed issue date; upload time is ignored."""
    changes = {}
    for f in files:
        key = (ref_key(f["original"]), int(fold_digits(f["amendment_no"])), printed_date(f["issued_on"]))
        change = changes.setdefault(key, {"original": key[0], "amendment": key[1], "dated": key[2], "files": []})
        change["files"].append({"lang": f["lang"], "file": f["file"], "uploaded_at": f["uploaded_at"],
                                "printed": f["issued_on"], "scripts": digit_scripts(f["issued_on"])})
    out = []
    for key in sorted(changes):
        change = changes[key]
        change["files"].sort(key=lambda x: (x["lang"], x["file"]))
        change["languages"] = sorted({x["lang"] for x in change["files"]})
        out.append(change)
    return out


# ---------------------------------------------------------------- B24-3
def group_check(order, notices, current_hosts, captures_by_notice, signed, copies, offices, docs):
    """B24-3 Two buyers with the same project title stay two notices, two citations and two buyers."""
    hosts = check_hosts(notices, host_assignments(order), current_hosts)
    citations = {nid: [cite_invitation(caps)["citation"], cite_invitation(caps)["key"]]
                 for nid, caps in sorted(captures_by_notice.items())}
    joined = join_copies(signed, copies)
    buyers = {d["ref"]: irrigation_buyer(d, offices)["buyer"] for d in docs}
    return {"host_status": {n["id"]: n["status"] for n in hosts["notices"]}, "citations": citations,
            "notices": [(n["notice"], n["org_id"], len(n["copies"])) for n in joined["notices"]],
            "unjoined": joined["unjoined"], "buyers": sorted(set(joined["buyers"]) | set(buyers.values())),
            "titles": sorted({n["title"] for n in joined["notices"]})}
