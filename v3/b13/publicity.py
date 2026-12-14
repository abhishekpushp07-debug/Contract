"""B13 group 3 controls: ad metadata, authority channels, solicitation records, issuing tiers and local-body samples."""
import re

from v3.b13.common import DIGITS, Rejected, fold, host, ref

CLAUSE = re.compile(r"(?:अंतिम तिथि|अन्तिम तिथि|last date (?:of|for) (?:bid )?submission|bids? (?:must|shall) reach)"
                    r"\D{0,40}?(\d{2})-(\d{2})-(\d{4})(\D{0,20}?)(\d{1,2}):(\d{2})\s*(am|pm|पूर्वाह्न|अपराह्न)?",
                    re.I)
HALF = re.compile(r"am|pm|पूर्वाह्न|अपराह्न", re.I)
PHYSICAL = re.compile(r"sealed|hard copy|registered post|by hand|मुहरबंद|हार्ड कॉपी", re.I)
ELECTRONIC = re.compile(r"ई-निविदा|e-?tender|online|electronically", re.I)


def ad_metadata(ad):
    """B13.11 Name release order, publication and reference dates; bid close comes only from a submission clause."""
    text = ad["text"].translate(DIGITS)
    found = CLAUSE.search(text)
    close = None
    if found:
        day, month, year, gap, hour, minute, half = found.groups()
        half = half or (HALF.search(gap).group(0) if HALF.search(gap) else None)
        hour = int(hour)
        if half and half.lower() in ("pm", "अपराह्न") and hour < 12:
            hour += 12
        close = "%s-%s-%sT%02d:%s" % (year, month, day, hour, minute)
    physical, electronic = bool(PHYSICAL.search(text)), bool(ELECTRONIC.search(text))
    mode = "physical" if physical and not electronic else "electronic" if electronic and not physical else "review"
    return {"id": ad["id"], "release_order": ad["release_order"], "publication_date": ad["publication"],
            "reference_date": ad["reference_date"], "reference": ad["reference"], "issuer_code": ad["issuer_code"],
            "bid_close": close, "bid_close_basis": "submission-clause" if close else "missing-submission-clause",
            "submission_mode": mode, "queue": {"physical": "sealed", "electronic": "electronic"}.get(mode, "review")}


def authority_channels(sites):
    """B13.12 Record homepage, archive and submission destinations per authority, or an explicit gap for each."""
    out, gaps = {}, []
    for code in sorted(sites):
        site, row = sites[code], {"gaps": []}
        for channel in ("homepage", "archive"):
            obs = site[channel]
            reason = "no-link" if not obs["url"] else None if obs["status"] == 200 else "http-%s" % obs["status"]
            row[channel] = None if reason else obs["url"]
            if reason:
                row["gaps"].append({"channel": channel, "reason": reason})
        notice = site.get("notice")
        reason = ("no-notice" if not notice else "notice-not-permitted" if not notice["permitted"] else
                  "no-submission-instruction" if not notice.get("submission") else None)
        row["submission"] = None if reason else {"notice": notice["url"], "destination": notice["submission"],
                                                  "host": host(notice["submission"])}
        if reason:
            row["gaps"].append({"channel": "submission", "reason": reason})
        gaps += [dict(g, authority=code) for g in row["gaps"]]
        out[code] = row
    return {"authorities": out, "gaps": gaps}


def solicitation_records(listings):
    """B13.13 Parent attachments on the cited solicitation number; a file citing another number is kept as an orphan."""
    records, orphans = {}, []
    for listing in sorted(listings, key=lambda r: r["listing"]):
        parent = ref(listing["solicitation"])
        record = records.setdefault(parent, {"listings": [], "roles": {}})
        record["listings"].append(listing["listing"])
        for item in listing["attachments"]:
            if ref(item["cites"]) != parent:
                orphans.append({"file": item["file"], "listing": listing["listing"], "cites": ref(item["cites"])})
                continue
            files = record["roles"].setdefault(item["role"], [])
            if item["file"] not in files:
                files.append(item["file"])
    return {"records": records, "orphans": orphans}


def assign_tiers(attachments, register):
    """B13.14 Assign each attachment by its signature block to a register office; the banner is recorded, not used."""
    signers = {}
    for entry in register["entries"]:
        for sign in entry["signers"]:
            signers.setdefault(fold(sign), []).append(entry)
    out = {}
    for item in sorted(attachments, key=lambda r: r["file"]):
        hits = signers.get(fold(item["signature"]), [])
        if len(hits) == 1:
            out[item["file"]] = {"office": hits[0]["id"], "tier": hits[0]["tier"], "basis": "signature",
                                 "banner": item["banner"], "register": register["edition"]}
        else:
            out[item["file"]] = {"office": None, "tier": "unresolved", "basis": "ambiguous" if hits else "no-signer",
                                 "banner": item["banner"], "register": register["edition"]}
    return out


def sample_local_bodies(register, notices, tiers):
    """B13.15 Draw one body per tier from the dated register and verify each against its own signed notice."""
    by_tier = {}
    for body in sorted(register["bodies"], key=lambda b: b["id"]):
        by_tier.setdefault(body["tier"], []).append(body["id"])
    sample = {}
    for tier in tiers:
        if not by_tier.get(tier):
            sample[tier] = {"body": None, "state": "tier-missing-in-register", "notice": None}
            continue
        body = by_tier[tier][0]
        own = [n for n in notices if n["body"] == body]
        signed = [n["id"] for n in own if n["signed_by"] == body]
        state = "verified" if signed else "signer-mismatch" if own else "missing-notice"
        sample[tier] = {"body": body, "state": state, "notice": signed[0] if signed else None,
                        "other_signers": sorted(n["signed_by"] for n in own if n["signed_by"] != body)}
    return {"register": {"edition": register["edition"], "date": register["date"]}, "sample": sample,
            "complete": all(s["state"] == "verified" for s in sample.values())}


def compare_sources(crosswalk, grant, logos, authority, ad):
    """B13-3 Compare a grant, an authority and an ad through their own citations; no pair is linked one-to-one by default."""
    grant_row = crosswalk["grants"][grant]
    logo = next((r for r in logos["logos"].values() if r["authority"] == authority), None)
    if logo is None:
        raise Rejected("unknown-authority", authority=authority)
    pairs = {
        "grant->department": {"linked": grant_row["status"] == "verified", "to": grant_row["dept"],
                              "basis": grant_row["order"]},
        "authority->department": {"linked": logo["state"] == "traced", "to": logo["parent"],
                                  "basis": (logo["citation"] or {}).get("edition")},
        "ad->authority": {"linked": ad["issuer_code"] == authority, "to": authority if ad["issuer_code"] == authority
                          else None, "basis": "ad-issuer" if ad["issuer_code"] == authority else None},
        "grant->authority": {"linked": False, "to": None, "basis": "no-documentary-link"},
        "grant->ad": {"linked": False, "to": None, "basis": "no-documentary-link"},
    }
    same = pairs["grant->department"]["to"] == pairs["authority->department"]["to"] and grant_row["dept"]
    siblings = sorted(r["authority"] for r in logos["logos"].values() if same and r["parent"] == grant_row["dept"])
    grants_same = sorted(c for c, r in crosswalk["grants"].items() if same and r["dept"] == grant_row["dept"])
    return {"pairs": pairs, "shared_department": grant_row["dept"] if same else None,
            "relation": "shared-department" if same else "no-shared-department",
            "department_authorities": siblings, "department_grants": grants_same}
