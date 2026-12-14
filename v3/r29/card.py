"""R29 group 2 (tender card): identity, places, evidenced amounts, disputed deadlines and check times."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from v3.r29.core import Rejected, rupees

IST = ZoneInfo("Asia/Kolkata")
CHECK_TYPES = ("invitation", "attachment", "amendment")


def identity(notice, registry):
    """R29.06 Raw source reference beside the canonical department label, keyed by notice ID."""
    authority = registry.get(notice["authority"])
    if authority is None:
        raise Rejected("unknown_department", notice=notice["id"])
    return {"key": notice["id"], "reference": notice["reference"], "department": authority["name"],
            "heading": f"{notice['reference']} · {authority['name']}"}


def result_cards(notices, registry):
    """R29.06 One card per notice ID; a shared reference never merges two notices."""
    cards = {}
    for n in notices:
        if n["id"] in cards:
            raise Rejected("duplicate_notice_id", notice=n["id"])
        cards[n["id"]] = identity(n, registry)
    return cards


def places(notice, lot_id, registry, channel_register, districts):
    """R29.07 Issuing office, confirmed worksite and bidding portal bound to separate fields of one lot."""
    lot = _lot(notice, lot_id)
    if lot["site_confirmed"] and lot["district"] in districts:
        state, district = districts[lot["district"]]
        worksite = f"{district}, {state}"
    else:
        worksite = "Worksite not confirmed"
    portal = channel_register.get(lot["portal"] or notice["channel"])
    if portal is None:
        raise Rejected("unknown_portal", lot=lot_id)
    issuer = registry[notice["authority"]]
    return {"lot": lot_id, "issuer": f"{issuer['name']} · {issuer['office']}", "worksite": worksite,
            "portal": {"name": portal["name"], "url": portal["url"]}}


def amount_field(name, amount):
    """R29.08 One amount with its own evidence locator; a missing value or evidence is marked, never ₹0."""
    value, evidence = amount.get("value"), amount.get("evidence")
    if value is None:
        return {"name": name, "value": None, "text": "Not stated", "evidence": None, "state": "missing"}
    if not evidence or not evidence.get("locator"):
        return {"name": name, "value": None, "text": "Unverified · no evidence", "evidence": None,
                "state": "unevidenced"}
    if amount.get("currency") != "INR":
        raise Rejected("currency_not_inr", field=name)
    return {"name": name, "value": value, "text": rupees(value), "state": "zero" if value == 0 else "known",
            "evidence": f"{evidence['label']} · {evidence['locator']}"}


def amounts(notice, lot_id):
    lot = _lot(notice, lot_id)
    return {"estimate": amount_field("Estimated value", lot["estimate"]),
            "emd": amount_field("Bid deposit (EMD)", lot["emd"])}


def _utc(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc)


def deadline(notice, lot_id, now):
    """R29.09 Unresolved authoritative closing-time conflicts are listed with the official link; no countdown."""
    lot = _lot(notice, lot_id)
    authoritative = [c for c in lot["closing"] if c["authoritative"]]
    values = sorted({c["value"] for c in authoritative})
    listed = [{"value": c["value"], "source": c["source"], "dated": c["dated"]}
              for c in sorted(authoritative, key=lambda c: (c["dated"], c["value"]))]
    if not values:
        return {"state": "unknown", "values": [], "official": notice["official_url"], "countdown": None}
    if len(values) > 1:
        return {"state": "disputed", "values": listed, "official": notice["official_url"], "countdown": None,
                "text": "Closing time disputed · check the official notice"}
    closes = datetime.fromisoformat(values[0]).replace(tzinfo=IST)
    left = closes - _utc(now)
    hours = int(left.total_seconds() // 3600)
    countdown = "Closed" if hours < 0 else f"{hours // 24} days {hours % 24} h left"
    return {"state": "single", "values": listed, "official": notice["official_url"], "countdown": countdown}


def check_times(log):
    """R29.10 Latest successful check per source and check type, each with its own timestamp."""
    latest = {}
    for row in log:
        if row["type"] not in CHECK_TYPES:
            raise Rejected("unknown_check_type", value=row["type"])
        if not row["ok"]:
            continue
        key = (row["source"], row["type"])
        if key not in latest or _utc(row["at"]) > _utc(latest[key]):
            latest[key] = row["at"]
    sources = sorted({s for s, _ in latest})
    return {s: {t: latest.get((s, t)) for t in CHECK_TYPES} for s in sources}


def card(notice, lot_id, registry, channel_register, districts, now):
    """R29-2 A complete card for one matched lot (identity, places, amounts, deadline)."""
    view = dict(identity(notice, registry), lot=lot_id)
    view.update(places=places(notice, lot_id, registry, channel_register, districts), amounts=amounts(notice, lot_id),
                deadline=deadline(notice, lot_id, now))
    return view


def card_text(view):
    """R29-2 The visible amount lines of a card."""
    return [f"{f['name']}: {f['text']}" + (f" ({f['evidence']})" if f["evidence"] else "")
            for f in view["amounts"].values()]


def _lot(notice, lot_id):
    for lot in notice["lots"]:
        if lot["id"] == lot_id:
            return lot
    raise Rejected("unknown_lot", notice=notice["id"], lot=lot_id)
