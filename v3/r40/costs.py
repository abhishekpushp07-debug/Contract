"""R40 group 3 controls: cost accounting (requests and bytes, storage, OCR, model attempts, worker slots)."""
from .core import Rejected, sha, utc


class Interrupted(ConnectionError):
    """R40.11 A synthetic response stream stopped part-way through."""


def response(size, stop_after=None, chunk=256):
    """R40.11 Synthetic response body delivered in chunks; interrupted after `stop_after` bytes when given."""
    limit = size if stop_after is None else min(size, stop_after)
    sent = 0
    while sent < limit:
        n = min(chunk, limit - sent)
        sent += n
        yield bytes(n)
    if limit < size:
        raise Interrupted("synthetic interruption")


# R40.11 ------------------------------------------------------------------------------------------------------------
class TransferLedger:
    """R40.11 One attempt record per request with the bytes actually streamed, written in cleanup even on interruption."""

    def __init__(self):
        self.attempts = []

    def fetch(self, channel, attempt_id, chunks):
        received, outcome = 0, "interrupted"
        try:
            for part in chunks:
                received += len(part)
            outcome = "complete"
            return received
        finally:
            self.attempts.append({"channel": channel, "attempt": attempt_id, "bytes": received, "outcome": outcome})

    def totals(self):
        out = {}
        for a in self.attempts:
            row = out.setdefault(a["channel"], {"requests": 0, "bytes": 0})
            row["requests"] += 1
            row["bytes"] += a["bytes"]
        return out


def with_retries(ledger, channel, streams):
    """R40.11 Try each synthetic stream in order until one completes; every try is one request."""
    for n, chunks in enumerate(streams, 1):
        try:
            return ledger.fetch(channel, f"{channel}#{n}", chunks)
        except ConnectionError:
            continue
    raise Rejected("retries_exhausted", channel=channel)


# R40.12 ------------------------------------------------------------------------------------------------------------
class StorageAccount:
    """R40.12 Cumulative intake bytes kept apart from unique retained bytes that a valid reference still covers."""

    def __init__(self):
        self.intake_bytes, self.intake_files = 0, 0
        self.objects, self.refs = {}, {}

    def put(self, ref_id, data, keep_until):
        digest_ = sha(data)
        if ref_id in self.refs:
            if self.refs[ref_id]["object"] != digest_:
                raise Rejected("reference_conflict", ref=ref_id)
            return False
        self.intake_bytes += len(data)
        self.intake_files += 1
        self.objects[digest_] = len(data)
        self.refs[ref_id] = {"object": digest_, "keep_until": keep_until}
        return True

    def expire(self, ref_id, at):
        self.refs[ref_id]["keep_until"] = min(self.refs[ref_id]["keep_until"], at, key=utc)

    def report(self, as_of):
        live = {r["object"] for r in self.refs.values() if utc(r["keep_until"]) > utc(as_of)}
        return {"intake_bytes": self.intake_bytes, "intake_files": self.intake_files,
                "retained_bytes": sum(self.objects[o] for o in live), "retained_objects": len(live),
                "expired_objects": len(self.objects) - len(live)}


# R40.13 ------------------------------------------------------------------------------------------------------------
def revision_of(tender_id, pages):
    """R40.13 A notice revision is identified by its page bytes, never by the retrieval URL."""
    return f"{tender_id}@{sha(b''.join(sha(p).encode() for p in pages))[:16]}"


class OcrAccount:
    """R40.13 OCR pages and CPU charged to the changed revision; known page bytes are cache hits without a page charge."""

    def __init__(self, cpu_meter):
        self.cpu_meter = cpu_meter
        self.cache = set()
        self.totals = {}
        self.retrievals = []

    def process(self, tender_id, url, pages):
        revision = revision_of(tender_id, pages)
        self.retrievals.append({"revision": revision, "url": url})
        row = self.totals.setdefault(revision, {"pages": 0, "cpu_ms": 0, "cache_hits": 0})
        for page in pages:
            key = sha(page)
            if key in self.cache:
                row["cache_hits"] += 1
                continue
            self.cache.add(key)
            row["pages"] += 1
            row["cpu_ms"] += self.cpu_meter(page)
        return revision


# R40.14 ------------------------------------------------------------------------------------------------------------
class AssistLedger:
    """R40.14 Isolated model-attempt ledger: every attempt, failed or not, uses both allowances; spend ceiling is zero."""

    def __init__(self, per_revision=2, per_day=10, ceiling_inr=0):
        self.per_revision, self.per_day, self.ceiling_inr = per_revision, per_day, ceiling_inr
        self.used_revision, self.used_day = {}, {}
        self.spent_inr = 0
        self.attempts = []

    def attempt(self, revision, day, simulate, quote_inr=0):
        if self.used_revision.get(revision, 0) >= self.per_revision:
            raise Rejected("revision_allowance_exhausted", revision=revision)
        if self.used_day.get(day, 0) >= self.per_day:
            raise Rejected("daily_allowance_exhausted", day=day)
        if self.spent_inr + quote_inr > self.ceiling_inr:
            raise Rejected("spend_ceiling", ceiling_inr=self.ceiling_inr, quote_inr=quote_inr)
        self.used_revision[revision] = self.used_revision.get(revision, 0) + 1
        self.used_day[day] = self.used_day.get(day, 0) + 1
        outcome = simulate()
        self.attempts.append({"revision": revision, "day": day, "outcome": outcome, "cost_inr": 0})
        return outcome

    def state(self, revision, day):
        return {"revision": {"used": self.used_revision.get(revision, 0), "allowed": self.per_revision},
                "day": {"used": self.used_day.get(day, 0), "allowed": self.per_day},
                "spent_inr": self.spent_inr, "ceiling_inr": self.ceiling_inr}


# R40.15 ------------------------------------------------------------------------------------------------------------
class WorkerPool:
    """R40.15 Slots reserved for notice and amendment checks; optional OCR is paused once its own budget is spent."""

    CORE = ("notice", "amendment")

    def __init__(self, slots=4, reserved=2, ocr_pages=6, ocr_used=0):
        self.slots, self.reserved = slots, reserved
        self.ocr_pages, self.ocr_used = ocr_pages, ocr_used
        self.running, self.paused, self.waiting, self.log = {}, [], [], []

    def admit(self, job):
        if job["id"] in self.running:
            return "running"
        if job["queue"] in self.CORE:
            decision = "admitted" if len(self.running) < self.slots else "waiting"
        elif job["queue"] == "ocr":
            optional = sum(1 for j in self.running.values() if j["queue"] not in self.CORE)
            if self.ocr_used + job["pages"] > self.ocr_pages:
                decision = "paused:optional_budget_exhausted"
            elif optional >= self.slots - self.reserved:
                decision = "waiting:reserved_for_core"
            else:
                decision = "admitted"
                self.ocr_used += job["pages"]
        else:
            raise Rejected("unknown_queue", queue=job["queue"])
        if decision == "admitted":
            self.running[job["id"]] = job
        elif decision.startswith("paused"):
            self.paused.append(job["id"])
        else:
            self.waiting.append(job["id"])
        self.log.append([job["id"], decision])
        return decision

    def finish(self, job_id):
        self.running.pop(job_id)
