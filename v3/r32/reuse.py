"""R32 group 5: extraction cache keyed by digest and parser output version, with work accounting."""
from io import BytesIO
import json

from .core import Rejected, digest, sha

READ_CHUNK = 4096


class Parser:
    """R32.21 A parser release; `output_version` changes only when its output can differ."""

    def __init__(self, name, version, run, *, output_version=None, output_options=()):
        self.name, self.version, self.run = name, version, run
        self.output_version = output_version or version
        self.output_options = tuple(sorted(output_options))


def cache_key(content_sha, parser, options):
    """R32.21 Key = content digest + parser name + output version + options that change output."""
    used = {k: options.get(k) for k in parser.output_options}
    return digest(dict(sha256=content_sha, parser=parser.name, output_version=parser.output_version,
                       options=used))


class ExtractionCache:
    """R32.21 Plain key-value cache that counts every lookup."""

    def __init__(self):
        self.entries = {}
        self.lookups = 0

    def get(self, key):
        self.lookups += 1
        return self.entries.get(key)

    def put(self, key, entry):
        self.entries.setdefault(key, entry)

    def evict(self, key):
        return self.entries.pop(key, None)


class CountingStream:
    """R32.24 Wrap an input stream and count the bytes actually handed to the parser."""

    def __init__(self, raw):
        self.raw, self.count = raw, 0

    def read(self, n=-1):
        block = self.raw.read(n)
        self.count += len(block)
        return block


def read_all(stream):
    parts = []
    while block := stream.read(READ_CHUNK):
        parts.append(block)
    return b"".join(parts)


def measured_run(stream, work, clock):
    """R32.24 Run `work(stream)`; bytes read and monotonic elapsed time are flushed in cleanup."""
    counter = CountingStream(stream)
    record = dict(status="running", reason=None)
    start = clock()
    result = None
    try:
        result = work(counter)
        record["status"] = "done"
    except (OSError, ValueError) as failure:  # read aborts, rejections and parser holds
        reason = getattr(failure, "reason", type(failure).__name__)
        why = getattr(failure, "detail", {}).get("why")
        record.update(status="aborted", reason=f"{reason}:{why}" if why else reason)
    finally:
        record.update(bytes_read=counter.count, seconds=round(clock() - start, 6))
    return result, record


class Extractions:
    """R32.22-25 Authorise first, then reuse a compatible extract or run one measured extraction."""

    def __init__(self, store, cache, clock, *, open_stream=None):
        self.store, self.cache, self.clock = store, cache, clock
        self.open_stream = open_stream or (lambda data: BytesIO(data))
        self.extractions = 0
        self.measurements = []
        self.links = {}
        self.denials = []

    def extract(self, source_id, parser, options, now):
        decision = self.store.decide(source_id, "process", now)
        if not decision["allowed"]:  # checked before any cache lookup or text is returned
            self.denials.append(decision)
            raise Rejected("processing_not_permitted", source_id=source_id, why=decision["reason"])
        ref = self.store.refs[source_id]
        key = cache_key(ref["sha256"], parser, options)
        hit = self.cache.get(key)
        if hit is not None:
            return dict(hit, cached=True)
        data = self.store.verified(ref["policy"], ref["sha256"])
        output, record = measured_run(self.open_stream(data),
                                      lambda stream: parser.run(read_all(stream), options), self.clock)
        record.update(key=key, sha256=ref["sha256"], parser=parser.name, parser_version=parser.version)
        self.measurements.append(record)
        if record["status"] != "done":
            raise Rejected("extraction_aborted", key=key, why=record["reason"], record=record)
        self.extractions += 1
        encoded = json.dumps(output, sort_keys=True).encode()
        entry = dict(key=key, sha256=ref["sha256"], parser=parser.name, parser_version=parser.version,
                     output_version=parser.output_version, output=output, output_sha256=sha(encoded),
                     work=dict(bytes=record["bytes_read"], seconds=record["seconds"]))
        self.cache.put(key, entry)
        return dict(entry, cached=False)

    def link(self, tender_id, lot_id, source_id, parser, options, now):
        """R32.23 One shared extraction, one distinct link per tender and lot."""
        result = self.extract(source_id, parser, options, now)
        link_id = digest([tender_id, lot_id, result["sha256"]])
        self.links.setdefault(link_id, dict(link_id=link_id, tender_id=tender_id, lot_id=lot_id,
                                            sha256=result["sha256"], extract_key=result["key"]))
        return self.links[link_id]

    def tenders(self):
        """R32.23 Links grouped by tender; tenders are never merged."""
        grouped = {}
        for link in self.links.values():
            grouped.setdefault(link["tender_id"], []).append(link)
        return {t: sorted(v, key=lambda l: l["lot_id"]) for t, v in sorted(grouped.items())}


def run_packet(service, packet, now):
    """R32.25 Process a packet; report new extractions, unique jobs and the measured work avoided."""
    before = service.extractions
    jobs, outputs, saved_bytes, saved_seconds, hits = set(), [], 0, 0.0, 0
    for source_id, parser, options in packet:
        result = service.extract(source_id, parser, options, now)
        jobs.add(result["key"])
        outputs.append((source_id, result["output_sha256"]))
        if result["cached"]:
            hits += 1
            saved_bytes += result["work"]["bytes"]
            saved_seconds += result["work"]["seconds"]
    return dict(extractions=service.extractions - before, unique_jobs=len(jobs), hits=hits,
                saved_bytes=saved_bytes, saved_seconds=round(saved_seconds, 6),
                outputs=outputs, digest=digest(outputs))
