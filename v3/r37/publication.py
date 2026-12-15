"""R37 group 5 (consistent publication): revision+outbox commit, search refresh, tagged caches, display, surfaces."""
from datetime import datetime
from html.parser import HTMLParser
import json
import sqlite3

from v3.r37.core import IST, Rejected, utc


def local(text):
    """R37 Issuer-local minute (Asia/Kolkata, as in the archive) to an aware instant."""
    return datetime.fromisoformat(text).replace(tzinfo=IST)


class Interrupted(Exception):
    """R37.21 Injected failure that must take the same rollback path as a real error."""


class Store:
    """R37.21 Effective revision per (tender, lot) and its outbox event, written in one SQLite transaction."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("CREATE TABLE revisions (id TEXT PRIMARY KEY, tender TEXT NOT NULL, lot TEXT NOT NULL,"
                        " seq INTEGER NOT NULL, deadline TEXT, citation TEXT, predecessor TEXT, effective INTEGER NOT NULL,"
                        " flag TEXT)")
        self.db.execute("CREATE TABLE outbox (event TEXT PRIMARY KEY, revision TEXT NOT NULL REFERENCES revisions(id),"
                        " tender TEXT NOT NULL, lots TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0)")

    def __del__(self):
        self.db.close()

    def _tx(self, work):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            out = work()
            self.db.execute("COMMIT")
            return out
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def commit(self, rev, fault=None):
        """R37.21 Make `rev` effective and insert its event together; a fault leaves neither behind."""
        def work():
            if self.db.execute("SELECT 1 FROM revisions WHERE id=?", (rev["id"],)).fetchone():
                return "duplicate"
            prior = self.effective(rev["tender"], rev["lot"])
            if prior and prior["seq"] >= rev["seq"]:
                return "stale"
            self.db.execute("UPDATE revisions SET effective=0 WHERE tender=? AND lot=?", (rev["tender"], rev["lot"]))
            self.db.execute("INSERT INTO revisions VALUES (?,?,?,?,?,?,?,1,NULL)",
                            (rev["id"], rev["tender"], rev["lot"], rev["seq"], rev["deadline"], rev["citation"],
                             prior["id"] if prior else None))
            if fault == "before_outbox":
                raise Interrupted
            self.db.execute("INSERT INTO outbox (event, revision, tender, lots) VALUES (?,?,?,?)",
                            ("ev-" + rev["id"], rev["id"], rev["tender"], json.dumps([rev["lot"]])))
            return "committed"
        try:
            return self._tx(work)
        except Interrupted:
            return "rolled_back"

    def rollback(self, tender, lot, reason):
        """R37-exit Put one lot back on its earlier revision and mark that deadline as awaiting confirmation."""
        def work():
            cur = self.effective(tender, lot)
            if cur is None or cur["predecessor"] is None:
                raise Rejected("nothing_to_revert", tender=tender, lot=lot)
            self.db.execute("UPDATE revisions SET effective=0, flag=? WHERE id=?", ("reverted:" + reason, cur["id"]))
            self.db.execute("UPDATE revisions SET effective=1, flag='needs_confirmation' WHERE id=?", (cur["predecessor"],))
            self.db.execute("INSERT INTO outbox (event, revision, tender, lots) VALUES (?,?,?,?)",
                            ("revert-" + cur["id"], cur["predecessor"], tender, json.dumps([lot])))
            return cur["predecessor"]
        return self._tx(work)

    def _row(self, row):
        names = ("id", "tender", "lot", "seq", "deadline", "citation", "predecessor", "effective", "flag")
        return dict(zip(names, row)) if row else None

    def effective(self, tender, lot):
        return self._row(self.db.execute("SELECT * FROM revisions WHERE tender=? AND lot=? AND effective=1",
                                         (tender, lot)).fetchone())

    def revision(self, rid):
        return self._row(self.db.execute("SELECT * FROM revisions WHERE id=?", (rid,)).fetchone())

    def events(self, pending_only=False):
        sql = "SELECT rowid, event, revision, tender, lots, delivered FROM outbox"
        rows = self.db.execute(sql + (" WHERE delivered=0" if pending_only else "") + " ORDER BY rowid").fetchall()
        return [{"version": v, "event": e, "revision": r, "tender": t, "lots": json.loads(l), "delivered": d}
                for v, e, r, t, l, d in rows]

    def delivered(self, event):
        self._tx(lambda: self.db.execute("UPDATE outbox SET delivered=1 WHERE event=?", (event,)))

    def orphans(self):
        """R37.21 Events without a revision and revisions without an event (both must be empty)."""
        no_rev = self.db.execute("SELECT event FROM outbox WHERE revision NOT IN (SELECT id FROM revisions)").fetchall()
        no_event = self.db.execute("SELECT id FROM revisions WHERE id NOT IN (SELECT revision FROM outbox)").fetchall()
        return [r[0] for r in no_rev], [r[0] for r in no_event]


class SearchIndex:
    """R37.22 Search rows addressed by fixed tender/lot identifiers; an older revision never overwrites a newer one."""

    def __init__(self):
        self.rows = {}

    def snapshot(self):
        return {f"{t}/{p}": dict(row) for (t, p), row in sorted(self.rows.items())}

    def seed(self, tender, package, package_id, title):
        self.rows[(tender, package)] = {"tender": tender, "package": package, "package_id": package_id,
                                        "title": title, "deadline": None, "version": 0, "revision": None}

    def consume(self, store, event, fail=False):
        """R37.22 Apply an outbox event to each affected lot unless a newer event already reached that row."""
        rev = store.revision(event["revision"])
        out = []
        for lot in event["lots"]:
            row = self.rows.get((event["tender"], lot))
            if row is None:
                raise Rejected("unknown_package", tender=event["tender"], lot=lot)
            current = store.effective(event["tender"], lot)
            if fail:
                out.append((lot, "failed"))
            elif event["version"] <= row["version"] or current is None or current["id"] != rev["id"]:
                out.append((lot, "stale"))
            else:
                row.update(deadline=rev["deadline"], version=event["version"], revision=rev["id"], flag=current["flag"])
                out.append((lot, "upserted"))
        if not fail:
            store.delivered(event["event"])
        return out


class TaggedCache:
    """R37.23 Detail pages and query results tagged with the source revisions they were built from."""

    def __init__(self):
        self.entries, self.hits, self.builds = {}, 0, 0

    def get(self, name, build):
        if name in self.entries:
            self.hits += 1
            return self.entries[name]["value"]
        value, tags = build()
        self.builds += 1
        self.entries[name] = {"value": value, "tags": set(tags)}
        return value

    def expire(self, tags):
        gone = sorted(n for n, e in self.entries.items() if e["tags"] & set(tags))
        for n in gone:
            del self.entries[n]
        return gone


def on_committed(cache, store, event):
    """R37.23 A committed deadline event expires every entry built from the superseded revision."""
    rev = store.revision(event["revision"])
    return cache.expire({"rev:" + rev["predecessor"]} if rev["predecessor"] else set())


def show(moment_local, precision="minute"):
    d = datetime.fromisoformat(moment_local)
    if precision == "day":
        return d.strftime("%d %b %Y") + " (time not stated)"
    return d.strftime("%d %b %Y, %H:%M") + " IST"


def deadline_pair(effective, predecessor):
    """R37.24 Render the previous and revised deadlines with fixed labels, one timezone and matching precision."""
    if effective["predecessor"] != predecessor["id"]:
        raise Rejected("not_predecessor", effective=effective["id"], given=predecessor["id"])
    precision = "minute" if all("T" in r["deadline"] for r in (effective, predecessor)) else "day"
    return [{"label": "Previous deadline", "text": show(predecessor["deadline"], precision),
             "datetime": predecessor["deadline"], "revision": predecessor["id"]},
            {"label": "Revised deadline", "text": show(effective["deadline"], precision),
             "datetime": effective["deadline"], "revision": effective["id"]}]


def check_display(display, effective, predecessor):
    """R37.24 Each label must sit on its own revision's value; swapped or unlabelled pairs are refused."""
    labels = {row["label"]: row for row in display}
    if set(labels) != {"Previous deadline", "Revised deadline"}:
        return ["labels_missing"]
    problems = []
    if (labels["Previous deadline"]["datetime"], labels["Revised deadline"]["datetime"]) == \
            (effective["deadline"], predecessor["deadline"]):
        problems.append("labels_swapped")
    elif (labels["Previous deadline"]["datetime"], labels["Revised deadline"]["datetime"]) != \
            (predecessor["deadline"], effective["deadline"]):
        problems.append("values_mismatch")
    if len({row["text"].rsplit(" ", 1)[-1] for row in display if "(" not in row["text"]}) > 1:
        problems.append("mixed_timezones")
    return problems


