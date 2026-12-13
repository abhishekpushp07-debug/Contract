"""Fictitious assignments, authority references and opaque subscriber IDs."""
from hashlib import sha256

NOW = "2026-06-15T12:30:00Z"
START = "2026-06-01T00:00:00Z"
END = "2026-07-01T00:00:00Z"
DEADLINE = "2026-06-15T13:00:00Z"
BODY = "Example restricted drawing 9."
OP = "source-maintainer"
REVIEWER = "document-reviewer"
AUDITOR = "access-reviewer"
PRIVACY = "privacy-officer"


def actor(role, source="Bihar"):
    return dict(id="Reader" if role == REVIEWER else "Staff", tenant="East", source=source,
                role=role, active=True, start=START, end=END)


def request(role, action, kind, item, details=None, *, method=None, channel="website", at=NOW):
    target = dict(tenant="East", source="Bihar", kind=kind, id=item, at=at)
    if details is not None:
        target["details"] = details
    row = dict(actor=actor(role), action=action, target=target)
    if method:
        row["route"] = dict(method=method, path=f"/{channel}/East/Bihar/{kind}/{item}/{action}")
    return row


def terms(notice=False):
    kind, item = ("notice", "N1") if notice else ("document", "D9")
    origin = "https://board.example"
    resource = {"class": kind, "id": item, "url": origin + "/records/" + item,
                "owner": "Works", "public": notice}
    verbs = ["metadata"] if notice else ["mirror", "retain"]
    rules = []
    for verb in verbs:
        rule = {"class": kind, "id": verb, "action": verb, "path": "/records/" + item,
                "owner": "Works", "effect": "allow", "start": START, "end": END}
        if verb == "retain":
            rule["days"] = 30
        rules.append(rule)
    snapshot = dict(id="Terms1", observed_at=START, origin=origin, url=origin + "/terms",
                    evidence="Offline review E2", rules=rules)
    if not notice:
        resource.update(captured_at=START, copy=dict(id="Copy9", captured_at=START,
                                                    snapshot="Terms1", rule="mirror"))
    return dict(tenant="East", source="Bihar", origin=origin, snapshots=[snapshot], resource=resource)


def grant():
    return dict(tenant="East", source="Bihar", id="D9", copy="Copy9", reviewer="Reader", approver="Staff",
                start="2026-06-15T12:00:00Z", end=DEADLINE, reason="extraction-review",
                sha256=sha256(BODY.encode()).hexdigest())


def document(role=REVIEWER, *, at=NOW, channel="api"):
    data = dict(terms=terms(), sha256=sha256(BODY.encode()).hexdigest())
    row = request(role, "document.read", "document", "D9", data, method="GET", at=at, channel=channel)
    if role == REVIEWER:
        row["actor"]["grant"] = grant()
    return row


def contacts(role=OP, channel="api"):
    return request(role, "contact.export", "contacts", "SubscribersCSV", method="GET", channel=channel)


def deletion():
    store = dict(tenant="East", source="Bihar", at=NOW, primary=["U7", "U8"], digest=["U7", "U8"],
                 queue=["U8", "U7"], history=["U7", "U7", "U8"], preferences=["U7", "U8"],
                 evidence=["U7", "U8"], digest_email_index=[dict(subscriber=x, email_ref="Mail" + x)
                                                     for x in ("U7", "U8")])
    return dict(verified=True, email_ref="MailU7", inventory=store)


