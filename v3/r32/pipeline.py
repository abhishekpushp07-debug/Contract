"""R32 exit: a queue that admits, extracts once, reuses on repeat and quarantines bad files."""
from .archives import passive_workbook
from .core import Rejected, digest
from .formats import admit
from .reuse import Parser


def bounded_pdf_parser(worker, version="1.0"):
    """R32 PDF text extraction inside the bounded worker; any failure is a rejection."""
    def run(data, options):
        result = worker.run("pdf_text", data)
        if result["outcome"] != "done":
            raise Rejected("parser_" + result["outcome"], why=result["reason"])
        return result["pages"]
    return Parser("pdf_text", version, run)


def workbook_parser(version="1.0"):
    return Parser("workbook", version, lambda data, options: passive_workbook(data)["cells"])


class Queue:
    """R32 Process occurrences in order; one failed file never stops the rest."""

    def __init__(self, service, parsers):
        self.service, self.parsers = service, parsers
        self.quarantine = {}

    def _hold(self, item, decision, reason):
        record = self.quarantine.setdefault(decision["sha256"], dict(
            occurrence=item["id"], sha256=decision["sha256"], name=item["name"], reason=reason))
        return dict(occurrence=item["id"], outcome="quarantined", reason=record["reason"])

    def run(self, queue, now):
        before = self.service.extractions
        results = []
        for item in queue:
            decision = admit(item)
            if decision["sha256"] in self.quarantine:
                results.append(dict(occurrence=item["id"], outcome="quarantined",
                                    reason=self.quarantine[decision["sha256"]]["reason"]))
                continue
            if decision["outcome"] != "accepted":
                results.append(self._hold(item, decision, decision["outcome"] + ":" + decision["reason"]))
                continue
            try:
                extract = self.service.extract(item["source_id"], self.parsers[decision["reader"]], {}, now)
            except Rejected as refused:
                if refused.reason == "processing_not_permitted":
                    results.append(dict(occurrence=item["id"], outcome="denied", reason=refused.reason))
                    continue
                results.append(self._hold(item, decision, refused.detail.get("why") or refused.reason))
                continue
            results.append(dict(occurrence=item["id"], outcome="extracted", cached=extract["cached"],
                                output_sha256=extract["output_sha256"]))
        stable = [{k: v for k, v in r.items() if k != "cached"} for r in results]
        return dict(results=results, extractions=self.service.extractions - before, digest=digest(stable))
