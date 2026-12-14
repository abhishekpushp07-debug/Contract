"""R29 group 3 (detail view): lot-preserving links, identity, dates, conflicts and return position."""
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

from v3.r29.core import Rejected


def detail_link(notice_id, lot_id):
    """R29.11 Detail link carrying the matched lot ID."""
    return f"/notice/{quote(notice_id, safe='')}?" + urlencode({"lot": lot_id})


def open_detail(href, notices):
    """R29.11/R29-3 Resolve the notice by exact ID and the lot within it; never fall back to another record."""
    parts = urlsplit(href)
    if not parts.path.startswith("/notice/"):
        raise Rejected("not_a_detail_link", href=href)
    notice_id = unquote(parts.path[len("/notice/"):])
    query = dict(parse_qsl(parts.query))
    by_id = {n["id"]: n for n in notices}
    notice = by_id.get(notice_id)
    if notice is None:
        return {"state": "notice_not_found", "requested": notice_id, "notice": None, "lot": None,
                "message": "This notice is not in the selected edition.",
                "search": "/?" + urlencode({"q": notice_id})}
    lots = {lot["id"]: lot for lot in notice["lots"]}
    wanted = query.get("lot")
    if wanted is not None and wanted not in lots:
        return {"state": "lot_not_found", "requested": wanted, "notice": notice_id, "lot": None,
                "message": "This lot is not in the notice.", "lots": sorted(lots)}
    lot = lots[wanted] if wanted is not None else lots[sorted(lots)[0]]
    return {"state": "open", "notice": notice_id, "lot": lot["id"], "title": lot["title"],
            "default_used": wanted is None}


def issuer_host_id(notice, registry, channel_register):
    """R29.12 Issuer from the authority record, host from the channel, tender number from the source record."""
    authority = registry.get(notice["authority"])
    channel = channel_register.get(notice["channel"])
    tender_id = notice.get("source_record", {}).get("tender_id")
    if authority is None:
        raise Rejected("unknown_issuer", notice=notice["id"])
    if channel is None:
        raise Rejected("unknown_host", notice=notice["id"])
    if not tender_id:
        raise Rejected("missing_tender_id", notice=notice["id"])
    return {"issuer": authority["name"], "host": channel["name"], "tender_id": tender_id}


def _dated(value):
    if value is None:
        return {"value": None, "precision": None, "text": "Unknown"}
    precision = "minute" if "T" in value else "day"
    return {"value": value, "precision": precision, "text": value.replace("T", " ") + (" IST" if "T" in value else "")}


def dates(notice, lot_id):
    """R29.13 Publication, submission start and close from three independent fields with their own precision."""
    lot = next((x for x in notice["lots"] if x["id"] == lot_id), None)
    if lot is None:
        raise Rejected("unknown_lot", lot=lot_id)
    closings = sorted({c["value"] for c in lot["closing"] if c["authoritative"]})
    return {"publication": _dated(notice.get("published")), "start": _dated(lot.get("start")),
            "closing": _dated(closings[0]) if len(closings) == 1 else
            {"value": None, "precision": None, "text": "Disputed" if closings else "Unknown"}}


def facts(rows):
    """R29.14 Group evidence values by field and lot; disagreeing values stay listed with their sources."""
    grouped = {}
    for row in rows:
        grouped.setdefault((row["field"], row["lot"]), []).append(row)
    out = {}
    for (field, lot), values in sorted(grouped.items()):
        currencies = {v["currency"] for v in values}
        if len(currencies) > 1:
            raise Rejected("currency_mismatch", field=field, lot=lot)
        distinct = sorted({v["value"] for v in values})
        listed = [{"value": v["value"], "source": v["source"]} for v in values]
        out[f"{field}:{lot}"] = ({"status": "agreed", "value": distinct[0], "values": listed}
                                 if len(distinct) == 1 else
                                 {"status": "disputed", "value": None, "values": listed,
                                  "flag": f"{len(distinct)} different {field} values; resolution pending"})
    return out


class ReturnPosition:
    """R29.15 Save page cursor, focused notice and scroll offset; restore only after that page's cards mount."""

    def __init__(self):
        self.saved = None
        self.pending = None

    def open(self, cursor, notice_id, scroll):
        self.saved = {"cursor": cursor, "focus": notice_id, "scroll": scroll}
        return dict(self.saved)

    def back(self):
        if self.saved is None:
            raise Rejected("nothing_to_restore")
        self.pending = dict(self.saved)
        return {"state": "waiting", "cursor": self.pending["cursor"]}

    def mounted(self, cursor, card_ids):
        """A page of cards finished mounting; restore if it is the saved page and holds the focused card."""
        if self.pending is None:
            return {"state": "idle"}
        if cursor != self.pending["cursor"] or self.pending["focus"] not in card_ids:
            return {"state": "waiting", "cursor": self.pending["cursor"], "ignored": cursor}
        restored, self.pending = self.pending, None
        return {"state": "restored", "focus": restored["focus"], "scroll": restored["scroll"],
                "cursor": restored["cursor"]}