def fixture(n):
    rows = []
    output = dict(requests=rows)
    if n in (6, 14, 20, 23):
        output["copies"] = [dict(tenant="East", source="Bihar", kind="document", id="D9", copy="Copy9", body=BODY)]
    if n == 1:
        verbs = ["source.parser", "source.pause", "source.reset", "account.review", "subscriber.delete", "invoice.read"]
        rows.append(request(AUDITOR, "actions.inventory", "policy", "Admin", dict(actions=verbs)))
    elif n == 2:
        rows.extend([request(OP, "source.parser", "source", "Parser", method="POST"), contacts()])
    elif n == 3:
        rows.extend([request(REVIEWER, "extraction.annotate", "extraction", "Page2"),
                     request(REVIEWER, "credential.read", "connector", "Production", method="GET")])
    elif n == 4:
        rows.extend([request("incident-responder", "source.pause", "source", "Feed",
                             dict(incident="Outage", affected=True), method="POST"),
                     request("incident-responder", "invoice.read", "invoice", "InvoiceA", method="GET")])
    elif n == 5:
        row = request(OP, "source.parser", "source", "Parser")
        row["actor"]["source"], row["target"]["source"] = "A", "B"
        rows.append(row)
    elif n == 6:
        rows.extend([request("billing", "invoice.read", "invoice", "InvoiceA",
                             dict(amount_paise=11000, status="paid", bidder_files=["D9"]), method="GET"),
                     document("billing")])
    elif n == 7:
        rows.append(dict(contacts("visitor", "website"), preview=True))
        rows.append(contacts("visitor", "api"))
    elif n == 8:
        rows.append(contacts())
    elif n == 9:
        rows.append(request(OP, "diagnostic.record", "diagnostic", "Log", dict(contact="5550100")))
    elif n in (10, 11):
        data = dict(manager="vault", slot="Connector", version="A")
        if n == 11:
            data.update(version="B", previous="A", start=NOW, retire=DEADLINE)
        rows.append(request("key-custodian", "connector.configure" if n == 10 else "connector.rotate",
                            "connector", "Collector", data))
    elif n in (12, 17):
        groups = [dict(period="2026-04", members=["U1", "U2", "U3", "U4"])]
        if n == 17:
            groups.append(dict(period="2026-05", members=["U7"]))
        rows.append(request("vendor" if n == 12 else PRIVACY, "counts.export", "analytics", "Deliveries",
                            dict(groups=groups, threshold=3), method="GET", channel="api"))
        if n == 12:
            rows.append(contacts("vendor"))
    elif n == 13:
        rows.extend([request("visitor", "notice.read", "notice", "N1", dict(terms=terms(True)), method="GET"),
                     request("visitor", "preference.read", "preference", "Digest", method="GET")])
    elif n == 14:
        for instant in ("2026-06-15T12:10:00Z", NOW):
            row = document(at=instant)
            row["actor"]["grant"]["revoked_at"] = "2026-06-15T12:15:00Z"
            rows.append(row)
        rows.append(document("visitor"))
    elif n in (15, 16, 24, 25):
        data = deletion()
        action = "subscriber.delete"
        if n == 15:
            action = "contact.expire"
            data["retain_until"] = "2026-06-14T12:00:00Z"
        if n == 24:
            action = "deletion.verify"
            data["inventory"].update(primary=["U8"], queue=[], digest=[], preferences=[], history=[], evidence=[],
                                     digest_email_index=[dict(subscriber=None, email_ref="MailU7")])
        if n == 25:
            data.update(hold=dict(approved=True, authority="Order2", subject="U7", start=START,
                                  review="2026-06-22T12:00:00Z", end=END))
        rows.append(request(PRIVACY, action, "subscriber", "U7", data))
    elif n == 18:
        rows.append(request(OP, "source.schedule", "source", "Feed", dict(before=60, after=90), method="POST"))
    elif n == 19:
        assignment = grant()
        del assignment["reason"]
        rows.append(request(AUDITOR, "override.issue", "document", "D9", dict(grant=assignment), method="POST"))
    elif n == 20:
        rows.extend([document(), document(at="2026-06-15T13:01:00Z")])
    elif n == 21:
        rows.append(request(AUDITOR, "account.review", "account", "Dormant",
                            dict(last_active="2025-09-01T00:00:00Z", interval_days=90, role=OP, expires=None)))
    elif n == 22:
        rows.append(request(REVIEWER, "source.reset", "source", "Feed", method="POST"))
    elif n == 23:
        rows.append(document())
    elif n == 26:
        rows.append(request(AUDITOR, "roles.review", "policy", "Monthly", dict(owner="TeamLead", sample=[
            dict(account="StaffA", role=OP, expires=START), dict(account="StaffB", role=OP, expires=END)])))
    else:
        raise ValueError("Unknown case")
    return output
