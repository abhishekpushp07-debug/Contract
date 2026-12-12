"""Validate the source roster and assess operational handover coverage."""

from datetime import date

from .validation import clock, fields, flag, key, require


ROLES = ("steward", "maintainer", "rights_reviewer", "on_call")
CHANNELS = ("discovery", "amendment", "document")


def roster(source, now):
    fields(source, "id revision roles channels", "transfer help pager leave backup retrieval")
    fields(source["channels"], " ".join(CHANNELS))
    fields(source["roles"], optional=" ".join(ROLES))
    roles = {name: key(value) if (value := source["roles"].get(name)) is not None else None
             for name in ROLES}
    gaps = []
    if "transfer" in source:
        transfer = source["transfer"]
        fields(transfer, "maintainer reachable")
        new = key(transfer["maintainer"])
        if flag(transfer["reachable"]):
            roles["maintainer"] = new
        else:
            gaps.append("maintainer_unreachable")

    helpdesk = None
    if "help" in source:
        address = source["help"]
        fields(address, "contact revised_on")
        stamp = address["revised_on"]
        require(isinstance(stamp, str) and date.fromisoformat(stamp).isoformat() == stamp
                and date.fromisoformat(stamp) <= now.date(), "Invalid helpdesk revision date")
        helpdesk = dict(contact=key(address["contact"]), revised_on=stamp)

    missing = [role for role in ROLES if not roles[role]]
    gaps.extend("missing_" + role for role in missing)
    pager = None
    if "pager" in source:
        test = source["pager"]
        fields(test, "recipient at reached")
        when = clock(test["at"])
        require(when <= now and when.weekday() >= 5 and key(test["recipient"]) == roles["on_call"],
                "Expected a weekend test of the current on-call recipient")
        pager = dict(test)
        if not flag(test["reached"]):
            gaps.append("pager_unreachable")
    else:
        gaps.append("pager_untested")

    backup = None
    if "backup" in source:
        row = source["backup"]
        fields(row, "steward reachable")
        require(key(row["steward"]) != roles["steward"], "Backup must be distinct")
        if flag(row["reachable"]):
            backup = row["steward"]
    if flag(source.get("leave", False)) and not backup:
        gaps.append("backup_unconfirmed")

    retrieval = source.get("retrieval", "pending")
    require(retrieval in ("pending", "blocked", "allowed"), "Unknown retrieval decision")
    return dict(id=key(source["id"]), revision=key(source["revision"]), roles=roles,
                missing=missing, help=helpdesk, retrieval=retrieval,
                handover=dict(status="unresolved" if gaps else "covered", gaps=gaps,
                              pager=pager, backup=backup))