class _Deadline(HTMLParser):
    """R37.25 Read the deadline <time datetime> in a 'deadline' block and the selected or labelled lot."""

    def __init__(self):
        super().__init__()
        self.depth, self.deadline, self.lot, self.work = 0, None, None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if self.depth:
            self.depth += 1
        elif "deadline" in classes:
            self.depth = 1
        if tag == "time" and self.depth and self.deadline is None:
            self.deadline = a.get("datetime")
        if tag == "button" and a.get("aria-pressed") == "true" and a.get("data-lot-id"):
            self.lot = a["data-lot-id"]
        if tag == "p" and "work-name" in classes:
            self.work = 1
        elif tag == "span" and self.work == 1:
            self.work = 2

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
        if tag in ("span", "p") and self.work:
            self.work = 0 if tag == "p" else 1

    def handle_data(self, data):
        if self.work == 2 and self.lot is None and data.strip().startswith("Lot "):
            self.lot = data.strip()[4:]


def read_surface(kind, payload):
    if kind == "api":
        lot, = payload["lots"]
        return {"lot": lot["id"], "deadline": lot.get("deadline")}
    parser = _Deadline()
    parser.feed(payload)
    return {"lot": parser.lot, "deadline": parser.deadline}


def compare_surfaces(issuer, surfaces):
    """R37.25 Check the pinned issuer cutoff and lot scope against each public surface (api, card, detail)."""
    mismatches = []
    for name in ("api", "card", "detail"):
        got = read_surface(name, surfaces[name])
        for field in ("lot", "deadline"):
            if got[field] != issuer[field]:
                mismatches.append({"surface": name, "field": field, "expected": issuer[field], "got": got[field]})
    return {"issuer": issuer, "mismatches": mismatches, "agree": not mismatches}


