"""R34 Group 3 (other conditions): licences, EMD waivers, equipment and staff, joint ventures and checklists.

The `*_probe` helpers test rule structure on synthetic inputs only; they are never rendered on a card.
"""
from decimal import Decimal
import re

from v3.r34.core import COUNT, MONEY, Rejected, amount, fold, number

LICENCE = re.compile(r"\bshall hold an? (?P<cls>Class [IVX0-9]+) (?P<type>[a-z ]*?(?:registration|licence|license)) "
                     r"issued by the (?P<authority>Government of (?P<state>[A-Z][A-Za-z ]+?))(?=[.,;])")
EMD = re.compile(rf"\bEMD of (?P<token>{MONEY})")
WAIVER = re.compile(r"\b(?P<category>MSE|MSME|startup)s? bidders are exempt from (?:EMD|bid security)"
                    r"(?P<condition>\s+(?:on submission of|subject to|on production of)\s+(?:an? )?(?:valid )?"
                    r"(?P<evidence>[^.]+))?\.", re.I)
EQUIPMENT = re.compile(rf"\bshall (?P<modes>own or lease|lease or own|own or hire|own|lease) (?P<count>{COUNT}) "
                       rf"(?P<item>[a-z ]+?)\.", re.I)
STAFF = re.compile(r"\bshall deploy (?P<roles>.+?)\.", re.I)
ROLE = re.compile(rf"^(?P<count>{COUNT}) (?P<role>[a-z ]+)$", re.I)
LEAD = re.compile(r"\blead partner of a joint venture shall hold at least (?P<pct>[0-9]{1,3})% share", re.I)
GROUP = re.compile(r"\bjoint venture together shall meet the full (?P<what>[a-z ]+?) requirement", re.I)
ITEM = re.compile(r"\b(?P<modal>shall|must|may|should)(?P<neg>\s+not)?\s+(?:attend|submit|furnish|produce)\s+"
                  r"(?:the\s+|a\s+|an\s+)?(?P<item>[^.]*?\b(?:meeting|briefing|certificate))\b", re.I)


def strength(phrase):
    """R34.15/16 Obligation strength from the exact modal phrase."""
    words = fold(phrase).split()
    if words[-1] == "not":
        return "prohibited"
    return {"shall": "mandatory", "must": "mandatory", "should": "recommended",
            "may": "optional", "can": "optional"}.get(words[0], "unstated")


def licences(packet):
    """R34.11 Licence requirements indexed by jurisdiction, class and registration type, wording kept."""
    out = []
    for n in packet.numbers():
        for m in LICENCE.finditer(packet.text(n)):
            out.append({"id": f"oth.licence:{n}", "criterion": "other", "kind": "licence", "class": m["cls"],
                        "type": m["type"], "jurisdiction": m["state"], "authority": m["authority"],
                        "key": [m["state"], m["cls"], m["type"]], "wording": packet.text(n),
                        "source": packet.cite(n, m[0])})
    return out


def licence_probe(requirement, held):
    return [k for k in ("jurisdiction", "class", "type") if fold(held.get(k, "")) != fold(requirement[k])]


def bid_security(packet):
    """R34.12 EMD base amount with each waiver modelled as a conditional exception carrying its own evidence."""
    out = []
    for n in packet.numbers():
        text = packet.text(n)
        base = EMD.search(text)
        if not base:
            continue
        exceptions = [{"category": m["category"].upper(), "applies_to": "base", "state": "conditional",
                       "condition": (m["condition"] or "").strip() or None,
                       "evidence": [m["evidence"].strip()] if m["evidence"] else [],
                       "evidence_state": "stated" if m["evidence"] else "not_stated",
                       "source": packet.cite(n, m[0])} for m in WAIVER.finditer(text)]
        out.append({"id": f"oth.emd:{n}", "criterion": "other", "kind": "bid_security",
                    "base": amount(base["token"]), "exceptions": exceptions, "source": packet.cite(n)})
    return out


