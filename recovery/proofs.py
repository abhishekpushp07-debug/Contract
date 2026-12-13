"""Independent scenario expectations and deliberately unsafe recovery decisions."""
from copy import deepcopy
import json

from identity.model import encode
from policy.model import require
from revisions.model import digest

from .fixtures import fixture
from .model import replay


CHECKS = {
    1: ("18 minutes of metadata loss exceeds 10 minutes by eight", "Incorrect RPO pass"),
    2: ("Attachments took 110 minutes against 120", "Attachment retrieval time omitted"),
    3: ("First parse 12 minutes late", "Web startup counted as recovery"),
    4: ("Invalid marker stops the restore", "Unverified snapshot accepted"),
    5: ("Only version-8 reconstructed the marked plaintext", "File presence substituted for key evidence"),
    6: ("Missing H1 blocks signoff despite available H2", "History wrongly marked complete"),
    7: ("Original database still has one alert and one revision", "Source database overwritten"),
    8: ("Keep the 01:00 H2 separately from the midnight inventory", "Newer evidence discarded"),
    9: ("Hold the worker until the registry is loaded", "Unauthorized stale route started"),
    10: ("Look back one verified page and retry page 5", "Uncommitted page skipped"),
    11: ("Replay retains one copy of revision 2", "Repeated revision appended twice"),
    12: ("Both revisions recovered from an empty index", "Empty unverified search index activated"),
    13: ("Two budgeted starts out of twenty sources", "Unbounded concurrent backfill"),
    14: ("Accepted X prevents resending the older key", "Duplicate message after external acceptance"),
    15: ("Confirmed key removed from the pending plan", "Second acceptance of a delivered alert"),
    16: ("B takes the board queue after A loses its lease", "Disabled region holds a permanent lease"),
    17: ("09:10 request to 10:05 verification took 55 minutes", "Copy time mistaken for verification"),
    18: ("Changed deadline and revised BOQ digest both match", "Record existence substituted for verification"),
    19: ("Report the missing 1 April full backup", "Missing weekly backup hidden"),
    20: ("Retain A when B fails its checksum", "Damaged replica promoted"),
    21: ("Route replacement is attributable to duty at 00:48 UTC", "Unattributed privilege change"),
    22: ("Designated alternate completes the rehearsal", "Single operator dependency concealed"),
    23: ("Reapply the deletion and omit the route", "Deleted subscriber restored publicly"),
    24: ("Restore KMS and objects before the database", "Database started independently"),
    25: ("Retain timestamped decisions and hashes from B", "Verbal success without archived evidence"),
    26: ("Failed cursor and evidence checks prevent signoff", "Host boot substituted for service health"),
}


