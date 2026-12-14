"""R34 Group 2 (turnover): governed threshold, fiscal periods, test operators, proof documents and printed scale.

`probe` and `proof_probe` check rule structure on synthetic figures only; they are never rendered on a card.
"""
from datetime import date
from decimal import Decimal
import re

from v3.r34.core import COUNT, MONEY, Rejected, amount, fold, number

PREDICATE = re.compile(r"\bturnover\b", re.I)
GOVERNED = re.compile(rf"\b(?:shall be at least|shall not be less than|not less than|at least|minimum of)\s+"
                      rf"(?P<token>{MONEY})", re.I)
YEARS = re.compile(rf"\blast (?P<n>{COUNT}) (?:completed )?financial years\b", re.I)
EXPLICIT = re.compile(r"\b(20[0-9]{2})-([0-9]{2})\b")
REFERENCE = re.compile(r"\breference date (?P<d>[0-9]{2})\.(?P<m>[0-9]{2})\.(?P<y>[0-9]{4})", re.I)
PROOF = re.compile(r"\bturnover shall be certified by an? (?P<issuer>chartered accountant|statutory auditor)"
                   r"(?: in (?P<form>Form [A-Z0-9-]+))?", re.I)
LABELS = {"average": "Average annual turnover", "each_year": "Annual turnover in each year",
          "total": "Total turnover"}


def operator(text):
    """R34.08 Average, each-year and total are distinct operators; two at once is ambiguous."""
    found = [name for name, pattern in (("average", r"\baverage\b"),
                                         ("each_year", r"\bin each of\b|\beach (?:financial )?year\b"),
                                         ("total", r"\b(?:total|cumulative|aggregate)\b")) if re.search(pattern, text, re.I)]
    return found[0] if len(found) == 1 else ("ambiguous" if found else "unstated")


def threshold(packet, n):
    """R34.06 The amount governed by the turnover predicate, with its clause span; earlier amounts are ignored."""
    text = packet.text(n)
    predicate = PREDICATE.search(text)
    if not predicate:
        raise Rejected("no_turnover_predicate", clause=n)
    m = GOVERNED.search(text, predicate.end())
    years = YEARS.search(text)
    rule = {"id": f"fin.turnover:{n}", "criterion": "turnover", "operator": operator(text),
            "years": number(years["n"]) if years else None, "clause_source": packet.cite(n)}
    if not m:
        return dict(rule, state="unknown", amount=None, span=None, source=packet.cite(n))
    return dict(rule, state="resolved", amount=amount(m["token"]), span=[m.start("token"), m.end("token")],
                source=packet.cite(n, m["token"]))


def _label(year):
    return f"{year}-{(year + 1) % 100:02d}"


def periods(packet, rule, reference_clause):
    """R34.07 Explicit April-March periods; the assessment reference date is kept in its own field."""
    m = REFERENCE.search(packet.text(reference_clause))
    if not m:
        raise Rejected("reference_date_missing", clause=reference_clause)
    ref = date(int(m["y"]), int(m["m"]), int(m["d"]))
    explicit = EXPLICIT.findall(packet.text(rule["source"]["clause"]))
    if explicit:
        starts, basis = [int(a) for a, b in explicit if (int(a) + 1) % 100 == int(b)], "explicit"
    else:
        current = ref.year if ref.month >= 4 else ref.year - 1  # financial year containing the reference date
        starts, basis = [current - k for k in range(rule["years"], 0, -1)], "completed_before_reference"
    return {"basis": basis,
            "periods": [{"label": _label(y), "start": f"{y}-04-01", "end": f"{y + 1}-03-31"} for y in starts],
            "reference_date": {"date": ref.isoformat(), "source": packet.cite(reference_clause, m[0])}}


def probe(rule, frame, sample):
    """R34.08 Apply the rule's own operator over exactly the required years; a missing year stays unknown."""
    labels = [p["label"] for p in frame["periods"]]
    missing = [y for y in labels if y not in sample]
    out = {"rule": rule["id"], "operator": rule["operator"], "years": labels, "missing": missing, "below": []}
    if missing or rule["state"] != "resolved" or rule["operator"] not in LABELS:
        return dict(out, outcome="unknown")
    values = [Decimal(amount(sample[y])["decimal"]) for y in labels]
    limit = Decimal(rule["amount"]["decimal"])
    if rule["operator"] == "average":
        measured = sum(values) / len(values)
        reached = measured >= limit
    elif rule["operator"] == "total":
        measured = sum(values)
        reached = measured >= limit
    else:
        measured = min(values)
        out["below"] = [y for y, v in zip(labels, values) if v < limit]
        reached = not out["below"]
    return dict(out, measured=format(measured.normalize(), "f"), outcome="reached" if reached else "not_reached")


def proofs(packet, rules):
    """R34.09 Proof clauses that name the turnover predicate, linked to the turnover rules by rule ID."""
    out = []
    for n in packet.numbers():
        m = PROOF.search(packet.text(n))
        if m:
            out.append({"id": f"fin.proof:{n}", "links": sorted(r["id"] for r in rules), "evidence": "certificate",
                        "issuer": fold(m["issuer"]), "form": m["form"], "source": packet.cite(n)})
    return out


def proof_probe(requirement, offered):
    """R34.09 Fields of an offered document that differ from the linked proof requirement."""
    return [k for k in ("evidence", "issuer", "form") if requirement[k] is not None and offered.get(k) != requirement[k]]


def card_amount(rule):
    """R34.10 The card shows the printed token; the scaled decimal is a separate comparison field."""
    if rule["state"] != "resolved":
        return {"display": None, "unknown": "threshold not located in the cited clause",
                "clause": rule["source"]["clause"]}
    a = rule["amount"]
    years = f", last {rule['years']} completed financial years" if rule["years"] else ""
    return {"display": f"{LABELS.get(rule['operator'], 'Turnover')}{years}: {a['token']}",
            "token": a["token"], "currency": a["currency"], "scale": a["scale"], "compare": a["decimal"],
            "clause": rule["source"]["clause"]}
