"""Project the verified history onto a private copy of the report."""
from .metadata import utc


def annotate(report, now):
    previous = {}
    avoided = 0
    for check in report["checks"]:
        if "accepted" not in check:
            continue
        key, current = check["key"], check["accepted"]
        prior = previous.get(key)
        if check["result"] == "reused":
            # The store verified the predecessor's bytes before accepting this 304.
            check["estimated_avoided_body_bytes"] = prior["size"]
            avoided += prior["size"]
        elif prior and prior["etag"] and current["etag"]:
            same_tag = prior["etag"] == current["etag"]
            same_bytes = prior["sha256"] == current["sha256"]
            if not same_tag and same_bytes:
                check["etag_changed_same_bytes"] = True
            elif same_tag and not same_bytes:
                tag = current["etag"]
                check["validator_conflict"] = dict(
                    etag=tag, strength="weak" if tag.startswith("W/") else "strong",
                    previous_full_at=prior["full_at"])
        previous[key] = current

    stale = {}
    for item in report["representations"]:
        item["byte_revision_count"] = len(item["versions"])
        current, plan = item["current"], item["next"]
        if current and plan["due"]:
            deadline = current["fresh_until"]
            reason = plan["reason"] if plan["reason"] in ("periodic", "recovery") else "expired"
            stale.setdefault(item["source_key"], []).append(dict(
                key=item["key"], url=item["url"], sha256=current["sha256"], reason=reason,
                checked_at=current["checked_at"], fresh_until=deadline,
                overdue_seconds=max(0, int((now - utc(deadline)).total_seconds()))))
    report.update(estimated_avoided_body_bytes=avoided, stale_by_source=stale)
