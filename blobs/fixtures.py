"""Fictional board captures used only for demonstrations and replay checks."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
from urllib.parse import urlsplit

from identity.fixtures import delivery
from identity.model import key
from lots import scope
from manifest import discover
from manifest.fixtures import REF, review
from locators.fixtures import DIRECTORY, example, materialize
from transfers import binding
from transfers.fixtures import panel, add, response

SCOPE = dict(source_id="board", tenant="east", buyer="canal", job="harbour-7")
NOW = "2026-04-07T12:00:00Z"
LATER = "2026-04-07T12:10:00Z"
BODY = b"%PDF-1.7\nPier works\n%%EOF"
OTHER = b"%PDF-1.7\nRevised pier works\n%%EOF"


def _locator(role, tender, suffix):
    spec = example()
    path = f"docs/{role}.{suffix}"
    label = dict(sbd="SBD", annexure="Annexure", drawing="Drawing")[role]
    spec.update(role=role, label=label, file="Pier-4", record=DIRECTORY + "catalogue/" + role,
                public_paths=[spec["entry"], DIRECTORY + path], as_of="2026-04-07T11:00:00Z")
    spec["history"][0]["anchors"] = [dict(href=path, label=label, text="Download document")]
    locator = materialize(spec)
    if tender != REF:
        data = locator["manifest"]
        parent = delivery(title="Harbour lights", reference=tender)
        data["invitation"]["delivery"] = parent
        data["invitation"]["events"][0].update(scope=scope(parent))
        for page in [data["details"][0], locator["history"][0]["detail"]]:
            page["request"]["official_id"] = tender
            capture = page["capture"]
            markup = b64decode(capture["body_b64"]).replace(REF.encode(), tender.encode())
            capture["body_b64"] = b64encode(markup).decode()
            if "sha256" in capture:
                capture["sha256"] = sha256(markup).hexdigest()
        del data["reviews"]
        doc, = discover(data, select="1")["documents"]
        data.update(reviews=[review(doc, "reviewed_copy")])
        locator.update(document_id=doc["document_id"], revision_id=doc["revision_id"])
    return locator


def manifest(ref="pier", body=BODY, *, role="sbd", tender=REF, suffix="pdf", restricted=False,
             captured_at="2026-04-07T11:35:00Z", at=NOW):
    """A full C045 original, including the original reviewed transfer and dated terms."""
    locator = _locator(role, tender, suffix)
    transfer = panel()
    mime = "application/pdf" if suffix == "pdf" else "application/octet-stream"
    transfer.update(locator=locator)
    target = binding(locator, 1)
    end = "2027-04-01T00:00:00Z"
    transfer["grant"].update(binding=target, expires=end)
    add(transfer, dict(response(body, mime=mime), end_ms=0, chunks=[
        dict(data_b64=b64encode(body[i:i+65536]).decode(), ms=0)
        for i in range(0, len(body), 65536)]), at=captured_at)
    url = locator["public_paths"][-1]
    rules = []
    for action in (["retain"] if restricted else ["retain", "mirror"]):
        rule = dict(id=action, owner="canal", action=action, effect="allow", path=urlsplit(url).path,
                    start="2026-04-06T00:00:00Z", end=end)
        rule["class"] = role
        if action == "retain":
            rule.update(days=300)
        rules.append(rule)
    terms = dict(id="terms-3", origin="https://board.example", url="https://board.example/terms",
                 observed_at="2026-04-04T12:00:00Z", evidence="Board circular 3", rules=rules)
    digest = sha256(body).hexdigest()
    policy = dict(binding=target, kind="original", snapshots=[terms],
                  transfer_id=key("transfer", target, digest, captured_at, None))
    source = dict(id=ref, name="Works." + suffix, algorithm="sha256", kind="original", url=url,
                  transfer=transfer, digest=digest, body_b64=b64encode(body).decode(), policy=policy)
    return dict(scope=dict(SCOPE), source=source, at=at, status=200, mime=mime, content_length=len(body),
                zone="restricted" if restricted else "public", region="A")


def commit(m, *chunks, **flags):
    if not chunks:
        chunks = [b64decode(m["source"]["body_b64"])]
    return dict(op="commit", manifest=m, parts_b64=[b64encode(c).decode() for c in chunks], **flags)


def action(m, op, at=NOW, **kwargs):
    step = dict(scope=dict(SCOPE), op=op, at=at, **kwargs)
    if m:
        step.update(ref=m["source"]["id"], binding=m["source"]["policy"]["binding"])
    return step


def _cohorts():
    template = manifest()
    for i in range(100):
        day = 7 if i < 80 else 8
        at = f"2026-04-{day:02}T12:00:00Z"
        captured = f"2026-04-{day:02}T11:{30+i//60:02}:{i%60:02}Z"
        body = b"%PDF-1.7\nSheet " + str(i).encode() + b"\n%%EOF"
        m = deepcopy(template)
        m.update(at=at, content_length=len(body))
        row = m["source"]
        row.update(id=f"sheet-{i}", digest=sha256(body).hexdigest(), body_b64=b64encode(body).decode())
        policy = row["policy"]
        policy.update(transfer_id=key("transfer", policy["binding"], row["digest"], captured, None))
        saved = response(body)
        saved["end_ms"] = saved["chunks"][0]["ms"] = 0
        row["transfer"]["steps"][0].update(at=captured, response=saved)
        yield commit(m)
    yield action(None, "ages", "2026-04-08T13:00:00Z")


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown storage drill")
    m = manifest()
    steps = [commit(m)]
    if n == 1:
        m = manifest(body=b"abcdef", role="drawing", suffix="bin")
        steps = [commit(m, b"abc", b"def")]
    elif n == 2:
        body = b"%PDF-1.7\n" + b"X" * 135 + b"\n%%EOF"
        steps = [commit(manifest(body=body), body[:-1])]
    elif n == 3:
        login = b"<html><form>Login required</form></html>"
        m.update(content_length=len(login))
        steps = [commit(m, login), action(m, "download")]
    elif n in (4, 18, 19, 21):
        chunks = [BODY[:6]] if n == 21 else [BODY[:6], BODY[6:15]]
        steps = [commit(m, *chunks, interrupted=True), action(m, "download")]
        if n == 18:
            other = manifest("live", OTHER)
            steps.extend([commit(other), action(None, "orphans", "2026-04-07T12:11:00Z"),
                          action(other, "download", "2026-04-07T12:11:00Z")])
        elif n == 19:
            steps.extend([action(None, "clean", LATER), action(m, "download", LATER)])
    elif n == 5:
        steps = [commit(m, BODY[:10], BODY[10:])]
    elif n == 6:
        steps = [commit(m, rollback=True), action(m, "download")]
    elif n in (7, 8, 9):
        second = (manifest("appendix", role="annexure") if n == 8 else
                  manifest("quay", tender="HAR-072", restricted=n == 9))
        steps.append(commit(second))
        if n == 9:
            steps.extend([action(m, "download"), action(second, "download")])
    elif n in (10, 11):
        if n == 10:
            m["source"]["policy"]["snapshots"][0]["rules"][1]["withdrawn_at"] = "2026-04-07T12:02:00Z"
        at = "2026-04-07T12:03:00Z" if n == 10 else LATER
        steps += [action(m, "issue", ticket="visit"), action(m, "redeem", at, ticket="visit")]
        if n == 11:
            steps += [action(m, "issue", at, ticket="renewed"), action(m, "redeem", at, ticket="renewed")]
    elif n == 12:
        steps.append(action(m, "move", region="B"))
    elif n in (13, 15):
        steps.append(action(m, "transition", "2026-07-06T12:00:00Z", after_days=90))
        if n == 15:
            steps += [action(m, "restore_start", "2026-07-07T11:00:00Z"),
                      action(m, "download", "2026-07-07T11:30:00Z"),
                      action(m, "restore_finish", "2026-07-07T12:30:00Z"),
                      action(m, "download", "2026-07-07T12:30:00Z")]
    elif n == 14:
        m.update(expires_at=LATER, hold=dict(id="order-18", until="2026-04-30T12:00:00Z"))
        steps += [action(m, "retention", LATER), action(m, "download", LATER)]
    elif n in (16, 17, 20, 26):
        if n == 20:
            steps.extend([commit(manifest("quay", tender="HAR-072")), action(m, "replicate", copies=2)])
        if n in (20, 26):
            unaffected = manifest("sound", OTHER)
            steps.append(commit(unaffected))
        if n == 17:
            steps.append(action(m, "lose"))
        else:
            steps.extend(action(m, "damage", copy=i) for i in range(3 if n == 20 else 1))
        steps.extend([action(m, "scrub"), action(m, "download")])
        if n in (20, 26):
            steps.append(action(unaffected, "download"))
    elif n == 22:
        steps += [action(m, "detach"), action(m, "download"),
                  action(m, "recover", sha256=m["source"]["digest"]), action(m, "download")]
    elif n == 23:
        steps += [action(None, "egress", meter_id="outbound-9", outbound_bytes=200_000_000_000,
                         paise_per_gb=725)]
    elif n == 24:
        steps.append(commit(manifest("refetch", OTHER, captured_at="2026-04-07T12:09:00Z", at=LATER)))
    elif n == 25:
        steps = list(_cohorts())
    return dict(scope=dict(SCOPE), steps=steps)
