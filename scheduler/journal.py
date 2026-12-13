"""Optional private single-host serialization for multiple local callers."""
from contextlib import closing
import json
import sqlite3

from budget.model import digest, encode
from frontier.store import _file_id, _private_path
from policy.model import require

from .engine import claim_next


def append(path, steps, *, initial=None):
    """Create with a header once. Subsequent calls replay and append under the write lock."""
    path = _private_path(path)
    identity = _file_id(path)
    require(isinstance(steps, list) and steps, "Missing events")
    with closing(sqlite3.connect(path, timeout=15)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        require(_file_id(path) == identity, "Changed journal")
        if initial is not None:
            require(isinstance(initial, dict) and "steps" not in initial, "Supply a fresh header")
            require(not db.execute("SELECT 1 FROM sqlite_schema").fetchone(), "Journal already exists")
            db.execute("CREATE TABLE journal(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT, checksum TEXT)")
            panel = dict(initial, steps=[])
        else:
            require(db.execute("SELECT 1 FROM sqlite_schema WHERE type='table' AND name='journal'").fetchone(),
                    "Missing journal")
            body, checksum = db.execute("SELECT body,checksum FROM journal WHERE id=1").fetchone()
            panel = json.loads(body)
            require(checksum == digest(panel), "Inconsistent checkpoint")
        panel["steps"].extend(steps)
        result = claim_next(panel)
        db.execute("INSERT OR REPLACE INTO journal VALUES(1,?,?)", (encode(panel), digest(panel)))
        require(_file_id(path) == identity, "Changed journal")
    return result
