"""Fictitious notice captures with one field per paragraph on a reserved host."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256

from access.fixtures import terms
from .journal import _envelope, append, observation_id


ORIGIN = "https://board.example"
START = "2026-06-01T00:00:00Z"
END = "2026-07-01T00:00:00Z"
AT = "2026-06-15T12:00:00Z"
REQUEST = "2026-06-16T13:00:00Z"


def scope(tender="T11"):
    return dict(tenant="East", source="Bihar", source_key="east-board", origin=ORIGIN,
                selector="works", tender_id=tender, lot="02")


def capture(target, revision, values, *, day=10):
    date = f"2026-06-{day:02}"
    slug = target["tender_id"] + (f"-{revision}" if revision > 1 else "")
    lines = ["Issuer timetable"]
    fields, paragraphs = [], {}
    for name in sorted(values, key=lambda k: (k != "deadline", k)):
        value = values[name]
        lines.append(f"{name} = {value}")
        paragraphs[name] = len(lines)
        kind = "time" if name in ("deadline", "published") else "text"
        fields.append(dict(name=name, kind=kind, raw=value, page=6))
    body = ("Cover\fIndex\fTerms\fWorks\fSchedule\f" + "\n".join(lines)).encode().ljust(441, b"\n")
    obs = dict(sequence=revision, source_key=target["source_key"], url=ORIGIN + "/records/" + slug,
               observed_at=date + "T05:27:11Z", fetched_at=date + "T05:27:11Z",
               processed_at=date + "T05:28:30Z", body_b64=b64encode(body).decode(),
               sha256=sha256(body).hexdigest(), parser_version="OCR-V5",
               normalization_version="N2", fields=fields)
    return dict(scope=target, revision=revision, observation=obs, adapter="V3" if revision == 1 else "V4",
                shown_at=date + "T06:00:00Z", page_count=6, paragraphs=paragraphs,
                release=dict(parser="P3", schema="S4", rules="R7"))


def request(events, *, at=AT, rows=None):
    target = events[0]["scope"]
    if rows is None:
        rows = []
        for event in events:
            rows = append(rows, event)
    actor = dict(id="AuditLead", tenant=target["tenant"], source=target["source"], active=True,
                 role="access-reviewer", start=START, end=END)
    grant = dict(scope=target, actor=actor["id"], approver="Head", action="audit.export",
                 start="2026-06-16T00:00:00Z", end="2026-06-17T00:00:00Z", head=rows[-1]["sha256"])
    context = dict(scope=target, actor=actor, records=rows,
                   request=dict(mode="internal", at=REQUEST, grant=grant))
    return deepcopy(dict(observation_id=observation_id(target, events[0]["observation"]), at=at,
                         context=context))


def fixture(n):
    target = scope("T4" if n == 19 else "T11")
    first = capture(target, 1, dict(deadline="11:00", status="open", emd="20000", rate="725", published="9 May"))
    second = capture(target, 2, dict(deadline="17:00", emd="200000"), day=12)
    second["review"] = dict(actor="O3", field="deadline", reason="issuer-correction", case="C-11")
    third = capture(target, 3, dict(status="awarded"), day=16)
    events = [first]
    if n in (5, 8, 9, 10, 11, 14, 17, 20, 21, 24):
        events.append(second)
    if n == 8:
        second["restricted"] = dict(contact="operator@example.invalid")
    if n == 12:
        first["policy"] = dict(rule="DrawingRule", mode="link-only", resource="drawing",
                               effective_on="2026-06-01")
    if n == 13:
        first["retention"] = dict(hold=True, requested="delete")
    if n == 16:
        first["observation"]["fields"][0]["page"] = 7
        return request(events, rows=[_envelope(first, None)])
    if n == 18:
        first["restricted"] = dict(attachment_token="opaque-placeholder",
                                   private_url="https://private.example/file?token=opaque-placeholder")
    if n in (19, 21):
        third["revision"] = third["observation"]["sequence"] = len(events) + 1
        events.append(third)
    if n == 24:
        second["signature"] = dict(signer="Board", sha256=second["observation"]["sha256"], page=6)
    panel = request(events, at=REQUEST if n == 21 else AT)
    context = panel["context"]
    if n == 1:
        context["attempts"] = [deepcopy(first)]
    if n == 14:
        changed = capture(target, 1, dict(deadline="17:00"))
        context["attempts"] = [changed]
    if n == 15:
        context["monitor"] = dict(changes=[dict(impact="Change44", revision=2, at=second["shown_at"])])
    if n == 17:
        context["records"].insert(1, append([], capture(scope("T12"), 1, dict(deadline="09:00")))[0])
    if n == 18:
        public = terms(True)
        for rule in public["snapshots"][0]["rules"]:
            rule["path"] = "/records/T11"
        public["resource"].update(id="T11", url=first["observation"]["url"])
        context.update(request=dict(mode="public", at=REQUEST, terms=public, head=context["records"][-1]["sha256"]))
        context["actor"].update(id="Visitor", role="visitor")
    if n == 21:
        context["records"][1]["event"]["adapter"] = "V9"
    if n == 22:
        context["actor"].update(id="Basic", role="visitor")
        context["request"].pop("grant")
    if n == 23:
        context["monitor"] = dict(storage=[dict(at="2026-05-10T12:00:00Z", bytes=30_000_000_000),
                                           dict(at="2026-06-10T12:00:00Z", bytes=36_000_000_000)])
    if n == 24:
        context["monitor"] = dict(sample=dict(reviewer="O4", deadline="17:00", page=6, paragraph=2,
                                               revision=2, sha256=second["observation"]["sha256"]))
    if n == 25:
        context["monitor"] = dict(defects=[dict(id=i, opened=START, resolved=None)
                                           for i in ("GapA", "GapB", "GapC")])
    return panel
