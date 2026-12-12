"""Short-lived reductions with an auditable link to the preceding limit."""
from policy.model import require
from .model import SECOND, code, number

TABLE = """CREATE TABLE changes (
    version INTEGER PRIMARY KEY, host TEXT NOT NULL, at_us INTEGER NOT NULL,
    action TEXT NOT NULL, per_minute INTEGER NOT NULL, previous INTEGER REFERENCES changes,
    actor TEXT NOT NULL, reason TEXT NOT NULL, deadline INTEGER
)"""


def install(db, plan, now):
    for host, limits in plan["hosts"].items():
        db.execute("""INSERT INTO changes(host,at_us,action,per_minute,actor,reason)
                      VALUES (?,?,'install',?,'system','plan')""", (host, now, limits["per_minute"]))


def latest(db, host):
    return db.execute("SELECT * FROM changes WHERE host=? ORDER BY version DESC LIMIT 1",
                      (host,)).fetchone()


def _predecessor(db, row):
    prior = db.execute("""SELECT * FROM changes WHERE host=? AND version<?
                          ORDER BY version DESC LIMIT 1""", (row["host"], row["version"])).fetchone()
    if row["action"] == "install":
        require(prior is None and row["previous"] is None, "Unexpected initial version")
    else:
        require(prior and prior["version"] == row["previous"], "Broken limit history")
    return prior


def _append(db, host, now, action, limit, previous, actor, reason, deadline=None):
    db.execute("""INSERT INTO changes(host,at_us,action,per_minute,previous,actor,reason,deadline)
                  VALUES (?,?,?,?,?,?,?,?)""", (host, now, action, limit, previous, actor, reason, deadline))
    return dict(latest(db, host))


def reduce_limit(db, host, now, limit, actor, reason, seconds):
    current = latest(db, host)
    require(current["action"] != "reduce", "Active override")
    number(limit, current["per_minute"] - 1)
    until = now + number(seconds, 86400) * SECOND
    return _append(db, host, now, "reduce", limit, current["version"], code(actor), code(reason), until)


def rollback(db, host, now, version, actor, reason):
    current = latest(db, host)
    require(current["action"] == "reduce" and current["version"] == number(version, 2**63 - 1),
            "No matching override")
    prior = _predecessor(db, current)
    return _append(db, host, now, "restore", prior["per_minute"], version, code(actor), code(reason))


def expire(db, now):
    due = db.execute("""SELECT * FROM changes AS c WHERE c.deadline<=? AND NOT EXISTS
                        (SELECT 1 FROM changes WHERE previous=c.version) ORDER BY version""", (now,)).fetchall()
    for row in due:
        prior = _predecessor(db, row)
        yield _append(db, row["host"], now, "restore", prior["per_minute"],
                      row["version"], "system", "expired")


def history(db, host, after):
    number(after, 2**63 - 1, minimum=0)
    result = []
    for row in db.execute("""SELECT * FROM changes WHERE host=? AND version>?
                             ORDER BY version LIMIT 100""", (host, after)):
        _predecessor(db, row)
        result.append(dict(row))
    return result
