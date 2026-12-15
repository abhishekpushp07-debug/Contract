"""R36 group 5: field diffs with locators, authority orders, classification, signed check, correction log."""
import re
import sqlite3

from v3.r36.core import Queue, Rejected, key, normal_date, sha

LAYOUT = {"font", "page_order", "header", "logo", "spacing", "footer"}


class DiffLog:
    """R36.21 Diff rows keyed by lot and field; old and new values each carry a separate source locator."""

    def __init__(self):
        self.rows = {}

    def record(self, tender, lot, field, prior, proposed):
        for side, value in (("prior", prior), ("proposed", proposed)):
            if not value.get("locator"):
                raise Rejected(f"missing_{side}_locator", lot=lot, field=field)
        if prior["locator"] == proposed["locator"]:
            raise Rejected("locators_not_independent", lot=lot, field=field)
        row = {"tender": tender, "lot": lot, "field": field,
               "prior": {"value": prior["value"], "locator": prior["locator"]},
               "proposed": {"value": proposed["value"], "locator": proposed["locator"]}}
        self.rows[(tender, lot, field)] = row
        return row


def link_order(extension, orders):
    """R36.22 An extension links to the issuer order matching authority, tender ID and order reference."""
    exact = [o for o in orders if (o["authority"], o["tender"], o["ref"]) ==
             (extension["authority"], extension["tender"], extension["order_ref"])]
    if len(exact) == 1:
        return {"extension": extension["id"], "order": exact[0]["id"], "locator": exact[0]["locator"]}
    if exact:
        raise Rejected("order_not_unique", extension=extension["id"])
    if any((o["authority"], o["ref"]) == (extension["authority"], extension["order_ref"]) for o in orders):
        raise Rejected("order_tender_mismatch", extension=extension["id"])
    raise Rejected("order_not_found", extension=extension["id"])


def classify(revision, rules, alerts=None):
    """R36.23 Label a revision administrative or material and say whether the closing moved earlier or later."""
    alerts = alerts if alerts is not None else Queue()
    changed = sorted(revision["changes"])
    material = [name for name in changed if name not in LAYOUT]
    direction, alert = None, None
    if "closing" in revision["changes"]:
        old, new = (normal_date(v, rules)["value"] for v in revision["changes"]["closing"])
        direction = "shortened" if new < old else "extended" if new > old else "unchanged"
        if direction != "unchanged":
            identity = [revision["tender"], revision["id"], old, new]
            alerts.add("deadline_" + direction, identity, tender=revision["tender"], revision=revision["id"],
                       before=old, after=new)
            alert = key("deadline_" + direction, identity)
    return {"revision": revision["id"], "class": "material" if material else "administrative",
            "material_fields": material, "deadline": direction, "alert": alert}


PASSAGE = re.compile(r"extended\s+(?:up\s*to|till|until)\s+(?P<date>[0-9A-Za-z ,.:-]+?)\s*\.?\s*$", re.I | re.M)


def check_signed_extension(order_bytes, pin, reconstructed, rules):
    """R36.24 Compare the pinned order's deadline passage with the reconstructed extension."""
    if sha(order_bytes) != pin:
        raise Rejected("order_not_pinned")
    match = PASSAGE.search(order_bytes.decode("utf-8"))
    if match is None:
        raise Rejected("deadline_passage_missing")
    signed = normal_date(match["date"], rules)
    ours = normal_date(reconstructed, rules)
    if (signed["value"], signed["precision"]) != (ours["value"], ours["precision"]):
        raise Rejected("extension_mismatch", signed=signed["value"], reconstructed=ours["value"])
    return {"pin": pin, "passage": match.group(0).strip(), "signed": signed["value"], "reconstructed": ours["value"]}


class CorrectionLog:
    """R36.25 Upsert by issuer, tender and official correction identity; each observation logged separately."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(
            "CREATE TABLE changes (id TEXT PRIMARY KEY, issuer TEXT, tender TEXT, official TEXT, body TEXT);"
            "CREATE TABLE observations (change TEXT REFERENCES changes(id), url TEXT, observed_at TEXT, body TEXT,"
            " UNIQUE (change, url, observed_at, body));")

    def upsert(self, correction, url, observed_at):
        ident = key("change", correction["issuer"], correction["tender"], correction["official_id"])
        body = sha(correction["body"])
        with self.db:
            row = self.db.execute("SELECT body FROM changes WHERE id = ?", (ident,)).fetchone()
            if row and row[0] != body:
                raise Rejected("same_identity_different_content", official=correction["official_id"])
            new_change = row is None
            if new_change:
                self.db.execute("INSERT INTO changes VALUES (?, ?, ?, ?, ?)", (ident, correction["issuer"],
                                correction["tender"], correction["official_id"], body))
            cur = self.db.execute("INSERT OR IGNORE INTO observations VALUES (?, ?, ?, ?)",
                                  (ident, url, observed_at, body))
        return {"change": ident, "new_change": new_change, "new_observation": cur.rowcount == 1}

    def counts(self):
        return {"changes": self.db.execute("SELECT COUNT(*) FROM changes").fetchone()[0],
                "observations": self.db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]}

    def observations(self, change):
        return [list(r) for r in self.db.execute(
            "SELECT url, observed_at FROM observations WHERE change = ? ORDER BY observed_at, url", (change,))]


def public_claims(proposals, orders, log, claims=None, held=None):
    """R36-5 Only a located diff tied to the exact tender's authority order may become a public claim."""
    claims = claims if claims is not None else Queue()
    held = held if held is not None else Queue()
    for p in proposals:
        try:
            link = link_order(p["extension"], orders)
            row = log.record(p["tender"], p["lot"], p["field"], p["prior"], p["proposed"])
        except Rejected as refused:
            held.add("held_difference", [p["id"], refused.reason], proposal=p["id"], reason=refused.reason)
            continue
        claims.add("public_claim", [p["id"], row, link["order"]], proposal=p["id"], tender=p["tender"],
                   lot=p["lot"], field=p["field"], before=row["prior"], after=row["proposed"], order=link)
    return claims, held