def render(tender, lot, deadline, title="Synthetic lot"):
    """R37 Synthetic API/card/detail representations shaped like the archive pages (no app code involved)."""
    api = {"id": tender, "matchedLotId": lot, "lots": [{"id": lot, "deadline": deadline, "title": title}]}
    card = (f'<article class="result" data-tender-id="{tender}"><p class="work-name"><span>Lot {lot}</span> {title}</p>'
            f'<dl class="facts"><div class="deadline"><dt>Submission deadline</dt><dd><time datetime="{deadline}">'
            f'{show(deadline)}</time></dd></div></dl></article>')
    detail = (f'<div class="lot-switch"><button data-lot-id="{lot}" aria-pressed="true">Lot {lot}</button></div>'
              f'<dl class="facts"><div class="deadline"><dt>Submission deadline</dt><dd><time datetime="{deadline}">'
              f'{show(deadline)}</time></dd></div></dl>')
    return {"api": api, "card": card, "detail": detail}


def surface_state(store, index, tender, lot):
    """R37-5 Card (search row) and API (effective revision) may differ only while an outbox event is pending."""
    api = store.effective(tender, lot)
    card = index.rows[(tender, lot)]
    if api["deadline"] == card["deadline"]:
        return {"state": "consistent", "api": api["deadline"], "card": card["deadline"], "warning": None}
    pending = [e for e in store.events(pending_only=True) if e["tender"] == tender and lot in e["lots"]]
    if not pending:
        raise Rejected("silent_mismatch", tender=tender, lot=lot, api=api["deadline"], card=card["deadline"])
    return {"state": "index_pending", "api": api["deadline"], "card": card["deadline"],
            "warning": "Deadline update pending; check the detail page", "events": [e["event"] for e in pending]}


def closing_soon(store, keys, now, hours):
    """R37.23 Closing-soon query over effective revisions; tags cover every evaluated revision."""
    rows = [store.effective(t, l) for t, l in keys]
    hit = [f"{r['tender']}/{r['lot']}" for r in rows
           if r["deadline"] and 0 < (local(r["deadline"]) - utc(now)).total_seconds() <= hours * 3600]
    return hit, ["rev:" + r["id"] for r in rows]
