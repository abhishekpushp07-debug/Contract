"""B02 group 2 controls: publisher vs observation times, validators, pre-parse digests, evidence and keys."""
from copy import deepcopy
from datetime import datetime, timedelta

from rights import evaluate

from v3.b02.common import sha256

# Fixed offsets for the zones printed by the synthetic publishers (no system tz database needed).
ZONES = {"IST": timedelta(hours=5, minutes=30), "UTC": timedelta(0)}
PRINTED = "%d-%m-%Y %I:%M %p"
UTC = "%Y-%m-%dT%H:%M:%SZ"


def publisher_utc(raw, zone):
    return (datetime.strptime(raw, PRINTED) - ZONES[zone]).strftime(UTC)


class ObservationLog:
    """B02.06 Keep the issuer's raw time and zone apart from the UTC time we first saw the notice."""

    def __init__(self):
        self.records = {}

    def observe(self, notice, received_at):
        uid, raw = notice["upstream_id"], notice.get("published_raw")
        record = self.records.get(uid)
        if record is None:
            record = self.records[uid] = {
                "upstream_id": uid, "published_raw": raw, "published_zone": notice.get("zone") if raw else None,
                "published_utc": publisher_utc(raw, notice["zone"]) if raw else None,
                "first_seen": received_at, "last_seen": received_at, "observations": [], "conflicts": []}
        elif raw and record["published_raw"] is None:
            record.update(published_raw=raw, published_zone=notice["zone"],
                          published_utc=publisher_utc(raw, notice["zone"]))
        elif raw and raw != record["published_raw"]:
            record["conflicts"].append({"received_at": received_at, "published_raw": raw})
        if any(o["received_at"] == received_at for o in record["observations"]):
            return "duplicate"
        record["observations"].append({"received_at": received_at, "published_raw": raw})
        record["last_seen"] = max(record["last_seen"], received_at)
        record["first_seen"] = min(record["first_seen"], received_at)
        return "recorded"

    def lag_minutes(self, uid):
        record = self.records[uid]
        if record["published_utc"] is None:
            return None
        seen = datetime.strptime(record["first_seen"], UTC)
        return int((seen - datetime.strptime(record["published_utc"], UTC)).total_seconds() // 60)


ALLOWED_VALIDATORS = ("etag", "last_modified")


class Representations:
    """B02.07 Stage every attempt; promote allowed validators only after a complete, valid body."""

    def __init__(self):
        self.current = None
        self.attempts = []

    def stage(self, attempt):
        body, headers = attempt.get("body", b""), attempt.get("headers", {})
        declared = headers.get("content_length")
        complete = (attempt["status"] == 200 and declared is not None and len(body) == declared
                    and bool(body.strip()))
        row = {"n": len(self.attempts) + 1, "status": attempt["status"], "received": len(body),
               "declared": declared, "validators": {k: headers.get(k) for k in ALLOWED_VALIDATORS},
               "complete": complete}
        if attempt["status"] == 304:
            row["outcome"] = "not-modified"
        elif not complete:
            row["outcome"] = "staged-only"
        else:
            rep = {"sha256": sha256(body), "length": len(body),
                   "validators": {k: headers.get(k) for k in ALLOWED_VALIDATORS}}
            row["outcome"] = "unchanged" if rep == self.current else "promoted"
            self.current = rep
        self.attempts.append(row)
        return row["outcome"]

    def conditional(self):
        if not self.current:
            return {}
        v = self.current["validators"]
        return {k: val for k, val in (("if_none_match", v["etag"]), ("if_modified_since", v["last_modified"])) if val}


def capture(body, parsers):
    """B02.08 Hash permitted bytes before any decoding and tie every parser result to that digest."""
    body_digest = sha256(body)
    results = []
    for name, parser in parsers:
        try:
            results.append({"parser": name, "sha256": body_digest, "fields": parser(body)})
        except (UnicodeDecodeError, ValueError) as exc:
            results.append({"parser": name, "sha256": body_digest, "error": type(exc).__name__})
    return {"sha256": body_digest, "length": len(body), "results": results}


class CaptureIndex:
    """B02.08 Representations are keyed by byte digest, never merged because their fields look equal."""

    def __init__(self):
        self.by_digest = {}

    def add(self, captured):
        if captured["sha256"] in self.by_digest:
            return "duplicate"
        self.by_digest[captured["sha256"]] = captured
        return "added"


# Evidence kind -> rights action that must be allowed to keep it.
EVIDENCE = {"citation": "link", "raw-bytes": "retain", "extracted-text": "extract"}


def permitted_kinds(terms, resource, at):
    asks = [{"id": kind, "at": at, "resource": resource, "action": action} for kind, action in EVIDENCE.items()]
    report = evaluate(dict(terms, requests=asks))
    return sorted(d["id"] for d in report["decisions"] if d["status"] == "allow")


def keep_permitted(terms, resource, at, artifacts):
    """B02.09 Keep only evidence kinds the permitted use allows; logs keep codes, never body text."""
    allowed = set(permitted_kinds(terms, resource, at))
    text_ok = {"raw-bytes", "extracted-text"} & allowed
    kept, purged = [], []
    for item in artifacts:
        if item["kind"] == "log":
            entry = {"kind": "log", "code": item["code"]}
            if text_ok:
                entry["message"] = item["message"]
            else:
                purged.append({"id": item["id"], "kind": "log-message", "bytes": len(item["message"].encode())})
            kept.append(dict(entry, id=item["id"]))
        elif item["kind"] in allowed:
            kept.append(deepcopy(item))
        else:
            purged.append({"id": item["id"], "kind": item["kind"], "bytes": len(item["data"].encode())})
    return {"resource": resource, "allowed": sorted(allowed), "kept": kept, "purged": purged}


def observation_id(route_id, run_id, captured_at):
    """B02.10 Dated observation key from route, run and exact capture time."""
    return "obs-" + sha256(f"{route_id}\n{run_id}\n{captured_at}".encode())[:20]


def publication_id(issuer, reference):
    """B02.10 Stable upstream key from the issuer and its printed reference, independent of any route."""
    return "pub-" + sha256(f"{issuer}\n{reference}".encode())[:20]


class ObservationChain:
    """B02.10 Each check gets its own dated key and points to one upstream publication."""

    def __init__(self):
        self.rows = {}

    def add(self, route_id, run_id, captured_at, issuer, reference):
        key = observation_id(route_id, run_id, captured_at)
        row = {"id": key, "route": route_id, "run": run_id, "captured_at": captured_at,
               "publication": publication_id(issuer, reference)}
        if key in self.rows:
            return "duplicate" if self.rows[key] == row else "conflict"
        self.rows[key] = row
        return "added"

    def by_publication(self):
        out = {}
        for row in self.rows.values():
            out.setdefault(row["publication"], []).append(row["id"])
        return {k: sorted(v) for k, v in out.items()}
