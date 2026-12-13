"""Private rehearsal examples on reserved hosts with invented opaque watch IDs."""
from copy import deepcopy
from hashlib import sha256

from identity.fixtures import delivery
from revisions.fixtures import amend, notice


def example(action, **options):
    return dict(action=action, retention="approved_private", **options)


def _bulk(count, watchers):
    items = []
    for i in range(count):
        request = notice(f"NIT-0{i}", mode="current")
        request["panel"]["invitation"]["delivery"]["record"] = f"bridge-{i}"
        request["watches"] = [dict(scope=request["scope"], watcher=f"reader{w}", channel="inbox")
                              for w in range(watchers)]
        items.append(request)
    return items


def fixture(n):
    if n == 1:
        return example("identity", deliveries=[delivery(reference="07"),
                       delivery(buyer="roads", source="paving", reference="07")])
    if n == 2:
        return example("identity", deliveries=[delivery(reference="08")],
                       document=dict(id="notice-file", tender_id="T0"))
    if n == 4:
        return example("identity", deliveries=[delivery(reference="09", deadline="2026-05-04")])
    if n == 5:
        return example("identity", deliveries=[delivery(reference="10", extra_hash="H"),
                       delivery(reference="10", seq=2, extra_hash="H2")])
    if n in (11, 12, 14):
        return example("benchmark", workload={11: "latest", 12: "timeline", 14: "predicate"}[n],
                       rows=1_000_000 if n == 12 else 3000, key="T4" if n == 12 else "S3", limit=5)
    if n == 15:
        return example("benchmark", workload="writes", rows=4000, width=512, sample=dict(
            rows=4000, width=512,
            baseline_ns=[8514747, 2868811, 2853450, 2962667, 3148477, 3548281, 6142985, 3194735, 5249760],
            indexed_ns=[26133033, 12153460, 10319201, 11062603, 12055926, 12041242, 11620385,
                        12914505, 10846615]))
    base = notice("NIT-07", mode="current")
    extension = amend(base)
    history = [base, extension]
    if n == 3:
        return example("publish", requests=[base, deepcopy(base)])
    if n == 6:
        return example("crash", requests=[base])
    if n == 7:
        return example("snapshot", requests=history)
    if n == 8:
        return example("lock", requests=[base], timeout_ms=2000)
    if n == 9:
        changes = [base]
        old = "Galvanized steel"
        for i in range(3):
            new = f"Steel grade {i+1}"
            changes.append(amend(changes[-1], f"p2 | 8 | specification | {old} | {new}", eid=f"s{i}"))
            old = new
        changes.extend([amend(changes[-1], eid="delay"),
                        amend(changes[-1], "p2 | 4 | deadline | 2026-05-10T14:00 | 2026-05-18T14:00",
                              eid="later")])
        return example("race", requests=changes)
    if n == 10:
        return example("retry_after_timeout", requests=history)
    if n == 13:
        return example("partition", requests=history, ranges=[
            dict(start="2026-03-01", end="2026-03-10", retire=True),
            dict(start="2026-03-10", end="2026-04-01", retire=False)])
    if n == 24:
        return example("audit_files", requests=history, files=[
            dict(id="retained-rate-card", scope=base["scope"], revision=3,
                 sha256=sha256(b"Old rate card").hexdigest())])
    if n == 17:
        history = _bulk(8, 125)
    if n == 19:
        history = _bulk(2, 100)
    if n in (22, 25):
        history = _bulk(1, 10)
    steps = {
        16: ["online_expand", "finish", "cutover"],
        17: ["expand", "finish", "cutover"],
        18: ["expand", "old_client"],
        19: ["expand", dict(batches=1), "cutover"],
        20: ["expand", dict(batches=1), "cutover", "finish", "cutover"],
        21: ["expand", "finish", "cutover", "retire", "old_client"],
        22: ["expand", dict(batches=4), "reopen", "finish", "cutover"],
        23: ["expand", "drift"],
        25: ["expand", dict(batches=6), "rollback_batch", "reopen", "finish", "cutover"],
        26: ["expand", "finish", "cutover", "reopen", "inspect"],
    }[n]
    data = example("migrate", requests=history, batch_size={17: 100, 19: 199}.get(n, 1), steps=steps)
    if n == 26:
        # A retained timing from a separate local run, excluding this receipt.
        data["timing_receipt"] = dict(
            elapsed_us=73900,
            snapshot_sha256="bbcd5aa248acf8b312d3f7535986b6f5abc77684f6567b867ca2482bfeea80a5",
            run_sha256="a8b651c84fa57cc3ed3d5ef0fd1795c7cdd0023aedfb8cd7f20a6c22570c9b27")
    return data
