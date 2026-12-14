"""R35 group 2: eligible revisions counted once per business change, grouped by source and original IST day."""
from .core import Rejected, connect, digest, ist_day

BUSINESS = ("title", "closing", "bid_amount", "emd", "tender_fee", "status", "documents")

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS revisions (source TEXT NOT NULL, revision TEXT NOT NULL, notice TEXT NOT NULL,"
    " fingerprint TEXT NOT NULL, ist_day TEXT NOT NULL, first_seen TEXT NOT NULL, kind TEXT NOT NULL,"
    " PRIMARY KEY (source, revision))",
    "CREATE TABLE IF NOT EXISTS files (parent TEXT NOT NULL, sha256 TEXT NOT NULL, name TEXT NOT NULL,"
    " PRIMARY KEY (parent, sha256))",
    "CREATE TABLE IF NOT EXISTS polls (source TEXT, notice TEXT, poll_time TEXT, parser_build TEXT,"
    " location TEXT, revision TEXT, PRIMARY KEY (source, notice, poll_time, parser_build, location))",
    "CREATE TABLE IF NOT EXISTS retries (source TEXT, revision TEXT, attempt_at TEXT, charged_day TEXT NOT NULL,"
    " PRIMARY KEY (source, revision, attempt_at))",
)


def business_fingerprint(edition):
    """R35.07 Digest of the notice identity and business fields only (no poll time, location or parser build)."""
    fields = edition["fields"]
    return digest(dict(notice=edition["notice"], fields={k: fields[k] for k in BUSINESS if k in fields}))


class Eligibility:
    """R35.06-10 SQLite ledger of eligible revisions with a uniqueness constraint that survives replays."""

    def __init__(self, path):
        self.path = path
        with connect(path) as con:
            for statement in SCHEMA:
                con.execute(statement)

    def observe(self, edition):
        """R35.06 Record one observed edition; only a new business fingerprint becomes an eligible revision."""
        fingerprint = business_fingerprint(edition)
        revision = edition["notice"] + "@" + fingerprint[:16]
        source = edition["source"]
        with connect(self.path) as con:
            prior = con.execute("SELECT COUNT(*) FROM revisions WHERE source=? AND notice=? AND revision<>?",
                                (source, edition["notice"], revision)).fetchone()[0]
            counted = con.execute(
                "INSERT OR IGNORE INTO revisions VALUES (?, ?, ?, ?, ?, ?, ?)",
                (source, revision, edition["notice"], fingerprint, ist_day(edition["observed_at"]),
                 edition["observed_at"], "material_change" if prior else "new")).rowcount == 1
            for item in edition.get("attachments", ()):
                con.execute("INSERT OR IGNORE INTO files VALUES (?, ?, ?)", (revision, item["sha256"], item["name"]))
            con.execute("INSERT OR IGNORE INTO polls VALUES (?, ?, ?, ?, ?, ?)",
                        (source, edition["notice"], edition["poll_time"], edition["parser_build"],
                         edition["location"], revision))
            kind, day = con.execute("SELECT kind, ist_day FROM revisions WHERE source=? AND revision=?",
                                    (source, revision)).fetchone()
        return dict(revision=revision, counted=counted, kind=kind, ist_day=day)

    def day_of(self, source, revision):
        """R35.09 The persisted original IST day of a revision."""
        with connect(self.path) as con:
            row = con.execute("SELECT ist_day FROM revisions WHERE source=? AND revision=?",
                              (source, revision)).fetchone()
        if row is None:
            raise Rejected("unknown_revision", revision=revision)
        return row[0]

    def retry(self, source, revision, attempt_at):
        """R35.09 Charge a retry to the revision's stored IST day, never to the retry clock's day."""
        day = self.day_of(source, revision)
        with connect(self.path) as con:
            con.execute("INSERT OR IGNORE INTO retries VALUES (?, ?, ?, ?)", (source, revision, attempt_at, day))
        return day

    def retries(self):
        with connect(self.path) as con:
            return con.execute("SELECT source, revision, attempt_at, charged_day FROM retries ORDER BY 3").fetchall()

    def day_counts(self, day):
        """R35.08/10 Distinct eligible parents per source and a separate distinct service count for one IST day."""
        with connect(self.path) as con:
            sources = dict(con.execute(
                "SELECT r.source, COUNT(DISTINCT r.revision) FROM revisions r LEFT JOIN files f"
                " ON f.parent = r.revision WHERE r.ist_day=? GROUP BY r.source ORDER BY r.source", (day,)).fetchall())
            service = con.execute(
                "SELECT COUNT(*) FROM (SELECT revision, MIN(ist_day) AS first FROM revisions GROUP BY revision)"
                " WHERE first=?", (day,)).fetchone()[0]
        return dict(day=day, sources=sources, service=service)

    def files(self, revision):
        with connect(self.path) as con:
            return [r[0] for r in con.execute("SELECT name FROM files WHERE parent=? ORDER BY name", (revision,))]

    def polls(self):
        with connect(self.path) as con:
            return con.execute("SELECT COUNT(*) FROM polls").fetchone()[0]