def verify(n, r):
    metrics = r["measured"]
    obj, acquisition, backup = metrics["objectives"], r["acquisition"], r["backup"]
    first = r.get("dispatch", {}).get("decisions", [None])[0]
    if n == 1:
        ok = obj["metadata"] == dict(seconds=1080, target_seconds=600, over_seconds=480, met=False)
    elif n == 2:
        ok = obj["attachments"] == dict(seconds=6600, target_seconds=7200, over_seconds=0, met=True)
    elif n == 3:
        ok = obj["discovery"] == dict(seconds=2520, target_seconds=1800, over_seconds=720, met=False)
    elif n == 4:
        ok = not backup["usable"] and not backup["marker_valid"] and "database" not in r
    elif n == 5:
        ok = backup["usable"] and backup["key_trials"] == 2 and backup["usable_key_ref"] == "version-8"
    elif n == 6:
        ok = r["evidence"]["missing_versions"] == ["H1"] and r["versions"]["post_checkpoint"] == ["H2"]
    elif n == 7:
        db = r["database"]
        ok = (db["isolated"] and db["source_before"] == db["source_after"] and db["revisions"] == 2
              and db["source_after"]["revisions"] == db["source_after"]["alerts"] == 1)
    elif n == 8:
        ok = (r["versions"] == dict(checkpoint=["H1"], post_checkpoint=["H2"]) and
              r["evidence"]["mismatched_links"] == 0 and backup["at"] == "2026-04-08T00:00:00Z")
    elif n == 9:
        ok = acquisition["paused"] and not acquisition["batch"] and "registry_unavailable_at_start" in r["blockers"]
    elif n == 10:
        q = acquisition["batch"][0]
        ok = q["verified"] == q["resume_page"] == 4 and q["retry_page"] == 5
    elif n == 11:
        ok = (r["database"]["deduplicated"] == 1 and r["database"]["revisions"] == 2 and
              [v["request"] for v in r["evidence"]["checked"]] == ["original", "extension"])
    elif n == 12:
        index = r["search"]
        ok = (index["initial"] == 0 and index["rebuilt"] == 2 == len(index["documents"]) and
              index["sampled_revisions"] == [1, 2] and index["documents"][-1]["deadline"] == "2026-05-17T14:00")
    elif n == 13:
        ok = (acquisition["registered"] == 20 and acquisition["deferred"] == 18 and
              [(q["source"], q["initial_requests"], q["per_minute"]) for q in acquisition["batch"]]
              == [("board", 1, 2), ("works-1", 1, 2)])
    elif n in (14, 15):
        ok = (first["status"] == ("accepted" if n == 14 else "delivered") and
              first["provider_id"] == first["receipts"][0]["provider_id"] == "X" and
              first["accepted_at"] < backup["at"] and first["matched"] and first["attempts"] == 1 and
              first["action"] == "suppress_prior_acceptance" and first["key"] not in r["resume_keys"] and
              r["dispatch"]["duplicate_deliveries"] == 0)
    elif n == 16:
        ok = (r["region"]["disabled"] == ["A"] and acquisition["region"] == "B" and
              r["region"]["previous_lease_expired"] and acquisition["batch"][0]["source"] == "board")
    elif n == 17:
        ok = metrics["recovery_seconds"] == 3300
    elif n == 18:
        link = r["evidence"]["checked"][-1]
        ok = (link.get("verified") and link["deadline"] == "2026-05-17T14:00" and
              link["boq_sha256"] == "eb5e3f1a167af33b95056a23c577261e5180100911c056b8a1f27074c3dd2a74")
    elif n == 19:
        ok = metrics["weekly_gaps"] == ["2026-04-01T00:00:00Z"] and "weekly_backup_gap" in r["blockers"]
    elif n == 20:
        ok = not r["region"]["replica_matches"] and r["region"]["target"] == "A"
    elif n == 21:
        ok = r["access"]["manual"] == [dict(at="2026-04-08T00:48:00Z", actor="duty",
                expired="route-2", replacement="route-3", action="replace_expired_route_key")]
    elif n == 22:
        ok = not r["access"]["primary_present"] and r["access"]["operator"] == "reserve" and r["drill_signed_off"]
    elif n == 23:
        ok = (r["dispatch"]["deletions_applied"] == 1 and not r["dispatch"]["active_routes"] and
              all(d["action"] == "deleted" for d in r["dispatch"]["decisions"]) and
              not r["publication_allowed"] and not r["resume_keys"])
    elif n == 24:
        ok = r["access"]["dependency_order"] == ["kms", "objects", "database"]
    elif n == 25:
        archived = r.get("archive", {})
        ok = (archived.get("region") == "B" and archived["at"] == "2026-04-08T02:20:00Z" and
              archived["decision_sha256"] == digest({k: v for k, v in r.items() if k != "archive"}) and
              len(archived["backup_sha256"]) == len(archived["tail_sha256"]) == 64)
    elif n == 26:
        ok = (r["blockers"] == ["cursor_unverified", "mismatched_links"] and
              not r["drill_signed_off"] and not r["resume_alerts"] and not r["resume_keys"])
    else:
        raise ValueError("Unknown recovery example")
    require(ok, CHECKS[n][1])
    expected = n not in (1, 3, 4, 6, 9, 19, 20, 26)
    require(r["drill_signed_off"] is expected and r["resume_alerts"] is expected
            and (expected or not r["resume_keys"]) and r["production_sends"] == 0,
            "Incorrect resumption gate")


