"""Operate on scoped, synthetic subscriber references. Never accept a contact list."""

from datetime import timedelta

from policy.model import require
from .checks import array, code, integer, keys, time


STORES = ("primary", "digest", "queue", "history", "preferences", "evidence")


def dispatch_stores(intent, *, tenant, source, at):
    """Derive an inventory of references in one independently reviewed offline cohort."""
    from dispatch import deliver

    report = deliver(intent)
    require(report["scope"]["tenant"] == code(tenant) and report["scope"]["source"] == code(source)
            and time(report["as_of"]) == time(at), "Dispatch scope or cutoff mismatch")
    records = report["messages"]
    return dict(tenant=tenant, source=source, at=at,
                primary=[code(row["subscriber"]) for row in intent["subscriptions"]],
                digest=[code(row["subscriber"]) for row in records if row["schedule"]["queue"] == "digest"],
                queue=[code(row["subscriber"]) for row in records if row["status"] in ("held", "queued", "retry")],
                history=[code(row["subscriber"]) for row in records])


def _hold(hold, subject, at):
    keys(hold, "approved authority subject start review end")
    require(hold["approved"] is True and code(hold["subject"]) == subject
            and time(hold["start"]) <= at < time(hold["review"]) <= time(hold["end"]),
            "Missing, stale or out-of-scope hold")
    return dict(store="evidence", subject=subject, authority=code(hold["authority"]),
                review=hold["review"], end=hold["end"])


def deletion(action, target, data):
    """Return a replacement membership snapshot or check an independently observed one."""
    keys(data, "inventory verified email_ref", "hold" + (" retain_until" if action == "contact.expire" else ""))
    subject, at, stores = target["id"], time(target["at"]), data["inventory"]
    keys(stores, "tenant source at digest_email_index " + " ".join(STORES))
    require(all(stores[k] == target[k] for k in ("tenant", "source", "at")), "Wrong inventory scope")
    if data["verified"] is not True:
        return "unverified", {}
    if action == "contact.expire":
        require("retain_until" in data, "Missing retention horizon")
        if time(data["retain_until"]) > at:
            return "retained", {}
    hold = _hold(data["hold"], subject, at) if "hold" in data else None
    after, removed, residual = {}, {}, []
    for name in STORES:
        rows = [code(row) for row in array(stores[name], 1024)]
        eligible = not (name == "evidence" and hold)
        remaining = ([row for row in rows if row != subject]
                     if eligible and action != "deletion.verify" else rows)
        after[name] = remaining
        removed[name] = len(rows) - len(remaining)
        if eligible and subject in remaining:
            residual.append(name)
    # The secondary email lookup can outlive its primary subscriber row.
    mail = code(data["email_ref"])
    index = array(stores["digest_email_index"], 1024)
    kept = []
    for row in index:
        keys(row, "subscriber email_ref")
        who, address = row["subscriber"], code(row["email_ref"])
        if who is not None:
            code(who)
        matched = who == subject or address == mail
        if not matched or action == "deletion.verify":
            kept.append(row.copy())
            if matched and "digest_email_index" not in residual:
                residual.append("digest_email_index")
        else:
            require(who in (None, subject), "Email belongs to another subscriber")
    after["digest_email_index"] = kept
    removed["digest_email_index"] = len(index) - len(kept)
    if action == "deletion.verify":
        return "granted", dict(propagated=not residual, residual=residual, hold=hold)
    return "granted", dict(after=after, removed=removed, hold=hold)


def counts(data):
    """One row per fixed cohort. Deduplicate members before applying the minimum size."""
    keys(data, "threshold groups")
    threshold = integer(data["threshold"], 2, 1024)
    released, suppressed, seen = [], 0, set()
    for group in array(data["groups"]):
        keys(group, "period members")
        name = group["period"]
        require(type(name) is str and len(name) == 7 and name not in seen, "Repeated or invalid period")
        time(name + "-01T00:00:00Z")
        seen.add(name)
        count = len({code(who) for who in array(group["members"], 1024)})
        if count >= threshold:
            released.append(dict(period=name, count=count))
        else:
            suppressed += 1
    return dict(threshold=threshold, suppressed=suppressed, counts=released)


def _expired(expires, at):
    """A standing assignment has an explicit null end. Any dated assignment ends at expiry."""
    return expires is not None and time(expires) <= at


def account_review(target, data, roles):
    keys(data, "last_active interval_days role expires")
    role = code(data["role"])
    require(role in roles and role != "visitor", "Expected an operator role")
    at, last = time(target["at"]), time(data["last_active"])
    require(last <= at, "Future activity")
    dormant = at - last >= timedelta(days=integer(data["interval_days"], 1, 3650))
    expired = _expired(data["expires"], at)
    return dict(account=target["id"], role=role, expires=data["expires"], dormant=dormant,
                recommendation="suspend" if expired or dormant else "keep")


def role_review(at, data, roles):
    keys(data, "owner sample")
    cutoff = time(at)
    owner, findings, seen = code(data["owner"]), [], set()
    for row in array(data["sample"]):
        keys(row, "account role expires")
        account, role = code(row["account"]), code(row["role"])
        require(role in roles and (account, role) not in seen, "Unknown or duplicate assignment")
        seen.add((account, role))
        if _expired(row["expires"], cutoff):
            findings.append(dict(account=account, role=role, issue="expired", owner=owner))
    require(seen, "Empty review")
    return dict(month=at[:7], sampled=len(seen), findings=findings, signed_off=False)
