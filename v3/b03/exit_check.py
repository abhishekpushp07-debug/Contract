"""B03 exit (offline): account for every window row, run both identity controls, then score AAI or report its gap."""
from v3.b03 import accounting as A
from v3.b03 import coverage as C
from v3.b03 import tender_ids as T


def publish_partition(previous, candidate_id, complete):
    """Rollback rule: hold an incomplete partition and keep serving the previous complete one."""
    if complete:
        return {"serving": candidate_id, "held": None}
    return {"serving": previous["id"], "held": candidate_id}


def exit_check(window, vssc_attachment, parents, rail_docs, aai_rows, aai_history, previous, candidate_id):
    """B03-exit Every row has a disposition, both identity controls hold and AAI is scored or reported as a gap."""
    rows, records, ledger = window
    disposition = A.window_dispositions(rows, records)
    rows_out = A.reconcile(rows, disposition, ledger)
    shared = T.merge_links([T.link_extension(vssc_attachment, parents, listed_under=p)
                            for p in sorted(set(parents.values()))])
    one_doc = {"files": len(shared["files"]), "parents": shared["parents"],
               "pass": len(shared["files"]) == 1 and len(shared["parents"]) >= 2}
    rail = T.link_rail_documents(rail_docs)
    two_docs = {"events": rail["event_count"], "documents": rail["document_count"],
                "invitations": len(rail["invitations"]),
                "pass": rail["event_count"] == 1 and rail["document_count"] == 2 and len(rail["invitations"]) == 1}
    aai = C.compare_aai(C.validate_aai(aai_rows), aai_history)
    complete = rows_out["rows_reconciled"] and one_doc["pass"] and two_docs["pass"]
    return {"rows": rows_out, "one_document_two_notices": one_doc, "two_documents_one_event": two_docs,
            "aai": {"status": aai["status"], "detail": aai.get("match_rate") or aai.get("reason")},
            "window_accounted": rows_out["rows_reconciled"], "offline_pass": complete and aai["status"] in
            ("compared", "unavailable"), "partition": publish_partition(previous, candidate_id, complete)}
