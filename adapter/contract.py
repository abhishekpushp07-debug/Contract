"""Bind a reviewed tenant and bounded saved representation to a trusted reader."""
from base64 import b64decode, b64encode
from hashlib import sha256
import time

from policy.model import fields, require, text
from rights.schema import canonical_origin
from sources import onboarding
from validators.metadata import utc
from .html import TableReader
from .model import Context, Reader, UnexpectedContent, Unreadable
from .records import project


MAX_BYTES = 512 * 1024
MAX_MS = 5000


def _limit(value, maximum):
    require(type(value) is int and 0 < value <= maximum, "Invalid parsing limit")
    return value


def manifest(reader: Reader):
    operations = reader.operations
    require(type(reader.pagination) is bool and (not reader.pagination or "listing" in operations),
            "Invalid pagination declaration")
    require(operations and len(operations) == len(set(operations))
            and set(operations) <= {"listing", "detail"}, "Invalid capabilities")
    require(type(reader.release) is int and reader.release > 0, "Invalid release")
    return dict(name=text(reader.name, "name"), release=reader.release,
                operations=list(operations), mime=text(reader.mime, "mime"),
                pagination=reader.pagination, lookup_requires=["tenant", "official_id"],
                optional_null=["city", "amount", "emd", "lot", "amendment"],
                max_bytes=MAX_BYTES, max_budget_ms=MAX_MS)


def _supported(operation, capabilities):
    return operation in capabilities["operations"]


def _bind(panel, request):
    profiles = onboarding.evaluate(panel["identity"])["profiles"]
    keys = ("buyer", "source_id", "tenant", "selector")
    matches = [p for p in profiles if all(p[k] == request[k] for k in keys)]
    require(len(matches) == 1, "Missing verified tenant")
    profile = matches[0]
    capture = panel["capture"]
    fields(capture, "source_key url mime body_b64", "observed_at fetched_at processed_at sha256")
    canonical_origin(capture["url"])
    require(len(capture["url"]) <= 2048 and capture["url"] == profile["url"]
            and capture["source_key"] == profile["source_key"], "Capture outside reviewed scope")
    source = {k: profile[k] for k in (*keys, "source_key", "url", "evidence")}
    for key in ("observed_at", "fetched_at", "processed_at"):
        source[key] = capture.get(key)
        if source[key] is not None:
            utc(source[key])
    return source


def _body(capture, limit):
    encoded = capture["body_b64"]
    require(isinstance(encoded, str) and encoded, "Missing representation")
    # Stop before decoding or parsing any prefix of an oversized page.
    if len(encoded) > 4 * ((limit + 2) // 3):
        return None
    body = b64decode(encoded, validate=True)
    if len(body) > limit:
        return None
    require(b64encode(body).decode("ascii") == encoded, "Noncanonical base64")
    digest = sha256(body).hexdigest()
    require(capture.get("sha256", digest) == digest, "Response digest mismatch")
    return body, digest


def replay(panel, *, reader: Reader | None = None, clock_ns=time.monotonic_ns):
    """Parse one caller-supplied observation. No source resolution or retrieval."""
    if reader is None:
        reader = TableReader()
    fields(panel, "identity request capture", "max_bytes budget_ms")
    request = panel["request"]
    fields(request, "operation buyer source_id selector", "tenant official_id")
    operation = text(request["operation"], "operation")
    size = _limit(panel.get("max_bytes", MAX_BYTES), MAX_BYTES)
    budget = _limit(panel.get("budget_ms", 1000), MAX_MS)
    capabilities = manifest(reader)
    report = dict(schema=2, manifest=capabilities, operation=operation,
                  max_bytes=size, budget_ms=budget, source=None, observations=[],
                  warnings=[], next_page=None, withdrawals=[], fetch_allowed=False)

    def reject(status, field):
        return dict(report, status=status, warnings=[dict(code=status, field=field)])

    if not _supported(operation, capabilities):
        return reject("unsupported_operation", "operation")
    if not request.get("tenant"):
        return reject("missing_tenant", "tenant")
    official_id = request.get("official_id")
    if operation == "detail":
        if not isinstance(official_id, str) or not official_id.strip():
            return reject("missing_official_id", "official_id")
    else:
        require("official_id" not in request, "Unexpected lookup ID")
    source = report["source"] = _bind(panel, request)
    for key in ("observed_at", "fetched_at", "processed_at"):
        if source[key] is None:
            return reject("missing_provenance", key)
    require(source["processed_at"] >= max(source["observed_at"], source["fetched_at"]),
            "Processing precedes observation or fetch")
    capture = panel["capture"]
    if capture["mime"] != reader.mime:
        return reject("unexpected_content", "mime")
    unpacked = _body(capture, size)
    if unpacked is None:
        return reject("input_limit", "body_b64")
    body, source["sha256"] = unpacked
    source.update(parser_version=f"{reader.name}-{reader.release}", normalization_version="cells-2")
    deadline = clock_ns() + budget * 1_000_000

    def checkpoint():
        if clock_ns() >= deadline:
            raise TimeoutError()

    try:
        checkpoint()
        context = Context(operation, official_id, source["source_key"],
                          source["tenant"], source["selector"], source["url"])
        page = reader.parse(body, context=context, checkpoint=checkpoint)
        checkpoint()
        projected = project(page, operation, official_id, source, reader.pagination, checkpoint)
        checkpoint()
        return {**report, **projected}
    except TimeoutError:
        return reject("timeout", "budget_ms")
    except UnexpectedContent:
        return reject("unexpected_content", "body_b64")
    except Unreadable:
        return reject("unparseable", "body_b64")
