"""Compare an authorized private reconstruction with an independent C082 ledger."""

from policy.model import require
from schemas import read_snapshot

from .service import replay


def reconcile_ledger(panel, database):
    """Check one lot in a dedicated ledger. Never expose watch or delivery details."""
    decision = replay(panel)
    require(decision["status"] == "reconstructed", "Internal reconstruction required")
    scope = {k: decision["scope"][k] for k in ("source_key", "tenant", "selector", "tender_id", "lot")}
    # The new reader internally compares against a complete rebuild at one SQLite read version.
    ledger = read_snapshot(database, [scope])
    events = [event for event in ledger["events"] if event["known_at"] <= panel["at"]]
    require(len(events) == len(decision["history"]), "Missing ledger revision")
    source = None
    for event, row in zip(events, decision["history"], strict=True):
        if "deadline" in row["fields"]:
            source = row
        citation = event["citations"].get("deadline")
        require(source is not None and citation and citation.get("receipt"), "Missing deadline evidence")
        receipt = citation["receipt"]
        require(event["scope"] == scope and event["revision"] == row["revision"]
                and event["known_at"] == row["shown_at"]
                and event["facts"].get("deadline") == source["fields"]["deadline"]["value"]
                and all(receipt.get(k) == source[k] for k in ("sha256", "observed_at", "url")),
                "Ledger evidence differs")
    return dict(revisions=len(events), projection_sha256=decision["projection_sha256"],
                last_chain=events[-1]["chain"])
