"""Bind each page lookup to one checked local object and reader review."""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from hashlib import sha256
import json

from budget.model import digest, fields, number
from identity.model import MAX_INPUT, encode, key
from ingestion import replay as route
from policy.model import require
from transfers.stream import CAP, _blocks, unpack

from .layout import arrange, locate, margin_keys
from .syntax import Document

_active = ContextVar("pdftext", default=None)


def _checked_json(value):
    data = encode(value).encode()
    require(len(data) <= MAX_INPUT, "Input exceeds bound")
    return json.loads(data)


class Reader:
    """Read-only local PDF session. A digest alone can never select another binding."""
    def __init__(self, source, version="B"):
        require(version in ("A", "B"), "Unknown extractor version")
        source = _checked_json(source)
        result = route(source)
        require(len(result["decisions"]) == len(result["observations"]) == 1, "Use one source and detector")
        decision, report = result["decisions"][0], result["observations"][0]
        require(decision["reader"] == "pdf" and decision["reader_review"] == "current" and
                not decision["missing_permissions"] and "pdf" in result["reader_grants"][0]["readers"],
                "PDF unavailable or review missing")
        self._jobs = {}
        for job in result["jobs"]:
            expected = "done" if job["reader"] == "review" else "queued"
            require(job["state"] == expected, "Page work unavailable or manual review pending")
            for page in job["pages"]:
                self._jobs[page] = job
        self._count = decision["page_count"]
        require(set(self._jobs) == set(range(1, self._count+1)), "Incomplete page authorization")
        file = source["file"]
        if "body_b64" in file:
            body = unpack(file["body_b64"], CAP)
        else:
            blocks = file["transfer"]["steps"][-1]["response"]["chunks"]
            body = b"".join(data for _, data in _blocks(blocks))
        self._hash = sha256(body).hexdigest()
        require(self._hash == decision["sha256"] == report["original_sha256"], "Wrong PDF bytes")
        self._version = version
        self._scope = dict(identity=result["identity"], route=report["route"]["scope"],
                           binding=report["binding"], transfer_reference=report["transfer_reference"],
                           observed=result["as_of"], reader_grant=result["reader_grants"][0],
                           jobs=result["jobs"], inspection_warnings=report["file"]["warnings"],
                           name=file["name"], decision_id=decision["decision_id"])
        self._scope_id = key("pdf", self._hash, self._scope)
        self._doc = Document(body, report["file"]["pages"])
        self._margins = None
        self._budget = result["limits"]["page_budget"]

    @property
    def sha256(self):
        return self._hash

    @property
    def scope(self):
        return deepcopy(self._scope)

    @property
    def page_count(self):
        return self._count

    @property
    def version(self):
        return self._version

    @property
    def tasks(self):
        # Retain the routing job boundaries even when text and scan work interleave.
        result = []
        for page, job in sorted(self._jobs.items()):
            if not result or result[-1]["job_id"] != job["job_id"] or len(result[-1]["pages"]) == self._budget:
                result.append(dict(job_id=job["job_id"], pages=[]))
            result[-1]["pages"].append(page)
        return result

    def _margin_index(self):
        if self._margins is None:
            self._margins = Counter()
            for task in self.tasks:
                for n in task["pages"]:
                    record = self._doc.read(n)
                    self._margins.update({item for _, item in margin_keys(record)})
        return self._margins

    def extract_page(self, hash, page):
        require(hash == self._hash, "Different PDF digest")
        number(page, self._count)
        record = self._doc.read(page)
        record.update(hash=hash, scope_id=self._scope_id, job_id=self._jobs[page]["job_id"])
        counts = self._margin_index() if any(margin_keys(record)) else Counter()
        return deepcopy(arrange(record, self._version, counts))

    def quote(self, hash, page, text, occurrence=1):
        return locate(self.extract_page(hash, page), text, occurrence)

    def reopen(self, locator):
        """Resolve the reference again, including stream, selected characters and both rectangles."""
        fields(locator, "hash scope_id page object_id version rotation crop label printed_label text "
                        "occurrence search_space search_range rectangles")
        resolved = self.quote(locator["hash"], locator["page"], locator["text"], locator["occurrence"])
        require(encode(locator) == encode(resolved), "Altered page locator")
        return resolved

    def resume(self, db, pin=None, *, after_commit=None):
        """Append missing leaves to a dedicated SQLite connection and return the verified prefix.

        On restart provide the last independently saved pin. A callback can save each pin
        and interrupt immediately after a transaction. Only one writer per connection.
        """
        require(not db.in_transaction, "Use a dedicated connection")
        session = digest([self._scope_id, self._version, self._count])
        db.execute("CREATE TABLE IF NOT EXISTS pdf_pages (n INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        saved = []
        digest_so_far = session
        for n, raw in db.execute("SELECT n, payload FROM pdf_pages ORDER BY n"):
            require(n == len(saved)+1 <= self._count and isinstance(raw, str) and len(raw) <= 1_000_000,
                    "Invalid checkpoint sequence")
            value = json.loads(raw)
            require(encode(value) == raw, "Invalid checkpoint encoding")
            digest_so_far = digest([digest_so_far, n, raw])
            saved.append(value)
        require(pin == (digest_so_far if saved else None), "Stale or unbound checkpoint")
        committed = len(saved)
        for task in self.tasks:
            for n in task["pages"]:
                if n <= committed:
                    continue
                record = self.extract_page(self._hash, n)
                raw = encode(record)
                require(len(raw) <= 1_000_000, "Page record exceeds bound")
                with db:
                    db.execute("INSERT INTO pdf_pages VALUES (?, ?)", (n, raw))
                digest_so_far = digest([digest_so_far, n, raw])
                saved.append(record)
                if after_commit:
                    after_commit(n, digest_so_far)
        return dict(pages=saved, checkpoint=digest_so_far, resumed_after=committed,
                    written=list(range(committed+1, self._count+1)))


@contextmanager
def bind(source, version="B"):
    reader = Reader(source, version)
    token = _active.set(reader)
    try:
        yield reader
    finally:
        _active.reset(token)


def extract_page(hash, page):
    reader = _active.get()
    require(reader is not None, "Bind verified PDF evidence first")
    return reader.extract_page(hash, page)