def mutate(n, r):
    obj, acq = r["measured"]["objectives"], r["acquisition"]
    if n == 1:
        obj["metadata"].update(met=True, over_seconds=0)
    elif n == 2:
        obj["attachments"]["seconds"] = 0
    elif n == 3:
        obj["discovery"].update(seconds=120, met=True, over_seconds=0)
    elif n == 4:
        r["backup"]["usable"] = True
    elif n == 5:
        r["backup"].update(key_trials=0, usable_key_ref=None, usable=True)
    elif n == 6:
        r["evidence"]["missing_versions"].clear()
    elif n == 7:
        r["database"].update(isolated=False, source_after=dict(revisions=2, alerts=2))
    elif n == 8:
        r["versions"]["post_checkpoint"].clear()
    elif n == 9:
        acq.update(paused=False, batch=[dict(source="board", grant="stale-1")])
    elif n == 10:
        acq["batch"][0].update(resume_page=6, retry_page=6)
    elif n == 11:
        r["database"].update(deduplicated=0, revisions=3)
        r["evidence"]["checked"].append(deepcopy(r["evidence"]["checked"][-1]))
    elif n == 12:
        r["search"].update(documents=[], rebuilt=0, sampled_revisions=[])
    elif n == 13:
        acq.update(batch=[dict(source="board")] + [dict(source=f"works-{i}") for i in range(1, 20)],
                   deferred=0)
    elif n in (14, 15):
        first = r["dispatch"]["decisions"][0]
        r["resume_keys"].append(first["key"])
        first.update(attempts=2, status="accepted", action="send_again")
        r["dispatch"]["duplicate_deliveries"] = 1
    elif n == 16:
        r["region"].update(previous_lease_expired=False)
        acq.update(region="A", batch=[])
    elif n == 17:
        r["measured"]["recovery_seconds"] = 1200
    elif n == 18:
        r["evidence"]["checked"][-1] = dict(exists=True)
    elif n == 19:
        r["measured"]["weekly_gaps"].clear()
        r["blockers"].clear()
    elif n == 20:
        r["region"]["target"] = "B"
    elif n == 21:
        r["access"]["manual"] = [dict(action="replace_expired_route_key")]
    elif n == 22:
        r["access"].update(operator="duty", primary_present=True)
    elif n == 23:
        r.update(publication_allowed=True)
        r["dispatch"].update(active_routes=1, deletions_applied=0)
    elif n == 24:
        r["access"]["dependency_order"] = ["database", "kms", "objects"]
    elif n == 25:
        r["archive"] = dict(status="reported_success")
    elif n == 26:
        r.update(drill_signed_off=True, resume_alerts=True, blockers=[])


def prove(n):
    data = fixture(n)
    result = replay(data)
    verify(n, result)
    encoded = encode(data)
    for hook in (dict, lambda pairs: dict(reversed(pairs))):
        restored = json.loads(encoded, object_pairs_hook=hook)
        require(encode(replay(restored)) == encode(result), "Unstable serialized recovery replay")
    faulty = deepcopy(result)
    mutate(n, faulty)
    expected, reason = CHECKS[n]
    try:
        verify(n, faulty)
    except ValueError as error:
        require(str(error) == reason, "Unrelated failure")
    else:
        raise AssertionError("Recovery error escaped detection")
    return dict(case=f"P086.{n:02}", pocket=f"C086.{n - (n > 4):02}", fixture=data, input_sha256=digest(data),
                expected=expected, decision=result, result="pass", replay="pass", mutation_detected=reason)
