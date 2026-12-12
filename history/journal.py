"""Staged page reads, contiguous checkpoints and the source-scoped projection."""
from datetime import UTC, datetime
from hashlib import sha256
import json

from cadence.core import code, count
from frontier.model import parse_time, stamp
from policy.model import fields, require, rows
from .plan import day, flag


def publication(value):
    """Return original precision and the earliest and latest possible UTC dates."""
    require(isinstance(value, str), "Invalid publication")
    if len(value) == 7:
        from calendar import monthrange
        first = day(value + "-01")
        last = first.replace(day=monthrange(first.year, first.month)[1])
        return "month", first, last
    if len(value) == 10:
        return "day", day(value), day(value)
    instant = stamp(parse_time(value))
    date = datetime.fromisoformat(instant).astimezone(UTC).date()
    return "instant", date, date


def notice(item):
    fields(item, "id published revision kind", "deadline")
    code(item["id"])
    count(item["revision"], 1)
    require(item["kind"] in ("notice", "extension", "amendment"), "Invalid notice kind")
    if "deadline" in item:
        parse_time(item["deadline"])
    precision, first, last = publication(item["published"])
    return dict(item, precision=precision, day=None if precision == "month" else str(first)), first, last


class Journal:
    """Use one local SQLite transaction per page, including its revision links."""

    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE versions (
                id TEXT, revision INTEGER, body TEXT NOT NULL, live INTEGER NOT NULL,
                PRIMARY KEY (id,revision)
            );
            CREATE TABLE links (
                part INTEGER, id TEXT, PRIMARY KEY (part,id)
            );
            CREATE TABLE pages (
                part INTEGER, page INTEGER, digest TEXT NOT NULL, last_id INTEGER,
                PRIMARY KEY (part,page)
            );
            CREATE TABLE checkpoints (
                part INTEGER PRIMARY KEY, cursor INTEGER NOT NULL, last_id INTEGER
            );
        """)

    def remember(self, row, part=None):
        key = row["id"], row["revision"]
        body = json.dumps(row, sort_keys=True)
        old = self.db.execute("SELECT body FROM versions WHERE id=? AND revision=?", key).fetchone()
        require(not old or old[0] == body, "Conflicting revision")
        self.db.execute("""
            INSERT INTO versions VALUES (?,?,?,?)
            ON CONFLICT (id,revision) DO UPDATE SET live=max(live,excluded.live)
        """, (*key, body, part is None))
        if part is not None:
            self.db.execute("INSERT OR IGNORE INTO links VALUES (?,?)", (part, key[0]))

    def records(self):
        by_id = {}
        for key, body, live in self.db.execute("SELECT id,body,live FROM versions ORDER BY id,revision"):
            line = by_id.setdefault(key, dict(id=key, archive_only=True, revisions=[]))
            line["archive_only"] &= not live
            line["revisions"].append(json.loads(body))
        return list(by_id.values())

    def progress(self, part):
        return self.db.execute("SELECT cursor,last_id FROM checkpoints WHERE part=?", (part,)).fetchone() or (0, None)

    def commit(self, part, number, digest, kept, last_id, crash):
        with self.db:
            for row in kept:
                self.remember(row, part)
            if crash:
                raise InterruptedError("Page interrupted before commit")
            self.db.execute("INSERT INTO pages VALUES (?,?,?,?)", (part, number, digest, last_id))
            cursor, stable = self.progress(part)
            while True:
                found = self.db.execute("SELECT last_id FROM pages WHERE part=? AND page=?",
                                        (part, cursor + 1)).fetchone()
                if found is None:
                    break
                if found[0] is not None:
                    stable = found[0]
                cursor += 1
            self.db.execute("INSERT OR REPLACE INTO checkpoints VALUES (?,?,?)", (part, cursor, stable))


class Reader:
    """Process ordered observations for one partition. A repeat is a new source read."""

    def __init__(self, plan, journal, window, part, sample):
        self.plan, self.store, self.window, self.part = plan, journal, window, part
        self.total = count(sample["page_count"], 1)
        self.reported = count(sample["reported"])
        require(self.total <= 100000, "Excessive page count")
        self.reads, self.markers, self.problems = [], {}, []
        self.spent = 0
        self.crashed = self.repeated = False
        self.stopped = False

    def eligible(self, size):
        return size <= self.plan.limit - self.spent

    def select(self, raw):
        kept, stable, uncertain, boundary = [], None, False, 0
        w = self.window
        for item in rows(raw, "rows"):
            row, first, last = notice(item)
            if last < w.query_start:
                continue
            if first >= w.end:
                # Only an inclusive source can return the exact next midnight.
                require(self.plan.inclusive and first == w.end and row["precision"] == "instant"
                        and stamp(parse_time(row["published"])) == f"{w.end}T00:00:00Z",
                        "Unexpected publication beyond the window")
                boundary += 1
                continue
            if first < w.query_start or last >= w.end:
                uncertain = True
                continue
            if w.first_id is not None:
                value = row["id"]
                require(value.isascii() and value.isdecimal() and str(int(value)) == value,
                        "Use canonical numeric stable IDs")
                number = int(value)
                require(w.first_id <= number < w.after_id and (stable is None or number > stable),
                        "Outside stable ID partition or unordered IDs")
                stable = number
            kept.append(row)
        return kept, stable, uncertain, boundary

    def bind(self, read, evidence):
        read["evidence"] = code(evidence)

    def observe(self, attempt):
        fields(attempt, "page rows bytes evidence", "crash restart")
        page, size = count(attempt["page"], 1), count(attempt["bytes"], 1)
        crash, restart = flag(attempt.get("crash", False)), flag(attempt.get("restart", False))
        require(page <= self.total, "Invalid page number")
        cursor, last = self.store.progress(self.part)
        read = dict(page=page, before=cursor, after=cursor, bytes=size)
        self.reads.append(read)
        if not self.eligible(size):
            read["result"] = "deferred"
            self.stopped = True
            self.problems.append("byte_limit")
            return
        if restart or self.crashed:
            read["resume_at"] = max(1, cursor)
            require(page == read["resume_at"], "Resume requires checkpoint revalidation")
        self.spent += size
        self.bind(read, attempt["evidence"])
        kept, stable, uncertain, boundary = self.select(attempt["rows"])
        if boundary:
            read["excluded_midnight"] = boundary
        digest = sha256(json.dumps(attempt["rows"], sort_keys=True).encode()).hexdigest()
        read.update(accepted=len(kept), excluded=len(attempt["rows"]) - len(kept), sha256=digest)
        if page in self.markers:
            require(not crash, "Cannot interrupt staging on a comparison")
            self.crashed = False
            if digest != self.markers[page]:
                read.update(result="boundary_changed", recheck=page)
                self.stopped = True
                self.problems.append("pagination_changed")
            else:
                read["result"] = "confirmed"
                self.repeated = page == self.total and cursor == self.total
            return
        if stable is not None:
            require(page == cursor + 1 and (last is None or int(kept[0]["id"]) > last),
                    "Stable cursor would regress or skip a page")
        try:
            self.store.commit(self.part, page, digest, kept, stable, crash)
        except InterruptedError:
            self.crashed = True
            read.update(result="rolled_back", staged=len(kept))
            return
        if uncertain and "ambiguous_date" not in self.problems:
            self.problems.append("ambiguous_date")
        self.crashed = self.repeated = False
        self.markers[page] = digest
        read.update(result="committed", after=self.store.progress(self.part)[0])

    def complete(self, problems):
        return not problems

    def result(self):
        cursor, last = self.store.progress(self.part)
        ids = [r[0] for r in self.store.db.execute("SELECT id FROM links WHERE part=? ORDER BY id", (self.part,))]
        problems = list(self.problems)
        if self.crashed:
            problems.append("interrupted")
        if cursor != self.total:
            problems.append("missing_pages")
        if not self.repeated:
            problems.append("boundary_unconfirmed")
        if self.reported != len(ids):
            problems.append("count_mismatch")
        return dict(reads=self.reads, spent=self.spent, cursor=cursor, last_id=last,
                    markers=sorted(self.markers), expected_pages=self.total, reported=self.reported,
                    unique=len(ids), difference=self.reported - len(ids), problems=problems,
                    complete=self.complete(problems),
                    resume_at=(self.reads[-1].get("recheck") if "pagination_changed" in problems
                               else max(1, cursor))), set(ids)
