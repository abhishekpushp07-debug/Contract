"""R35 group 3: daily AI allowances per source and for the service, reserved atomically before any attempt."""
import sqlite3

from .core import Rejected, connect, dispatch

TARGET_DIVISOR = 10  # target: assisted revisions at most 10 percent
CAP_PERCENT = 15  # hard ceiling: floor(15% x eligible)
SERVICE = "*"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS counters (scope TEXT NOT NULL, key TEXT NOT NULL, day TEXT NOT NULL,"
    " eligible INTEGER NOT NULL, reserved INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (scope, key, day))",
    "CREATE TABLE IF NOT EXISTS reservations (revision TEXT PRIMARY KEY, source TEXT NOT NULL, day TEXT NOT NULL,"
    " state TEXT NOT NULL CHECK (state IN ('reserved', 'charged')), at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS attempts (call TEXT PRIMARY KEY, revision TEXT NOT NULL, outcome TEXT NOT NULL)",
)


def hard_cap(eligible):
    """R35.12 Integer ceiling floor(15 x eligible / 100); six gives zero and one hundred gives fifteen."""
    if type(eligible) is not int or eligible < 0:
        raise Rejected("bad_eligible_count", eligible=eligible)
    return CAP_PERCENT * eligible // 100


def target_breach(assisted, eligible):
    """R35.11 The 10 percent target is breached when ten times the assisted count exceeds eligible revisions."""
    return TARGET_DIVISOR * assisted > eligible


class Allowances:
    """R35.13-15 Source and service day counters plus one reservation per revision, in one SQLite file."""

    def __init__(self, path, timeout=5.0):
        self.path, self.timeout = path, timeout
        with connect(path) as con:
            for statement in SCHEMA:
                con.execute(statement)

    def load_day(self, counts):
        """R35.10 Store eligible denominators from the eligibility ledger (source rows and one service row)."""
        rows = [("source", s, n) for s, n in counts["sources"].items()] + [("service", SERVICE, counts["service"])]
        with connect(self.path) as con:
            for scope, key, eligible in rows:
                con.execute("INSERT INTO counters (scope, key, day, eligible) VALUES (?, ?, ?, ?) ON CONFLICT"
                            " (scope, key, day) DO UPDATE SET eligible=excluded.eligible",
                            (scope, key, counts["day"], hard_int(eligible)))

    @staticmethod
    def _read(con, scope, key, day):
        try:
            return con.execute("SELECT eligible, reserved FROM counters WHERE scope=? AND key=? AND day=?",
                               (scope, key, day)).fetchone()
        except sqlite3.Error:
            return None

    def reserve(self, revision, source, day, at, between=None):
        """R35.12-15 Check both limits and insert one reservation inside a single write transaction."""
        con = sqlite3.connect(self.path, timeout=self.timeout, isolation_level=None)
        try:
            try:
                con.execute("BEGIN IMMEDIATE")  # the write lock is taken before either counter is read
            except sqlite3.OperationalError:
                return dict(reserved=False, new=False, reason="ledger_busy")
            try:
                if con.execute("SELECT 1 FROM reservations WHERE revision=?", (revision,)).fetchone():
                    con.execute("COMMIT")
                    return dict(reserved=True, new=False, reason="already_reserved")
                order = (("source", source), ("service", SERVICE))  # fixed order: source row, then service row
                rows = {}
                for scope, key in order:
                    rows[scope] = self._read(con, scope, key, day)
                    if rows[scope] is None:
                        con.execute("ROLLBACK")
                        return dict(reserved=False, new=False, reason=scope + "_counter_unavailable")
                for scope, _ in order:
                    eligible, reserved = rows[scope]
                    if reserved >= hard_cap(eligible):
                        con.execute("ROLLBACK")
                        return dict(reserved=False, new=False, reason=scope + "_cap_reached", cap=hard_cap(eligible))
                if between is not None:
                    between()  # test hook: a competing request runs while this transaction holds the lock
                for scope, key in order:
                    con.execute("UPDATE counters SET reserved = reserved + 1 WHERE scope=? AND key=? AND day=?",
                                (scope, key, day))
                con.execute("INSERT INTO reservations VALUES (?, ?, ?, 'reserved', ?)", (revision, source, day, at))
                con.execute("COMMIT")
                return dict(reserved=True, new=True, reason=None)
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise
        finally:
            con.close()

    def attempt(self, revision, call, dispatcher, request):
        """R35.14 Commit the first-attempt charge before dispatch; record the outcome separately from usage."""
        with connect(self.path) as con:
            row = con.execute("SELECT state FROM reservations WHERE revision=?", (revision,)).fetchone()
            if row is None:
                raise Rejected("no_reservation", revision=revision)
            con.execute("UPDATE reservations SET state='charged' WHERE revision=?", (revision,))
            try:
                con.execute("INSERT INTO attempts VALUES (?, ?, 'dispatching')", (call, revision))
            except sqlite3.IntegrityError:
                raise Rejected("duplicate_call", call=call) from None
        try:
            outcome = dispatch(dispatcher, request)
        except Rejected:
            outcome = "refused"
        with connect(self.path) as con:
            con.execute("UPDATE attempts SET outcome=? WHERE call=?", (outcome, call))
        return outcome

    def release(self, revision):
        """R35.14 Only a never-attempted reservation can be returned; a charged attempt keeps its allowance."""
        with connect(self.path) as con:
            row = con.execute("SELECT source, day, state FROM reservations WHERE revision=?", (revision,)).fetchone()
            if row is None:
                raise Rejected("no_reservation", revision=revision)
            source, day, state = row
            if state == "charged":
                raise Rejected("charged_attempt_kept", revision=revision)
            con.execute("DELETE FROM reservations WHERE revision=?", (revision,))
            for scope, key in (("source", source), ("service", SERVICE)):
                con.execute("UPDATE counters SET reserved = reserved - 1 WHERE scope=? AND key=? AND day=?",
                            (scope, key, day))

    def usage(self, day):
        with connect(self.path) as con:
            rows = con.execute("SELECT scope, key, eligible, reserved FROM counters WHERE day=? ORDER BY 1, 2",
                               (day,)).fetchall()
        return {(scope + ":" + key if scope == "source" else "service"): dict(eligible=e, reserved=r, cap=hard_cap(e))
                for scope, key, e, r in rows}

    def flags(self, day):
        """R35.11 Levels whose assisted count breaches the 10 percent target (a warning, not a block)."""
        return [level for level, row in self.usage(day).items() if target_breach(row["reserved"], row["eligible"])]

    def reservations(self, day=None):
        with connect(self.path) as con:
            query = "SELECT revision, source, day, state FROM reservations"
            rows = con.execute(query + (" WHERE day=?" if day else "") + " ORDER BY revision",
                               (day,) if day else ()).fetchall()
        return rows

    def attempts(self):
        with connect(self.path) as con:
            return con.execute("SELECT call, revision, outcome FROM attempts ORDER BY call").fetchall()


def hard_int(value):
    if type(value) is not int or value < 0:
        raise Rejected("bad_eligible_count", eligible=value)
    return value
