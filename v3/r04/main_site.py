"""R04 group 4 and R04.04: site checks over a synthetic archive site and recorded browser traces."""
import errno
import json
import os
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urljoin, urlsplit

from v3.r04.main_common import canonical, digest, sha256
from v3.r04.main_fixtures import ARCHIVE

SYNTHETIC = True


class ReportStore:
    """R04.04 Private report store kept outside any public root; one file per report, never replaced."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, report_id, body):
        fd = os.open(self.root / (report_id + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(canonical({"id": report_id, "body": body}))

    def count(self):
        return len(list(self.root.glob("*.json")))

    def bodies(self):
        return [json.loads(p.read_text())["body"] for p in sorted(self.root.glob("*.json"))]


class ReadOnlyStore(ReportStore):
    """R04.20 A report store whose filesystem refuses writes."""

    def write(self, report_id, body):
        raise OSError(errno.EROFS, "Read-only file system")


def _fold(text):
    return unicodedata.normalize("NFKC", text).casefold()


class SyntheticArchiveSite:
    """R04.04 A minimal archive site: public pages and JSON over the archive, plus a private report intake."""

    def __init__(self, store, records=ARCHIVE, leaky=False):
        self.store, self.records, self.leaky = store, list(records), leaky
        self.trace = []

    def _search(self, q):
        rows = [dict(r) for r in self.records]
        if self.leaky:
            rows += [{"id": "report", "title": body, "hi": ""} for body in self.store.bodies()]
        terms = _fold(q).split()
        return [r for r in rows if all(t in _fold(r["title"] + " " + r["hi"]) for t in terms)]

    def get(self, target):
        parts = urlsplit(target)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        path = unquote(parts.path)
        if path == "/":
            items = self._search(query.get("q", ""))
            body = "<main>" + "".join(f"<article data-tender-id='{r['id']}'>{r['title']}</article>"
                                      for r in items) + "</main>"
            result = (200, body)
        elif path == "/api/v1/tenders":
            items = self._search(query.get("q", ""))
            result = (200, json.dumps({"items": items, "total": len(items)}))
        elif path.startswith("/api/v1/tenders/"):
            ident = path.rsplit("/", 1)[1]
            record = next((r for r in self.records if r["id"] == ident), None)
            result = (200, json.dumps(record)) if record else (404, json.dumps({"error": "Unknown tender"}))
        else:
            result = (404, json.dumps({"error": "Not found"}))
        self.trace.append(("GET", path, result[0]))
        return result

    def post_report(self, body):
        """R04.20 Report intake isolated from search: a store error becomes a 503 for this request only."""
        report_id = "rep-" + sha256(body)[:12]
        try:
            self.store.write(report_id, body)
        except FileExistsError:
            result = (200, json.dumps({"id": report_id, "status": "already-received"}))
        except OSError as error:
            result = (503, json.dumps({"error": "Report storage is unavailable",
                                       "code": errno.errorcode.get(error.errno, "EIO")}))
        else:
            result = (201, json.dumps({"id": report_id}))
        self.trace.append(("POST", "/api/v1/reports", result[0]))
        return result


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def scan_public(get, routes, marker):
    """R04.04 Search a marker in every anonymous response, decoding JSON escapes and percent-encoding."""
    want = unicodedata.normalize("NFC", marker)
    hits, seen = [], []
    for route in routes:
        status, body = get(route)
        texts = [body, unquote(body)]
        try:
            texts += list(_strings(json.loads(body)))
        except ValueError:
            pass
        found = any(want in unicodedata.normalize("NFC", t) for t in texts)
        seen.append((route, status, found))
        if found:
            hits.append(route)
    return {"private": not hits, "hits": hits, "routes": len(routes), "digest": digest(seen)}


def public_routes(term, ident):
    q = quote(term)
    return ["/", "/?q=" + q, "/api/v1/tenders?q=" + q, "/api/v1/tenders", "/api/v1/tenders/" + ident]


def isolate_report_failure(site, body, follow_up):
    """R04.20 Submit a report, then trace archive search and detail requests that follow it."""
    status, _ = site.post_report(body)
    traced = [(route, site.get(route)[0]) for route in follow_up]
    return {"report_status": status, "follow_up": traced, "usable": all(s == 200 for _, s in traced),
            "reports": site.store.count(), "digest": digest([status, traced])}


def decoded_query(url):
    values = parse_qs(urlsplit(url).query).get("q", [""])
    return unicodedata.normalize("NFC", values[0])


def history_check(query, before, after):
    """R04.16 Compare decoded query text and visible IDs before opening a result and after Back."""
    query = unicodedata.normalize("NFC", query)
    reasons = []
    if decoded_query(after["url"]) != query:
        reasons.append("query-lost-in-url")
    if unicodedata.normalize("NFC", after["input"]) != query:
        reasons.append("query-lost-in-box")
    if after["ids"] != before["ids"] or not after["ids"]:
        reasons.append("results-changed")
    if "tender" in parse_qs(urlsplit(after["url"]).query):
        reasons.append("detail-still-open")
    return {"survived": not reasons, "reasons": reasons, "digest": digest([query, before, after])}


def scope_check(expected, url, controls):
    """R04.17 Read geography scope and department separately from the URL and from the reloaded controls."""
    params = parse_qs(urlsplit(url).query)
    reasons = []
    if params.get("scope", [""])[0] != expected["scope"]:
        reasons.append("scope-param")
    if params.get("buyer", [""])[0] != expected["buyer"]:
        reasons.append("buyer-param")
    if controls["national"] != (expected["scope"] == "national"):
        reasons.append("national-control")
    if controls["department"] != (expected["buyer"] or "All departments"):
        reasons.append("department-control")
    return {"independent": not reasons, "reasons": reasons}


class LatestOnly:
    """R04.18 Render only the response to the newest request; a timeout offers manual retry."""

    def __init__(self):
        self.current, self.rendered, self.ignored, self.retry_offered = 0, [], [], False

    def start(self):
        self.current += 1
        self.retry_offered = False
        return self.current

    def timeout(self, token):
        if token == self.current:
            self.retry_offered = True

    def deliver(self, token, ids):
        if token != self.current:
            self.ignored.append(list(ids))
            return False
        self.rendered = list(ids)
        return True


def stalled_retry(original_ids, retry_ids, stall=True):
    """R04.18 Replay a held first response that arrives after a manual retry."""
    view = LatestOnly()
    first = view.start()
    if not stall:
        view.deliver(first, original_ids)
        return {"retry_offered": False, "rendered": view.rendered, "ignored": view.ignored}
    view.timeout(first)
    offered = view.retry_offered
    second = view.start()
    view.deliver(second, retry_ids)
    view.deliver(first, original_ids)
    return {"retry_offered": offered, "rendered": view.rendered, "ignored": view.ignored}


def stale_check(trace, retry_ids, late_ids):
    ok = trace["retry_offered"] and trace["rendered"] == list(retry_ids) and \
        not set(late_ids) & set(trace["rendered"])
    return {"pass": ok, "digest": digest(trace)}


def fallback_view(records, origin, preview_path, ident):
    """R04.19 Stubbed detail lookup: a missing record yields a same-origin return to the preview."""
    record = next((r for r in records if r["id"] == ident), None)
    if record:
        return {"status": "found", "id": ident, "actions": []}
    return {"status": "missing", "id": ident, "actions": [preview_path]}


def fallback_check(origin, page_url, preview_path, actions):
    """R04.19 Resolve each fallback action against the page and accept only same-origin preview targets."""
    base = urlsplit(origin)
    targets, unsafe = [], []
    for href in actions:
        target = urlsplit(urljoin(page_url, href))
        targets.append(target.geturl())
        if (target.scheme, target.netloc) != (base.scheme, base.netloc) or \
                not target.path.startswith(preview_path) or "tender" in parse_qs(target.query):
            unsafe.append(target.geturl())
    return {"safe": bool(actions) and not unsafe, "targets": targets, "unsafe": unsafe}
