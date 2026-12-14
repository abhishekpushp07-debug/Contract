"""B20 group 5 (regional): Hindi references and lakh values, coverage by state, omissions, cross-state keys, gaps."""
import re
from decimal import Decimal

from values.fields import normalize
from v3.b20.common import Rejected, comparison, digits, fold

_UNITS = (("करोड़", "crore"), ("करोड", "crore"), ("लाख", "lakh"))
_REF = re.compile(r"(\d+/\d{4}-\d{2})")


def read_amount(raw):
    """B20.21 Read a Devanagari or ASCII rupee amount exactly; lakh and crore move the decimal point, never round."""
    text = raw
    for word, unit in _UNITS:
        text = text.replace(word, unit)
    read = normalize(text, "estimate", "hi-IN" if re.search("[०-९]", text) else "en-IN")
    if read["state"] != "number":
        raise Rejected("unreadable-amount", raw=raw, warnings=read["warnings"])
    return {"source": raw, "rupees": read["amount"], "unit": read["unit"]}


def read_reference(raw):
    """B20.21 Transliterate reference digits one by one so leading zeros survive."""
    m = _REF.search(digits(raw))
    if not m:
        raise Rejected("unreadable-reference", raw=raw)
    return {"source": raw, "ref": comparison(m[1])}


def hindi_vs_official(records):
    """B20.21 Compare each Hindi edition's reference and rupee value with its official original."""
    out = {}
    for r in sorted(records, key=lambda r: r["id"]):
        hi_ref, hi_amt = read_reference(r["hindi"]["ref"]), read_amount(r["hindi"]["amount"])
        of_ref, of_amt = read_reference(r["official"]["ref"]), read_amount(r["official"]["amount"])
        out[r["id"]] = {"ref": hi_ref["ref"], "ref_source": hi_ref["source"], "rupees": hi_amt["rupees"],
                        "amount_source": hi_amt["source"], "unit": hi_amt["unit"],
                        "ref_match": hi_ref["ref"] == of_ref["ref"], "amount_match": hi_amt["rupees"] == of_amt["rupees"]}
    return out


def _ratio(num, den):
    return format((num / den).quantize(Decimal("0.0001")), "f") if den else None


def coverage_rates(sample, matched_ids):
    """B20.22 Weighted matched/sampled rates by state and type over the frozen sample; denominators never shrink."""
    cells = {}
    ids = set()
    for row in sample:
        if row["id"] in ids:
            raise Rejected("duplicate-sample-row", id=row["id"])
        ids.add(row["id"])
        c = cells.setdefault(f'{row["state"]}|{row["type"]}', {"sampled": Decimal(0), "matched": Decimal(0), "rows": 0})
        c["sampled"] += Decimal(row["weight"])
        c["rows"] += 1
        if row["id"] in matched_ids:
            c["matched"] += Decimal(row["weight"])
    unknown = sorted(set(matched_ids) - ids)
    if unknown:
        raise Rejected("match-outside-sample", ids=unknown)
    return {k: {"rows": c["rows"], "sampled": format(c["sampled"], "f"), "matched": format(c["matched"], "f"),
                "rate": _ratio(c["matched"], c["sampled"])} for k, c in sorted(cells.items())}


def omission_sample(sample, feed):
    """B20.23 Count independently pre-selected local keys with no feed record of the same issuer and reference."""
    if not sample["selected_at"] < feed["read_at"]:
        raise Rejected("sample-not-independent", selected_at=sample["selected_at"], read_at=feed["read_at"])
    present = {(fold(r["issuer"]), comparison(r["ref"])) for r in feed["rows"]}
    titles = {fold(r["title"]) for r in feed["rows"]}
    omitted, near = [], []
    for k in sorted(sample["keys"], key=lambda k: (k["district"], k["ref"])):
        if (fold(k["issuer"]), comparison(k["ref"])) not in present:
            omitted.append(f'{k["issuer"]}|{k["ref"]}')
            if fold(k["title"]) in titles:
                near.append(f'{k["issuer"]}|{k["ref"]}')
    return {"sample": len(sample["keys"]), "omissions": len(omitted), "omitted": omitted,
            "title_only_lookalikes": near, "feed_rows": len(feed["rows"])}


def record_key(n):
    return "|".join((n["state"], fold(n["buyer"]), n["fy"], comparison(digits(n["serial"]))))


def cross_state_records(notices):
    """B20.24 Prefix buyer, fiscal year and serial with the issuing state before treating notices as copies."""
    records = {}
    for n in sorted(notices, key=lambda n: (n["state"], n["serial"], n["host"])):
        r = records.setdefault(record_key(n), {"state": n["state"], "buyer": n["buyer"], "fy": n["fy"],
                                               "serial": digits(n["serial"]), "title": n["title"], "hosts": []})
        if n["host"] not in r["hosts"]:
            r["hosts"].append(n["host"])
    return {"count": len(records), "records": records}


def gap_breakdown(sample_weights, misses):
    """B20.25 One primary channel per miss; channel weight over the state's disclosed sample weight, reconciled."""
    states = {}
    for s, w in sorted(sample_weights.items()):
        states[s] = {"denominator": Decimal(w), "missed": Decimal(0), "by_channel": {}, "unassigned": []}
    for m in sorted(misses, key=lambda m: m["id"]):
        st = states.get(m["state"])
        if st is None:
            raise Rejected("state-without-denominator", miss=m["id"], state=m["state"])
        w = Decimal(m["weight"])
        st["missed"] += w
        if len(m["primary_channels"]) != 1:
            st["unassigned"].append({"id": m["id"], "weight": m["weight"], "reason": "not-exactly-one-primary-channel",
                                     "channels": sorted(m["primary_channels"])})
            continue
        ch = m["primary_channels"][0]
        st["by_channel"][ch] = st["by_channel"].get(ch, Decimal(0)) + w
    out = {}
    for s, st in states.items():
        assigned = sum(st["by_channel"].values(), Decimal(0))
        unassigned = sum((Decimal(u["weight"]) for u in st["unassigned"]), Decimal(0))
        out[s] = {"denominator": format(st["denominator"], "f"), "missed_weight": format(st["missed"], "f"),
                  "miss_rate": _ratio(st["missed"], st["denominator"]),
                  "by_channel": {ch: {"weight": format(w, "f"), "share": _ratio(w, st["denominator"])}
                                 for ch, w in sorted(st["by_channel"].items())},
                  "unassigned": st["unassigned"], "reconciles": assigned + unassigned == st["missed"]}
    return out


def full_value_check(records, notices):
    """B20-5 Hindi numerals keep the full amount and serial zeros through comparison and record keys."""
    compared = hindi_vs_official(records)
    keyed = cross_state_records(notices)
    return {"compared": compared, "all_match": all(v["ref_match"] and v["amount_match"] for v in compared.values()),
            "records": keyed["count"], "serials": sorted(r["serial"] for r in keyed["records"].values())}