def waiver_line(rule):
    """R34.12 Display: the base amount, then every exemption with its category and evidence (or the gap)."""
    n = rule["source"]["clause"]
    parts = [f"EMD {rule['base']['token']} (clause {n})."]
    for ex in rule["exceptions"]:
        evidence = (f"with {', '.join(ex['evidence'])}" if ex["evidence"]
                    else "supporting evidence not stated; read the clause")
        parts.append(f"Exemption only for {ex['category']} bidders, {evidence} (clause {n}).")
    return " ".join(parts)


def resources(packet):
    """R34.13 Equipment as own/lease alternatives; staffing minima as a separate mandatory AND group."""
    equipment, staffing = [], []
    for n in packet.numbers():
        text = packet.text(n)
        for m in EQUIPMENT.finditer(text):
            modes = [w for w in fold(m["modes"]).split() if w != "or"]
            equipment.append({"id": f"oth.equipment:{n}", "group": "equipment", "op": "OR" if len(modes) > 1 else "ONE",
                              "item": fold(m["item"]), "count": number(m["count"]),
                              "branches": [{"mode": mode} for mode in modes], "source": packet.cite(n, m[0])})
        for m in STAFF.finditer(text):
            roles = []
            for part in re.split(r"\s+and\s+|,\s*", m["roles"]):
                r = ROLE.match(part.strip())
                if not r:
                    raise Rejected("unparsed_role", clause=n, text=part)
                roles.append({"role": fold(r["role"]), "count": number(r["count"])})
            staffing.append({"id": f"oth.staffing:{n}", "group": "staffing", "op": "AND", "mandatory": True,
                             "roles": roles, "source": packet.cite(n, m[0])})
    return {"equipment": equipment, "staffing": staffing}


def resources_probe(groups, example):
    equipment = {}
    for rule in groups["equipment"]:
        mode = example["equipment"].get(rule["item"])
        equipment[rule["item"]] = {"mode": mode, "held": mode in [b["mode"] for b in rule["branches"]]}
    missing = [r["role"] for rule in groups["staffing"] for r in rule["roles"]
               if example["staff"].get(r["role"], 0) < r["count"]]
    return {"equipment": equipment, "staffing": {"missing": missing, "complete": not missing}}


def joint_venture(packet):
    """R34.14 Share thresholds attached to a named party role, kept apart from obligations of the whole group."""
    out = []
    for n in packet.numbers():
        text = packet.text(n)
        lead, group = LEAD.search(text), GROUP.search(text)
        if lead or group:
            out.append({"id": f"oth.jv:{n}", "criterion": "other", "kind": "joint_venture",
                        "party_rules": [{"role": "lead partner", "min_share": lead["pct"]}] if lead else [],
                        "group_rules": [{"role": "joint venture", "obligation": fold(group["what"]),
                                         "scope": "together"}] if group else [],
                        "source": packet.cite(n)})
    return out


def jv_probe(rule, shares):
    party = [{"role": r["role"], "share": shares.get(r["role"]), "min_share": r["min_share"],
              "below": shares.get(r["role"]) is None or Decimal(shares[r["role"]]) < Decimal(r["min_share"])}
             for r in rule["party_rules"]]
    total = sum(Decimal(v) for v in shares.values())
    return {"party": party, "group": {"total_share": format(total, "f"),
                                      "obligations": [g["obligation"] for g in rule["group_rules"]]}}


def checklist(packet):
    """R34.15 Meetings and certificates paired with their governing modal; only compulsory ones are listed."""
    mandatory, other = [], []
    for n in packet.numbers():
        section = packet.clause(n)
        for m in ITEM.finditer(section["raw"], section["body_start"]):
            modal = [x for x in section["modalities"] if x["range"][0] == m.start("modal")]
            if len(modal) != 1:
                raise Rejected("modal_not_located", clause=n)
            item = " ".join(m["item"].split())
            entry = {"clause": n, "item": item,
                     "kind": "certificate" if item.casefold().endswith("certificate") else "meeting",
                     "phrase": modal[0]["text"], "strength": strength(modal[0]["text"]), "source": packet.cite(n)}
            (mandatory if entry["strength"] == "mandatory" else other).append(entry)
    return {"mandatory": mandatory, "not_mandatory": other}
