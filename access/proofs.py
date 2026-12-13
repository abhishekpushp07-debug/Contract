"""Check independent privacy and role expectations against local request replays."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from policy.model import require
from .fixtures import fixture
from .routes import replay

CHECKS = {
    1: ("Six distinct source, account, subscriber and invoice actions", "Catch-all admin verb"),
    2: ("Bihar parser changes only, CSV denied", "Maintainer permitted to export contacts"),
    3: ("Annotate an extraction without reading connector keys", "Production credential access"),
    4: ("Record the outage and pause its feed only", "Incident role gained unrestricted finance access"),
    5: ("Source A cannot change B", "Global source permission"),
    6: ("Only invoice status and amount, restricted read blocked", "Bidder file in billing projection"),
    7: ("Hide control and refuse both direct requests", "UI hides a working direct export"),
    8: ("Deny CSV export and log why", "Returned contact dump"),
    9: ("Diagnostic contains only a masked contact", "Full contact in audit trace"),
    10: ("Keep only the vault reference", "Plaintext connector key in log"),
    11: ("B selected and A retires by 13:00 UTC", "Old A stays active indefinitely"),
    12: ("Only monthly counts for vendor", "Unscoped vendor records"),
    13: ("Notice public, subscription preference private", "Both records publicly visible"),
    14: ("Cached file blocked after revocation and for visitor", "Anonymous cache hit"),
    15: ("Purge expired contact references", "Contact retained indefinitely"),
    16: ("Remove U7 and preserve U8 in every eligible store", "Deleted similarly named U8"),
    17: ("Suppress May with fewer than three distinct members", "Metric identifies individual"),
    18: ("Schedule log has operator, UTC time and 60 to 90 minutes", "Only current schedule logged"),
    19: ("No override until a reason is supplied", "Unattributed exception granted"),
    20: ("13:01 UTC is outside the 13:00 grant", "Grant persisted until next login"),
    21: ("Record a suspension recommendation for the dormant operator", "Permanent grant overlooked"),
    22: ("Refuse reviewer reset through normal website handler", "Elevated reset accepted"),
    23: ("Record the scoped restricted read without bytes", "Sensitive bytes in read audit"),
    24: ("Fail verification on an orphaned email lookup", "Primary-only propagation success"),
    25: ("Hold only evidence with a review and deadline", "Undeletable subscriber profile"),
    26: ("Report one expired assignment with an owner", "Unqualified review signoff"),
}


def _blocked(row, reason="role-denied"):
    return (row["allowed"] is False and row["reason"] == row["audit"]["reason"] == reason
            and not row["effect"] and not row["reads"]
            and row["route"]["status"] == 403 and row["route"]["file_bytes"] == 0)


def _read(row):
    return (row["allowed"] is True and row["reason"] == "granted"
            and row["reads"] == [["East", "Bihar", "document", "D9", "Copy9"]]
            and row["route"]["status"] == 200 and row["route"]["file_bytes"] == 29)


def validate(n, report):
    rows = report["decisions"]
    first, last = rows[0], rows[-1]
    effect, audit = first["effect"], first["audit"]
    allowed = first["allowed"] is True and audit["reason"] == first["reason"] == "granted"
    if n == 1:
        valid = allowed and [r["action"] for r in effect["actions"]] == [
            "source.parser", "source.pause", "source.reset", "account.review", "subscriber.delete", "invoice.read"]
    elif n in (2, 3, 4):
        other = {2: "contact.export", 3: "credential.read", 4: "invoice.read"}
        wanted = {2: dict(permission="source.parser"), 3: dict(permission="extraction.annotate"), 4: dict(paused=True)}
        valid = (allowed and effect == wanted[n] and audit["source"] == "Bihar"
                 and (n != 4 or (audit["actor"] == "Staff" and audit["incident"] == "Outage"
                                  and audit["action"] == "source.pause"))
                 and last["audit"]["action"] == other[n] and _blocked(last))
    elif n == 5:
        valid = (first["allowed"] is False and first["reason"] == "source-scope"
                 and audit["source"] == "B" and not effect)
    elif n == 6:
        valid = allowed and effect == dict(status="paid", amount_paise=11000) and _blocked(last)
    elif n == 7:
        valid = (first["controls"] == [] and _blocked(first) and _blocked(last)
                 and first["route"]["channel"] == "website" and last["route"]["channel"] == "api")
    elif n == 8:
        valid = _blocked(first) and audit["target"] == "SubscribersCSV" and audit["action"] == "contact.export"
    elif n == 9:
        valid = allowed and audit["contact"] == "[masked]" and "5550100" not in encode(report)
    elif n == 10:
        valid = (allowed and effect == dict(reference=dict(manager="vault", slot="Connector", version="A"))
                 and set(audit) == {"action", "actor", "target", "tenant", "source", "kind", "at", "reason"})
    elif n == 11:
        valid = (allowed and effect["active"] == effect["reference"]["version"] == audit["after"] == "B"
                 and audit["before"] == "A" and audit["start"] == "2026-06-15T12:30:00Z"
                 and audit["retire"] == effect["previous_valid_until"] == "2026-06-15T13:00:00Z")
    elif n in (12, 17):
        valid = (allowed and effect == dict(threshold=3, suppressed=int(n == 17),
                                            counts=[dict(period="2026-04", count=4)])
                 and (n == 17 or _blocked(last)))
    elif n == 13:
        valid = allowed and first["visibility"] == "public" and last["visibility"] == "private" and _blocked(last)
    elif n == 14:
        valid = _read(first) and _blocked(rows[1], "revoked") and _blocked(last)
    elif n in (15, 16, 25):
        after = {k: ["U8"] for k in ("primary", "queue", "history", "preferences", "digest", "evidence")}
        after["digest_email_index"] = [dict(subscriber="U8", email_ref="MailU8")]
        hold = None
        if n == 25:
            after["evidence"] = ["U7", "U8"]
            hold = dict(store="evidence", subject="U7", authority="Order2",
                        review="2026-06-22T12:00:00Z", end="2026-07-01T00:00:00Z")
        valid = (allowed and audit["target"] == "U7" and effect["after"] == after and effect["hold"] == hold
                 and effect["removed"] == dict(primary=1, queue=1, history=2, preferences=1, digest=1,
                                               evidence=int(n != 25), digest_email_index=1))
    elif n == 18:
        valid = (allowed and audit.get("before") == 60 and audit.get("after") == 90
                 and audit.get("actor") == "Staff" and audit.get("at") == "2026-06-15T12:30:00Z")
    elif n == 19:
        valid = _blocked(first, "reason-required")
    elif n == 20:
        valid = _read(first) and last["audit"]["at"] == "2026-06-15T13:01:00Z" and _blocked(last, "grant-expired")
    elif n == 21:
        valid = allowed and effect == dict(account="Dormant", role="source-maintainer", expires=None,
                                           dormant=True, recommendation="suspend")
    elif n == 22:
        valid = _blocked(first) and audit["action"] == "source.reset" and first["route"]["channel"] == "website"
    elif n == 23:
        valid = (_read(first) and audit["actor"] == "Reader" and audit["action"] == "document.read"
                 and audit["tenant"] == "East" and audit["source"] == "Bihar" and audit["target"] == "D9"
                 and set(audit) == {"actor", "at", "tenant", "source", "target", "action", "kind", "reason",
                                    "copy", "approver", "purpose", "expires"}
                 and audit["copy"] == "Copy9" and "Example restricted drawing" not in encode(report))
    elif n == 24:
        valid = allowed and effect == dict(propagated=False, residual=["digest_email_index"], hold=None)
    elif n == 26:
        valid = allowed and effect == dict(month="2026-06", sampled=2, signed_off=False, findings=[
            dict(account="StaffA", role="source-maintainer", issue="expired", owner="TeamLead")])
    else:
        raise ValueError("Unknown case")
    require(valid, CHECKS[n][1])


def mutate(n, report):
    rows = report["decisions"]
    first, last = rows[0], rows[-1]
    effect, audit = first["effect"], first["audit"]
    if n == 1:
        effect["actions"] = [dict(action="admin")]
    elif n in (2, 3, 4, 5, 7, 8, 14, 19, 20, 22):
        last.update(allowed=True, reason="granted")
        last["audit"]["reason"] = "granted"
        if "route" in last:
            last["route"]["status"] = 200
        if n in (14, 20):
            last.update(reads=deepcopy(first["reads"]))
            last["route"]["file_bytes"] = 29
            if n == 20:
                last["effect"]["until"] = "next login"
        elif n in (7, 8):
            last["effect"]["csv"] = "person@example.invalid"
        elif n == 19:
            last["effect"]["grant"] = dict(scope="temporary")
            del last["audit"]["actor"]
        else:
            last["effect"]["permission"] = {2: "contact.export", 3: "credential.read", 4: "finance.*",
                                             5: "global", 22: "source.reset"}[n]
    elif n == 6:
        effect["bidder_files"] = ["D9"]
    elif n == 9:
        audit["contact"] = "5550100"
    elif n == 10:
        audit["plaintext"] = "fictional-key-only"
    elif n == 11:
        effect.update(active=["A", "B"], previous_valid_until=None)
        audit["retire"] = None
    elif n == 12:
        effect["records"] = [{"address": "person@example.invalid"}]
    elif n == 13:
        last["visibility"] = "public"
    elif n == 15:
        effect["after"]["primary"].append("U7")
        effect["removed"]["primary"] = 0
        effect["retain_until"] = None
    elif n == 16:
        for name in effect["after"]:
            effect["after"][name] = [dict(subscriber="U7", email_ref="MailU7")] if name == "digest_email_index" else ["U7"]
    elif n == 17:
        effect["counts"].append(dict(period="2026-05", count=1, subscriber="U7"))
    elif n == 18:
        first["audit"] = dict(after=90, reason="granted")
    elif n == 21:
        effect.clear()
    elif n == 23:
        audit["content"] = "Example restricted drawing 9."
    elif n == 24:
        effect.update(propagated=True, residual=[])
    elif n == 25:
        effect["hold"].update(store="profile", end=None, review=None)
        effect["after"]["primary"].append("U7")
    elif n == 26:
        effect.update(findings=[], signed_off=True)


def prove(n):
    panel = fixture(n)
    raw = encode(panel).encode()
    report = replay(panel)
    validate(n, report)
    for hook in (dict, lambda pairs: dict(reversed(pairs))):
        restored = json.loads(raw, object_pairs_hook=hook)
        require(encode(report) == encode(replay(restored)), "Unstable replay")
    altered = deepcopy(report)
    mutate(n, altered)
    expected, reason = CHECKS[n]
    try:
        validate(n, altered)
    except ValueError as exc:
        require(str(exc) == reason, "Unexpected mutation failure")
    else:
        raise AssertionError("Mutation escaped")
    return dict(case=f"P087.{n:02}", pocket=f"C087.{n - (n > 16):02}", result="pass", replay="pass",
                fixture=panel, input_sha256=sha256(raw).hexdigest(), decision=report,
                expected=expected, mutation_detected=reason)
