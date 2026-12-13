"""Synthetic, private queue journals. Every recipe expands to ordinary caller events."""
from cadence.core import source_key
from .model import LANES, plus, token


def at(second):
    return plus("2026-12-01T09:00:00Z", second)


def profile(alias):
    return dict(identity=dict(buyer="works", source_id="board-" + alias, tenant="district-" + alias),
                entry="https://board.example/" + alias + "/register",
                review=dict(operator="desk", withdrawal="stop-" + alias, reference="trial-" + alias,
                            actions=list(LANES), concurrent=64, per_minute=200,
                            valid_from=at(0), renew_at=at(86400)))


def panel(steps, **limits):
    return dict(seed="trial-01", hosts={"board.example": dict(concurrent=64, per_minute=200)},
                sources={alias: profile(alias) for alias in ("A", "B")}, limits=limits, steps=steps)


def job(name, kind="discovery", source="A", ready=0, before=7200, **attrs):
    return dict(id=name, source=source, kind=kind, ready=at(ready), before=at(before), **attrs)


def many(prefix, n, kind):
    return [job(f"{prefix}{i}", kind) for i in range(n)]


def submit(jobs, when=0):
    return dict(op="enqueue", at=at(when), jobs=jobs)


def claim(worker="reader", when=0, lane="any"):
    return dict(op="claim", worker=worker, at=at(when), lane=lane)


def event(op, when):
    return dict(op=op, at=at(when))


def report(op, name, when, *, worker="reader", attempt=1, started=0, source="A", **attrs):
    key = source_key(profile(source)["identity"])
    lease = token("trial-01", key, name, worker, attempt, at(started))
    if op == "commit":
        attrs = dict(dict(reference="receipt-" + name, complete=True), **attrs)
    if op == "fail":
        attrs = dict(dict(reason="interrupted", sample="sample-" + name), **attrs)
    return dict(op=op, at=at(when), job=name, worker=worker, source=source, token=lease, **attrs)


def fixture(n):
    if n == 1:
        return panel([submit(many("scan", 100, "ocr") + [job("revision", "amendment")]),
                      claim(lane="metadata")])
    if n == 2:
        result = panel([submit([job("a"), job("b", source="B"), job("c")]),
                        claim("one"), claim("two"), claim("three")])
        result["hosts"]["board.example"]["concurrent"] = 2
        return result
    if n == 3:
        return panel([submit(many("draw", 3, "raster") + [job("index")]),
                      claim("one", lane="cpu"), claim("two", lane="cpu"),
                      claim("three", lane="cpu"), claim("reader", lane="metadata")], cpu=2)
    if n == 4:
        return panel([submit(many("http", 100, "discovery"))] +
                     [claim(f"reader{i}") for i in range(9)], io=8)
    if n == 5:
        return panel([submit(many("scan", 4, "ocr"))] +
                     [claim(f"ocr{i}") for i in range(4)], cpu=6, ocr_per_tenant=3)
    if n == 6:
        return panel([submit([job("early", ready=3000), job("priority", "amendment", ready=3900)]),
                      event("tick", 3780)])
    if n == 7:
        return panel([submit(many("busy", 30, "discovery") + [job("small", source="B")]),
                      claim("first"), claim("second")])
    if n == 8:
        return panel([submit([job("old", "archive"), job("routine"), job("later", "amendment")]),
                      submit([job("revision", "amendment", ready=20, before=55)], 20),
                      claim(when=20)])
    if n == 9:
        return panel([submit([job("index")]), claim(), report("renew", "index", 10),
                      claim("second", 16)])
    if n == 10:
        return panel([submit([job("index")]), claim(), claim("rescuer", 16), claim("other", 16),
                      report("commit", "index", 17), report("commit", "index", 17, attempt=2,
                                                           worker="rescuer", started=16)])
    if n == 11:
        return panel([submit([job("rev7", "ocr", target="BOQ", revision=7)]),
                      submit([job("rev8", "ocr", target="BOQ", revision=8)], 1),
                      claim(when=1), report("commit", "rev8", 2, started=1)])
    if n == 12:
        return panel([submit([job("scan", "ocr")]), claim(), event("tick", 31)],
                     wall_seconds=30, lease_seconds=45)
    if n == 13:
        return panel([submit([job("scan", "ocr")]), claim(),
                      report("fail", "scan", 1, reason="invalid_format"), claim(when=46),
                      report("fail", "scan", 47, reason="invalid_format", attempt=2, started=46),
                      claim(when=100)])
    if n == 14:
        return panel([submit([job("bad")]), claim(), report("fail", "bad", 1, reason="parser_error")])
    if n == 15:
        return panel([submit(many("file", 10, "download"))] +
                     [claim(f"work{i}") for i in range(10)] +
                     [report("fail", f"file{i}", 1, worker=f"work{i}") for i in range(10)],
                     io=12, files=10)
    if n == 16:
        steps = [submit([job(f"page{i}", page=i) for i in range(1, 5)])]
        for i in range(1, 5):
            steps.extend([claim(when=i), report("commit" if i <= 3 else "fail", f"page{i}", i, started=i)])
        return panel(steps + [event("restart", 5)])
    if n == 17:
        return panel([submit([job("part", "download")]), claim(),
                      report("commit", "part", 1, complete=False), report("shutdown", "part", 2)])
    if n == 18:
        return panel([submit(many("first", 100, "archive")), event("sample", 0),
                      submit(many("next", 50, "archive"), 300)])
    if n == 19:
        return panel([submit(many("backfill", 1000, "archive")),
                      submit([job("extra", "archive"), job("critical", "amendment")]), claim()])
    if n == 20:
        steps = [submit([job("heartbeat")]), claim(), report("commit", "heartbeat", 0),
                 submit(many("old", 21, "archive"))]
        for i in range(20):
            steps.extend([claim(when=i), report("commit", f"old{i}", i, started=i)])
        return panel(steps + [claim(when=20), submit([job("live")], 21), claim(when=21)],
                     archive_per_minute=20)
    if n == 21:
        return panel([submit([job("urgent", "amendment")]), submit(many("new", 20, "ocr"), 420)])
    if n == 22:
        return panel([submit([job("index")]), claim(), event("restart", 15), claim("backup", 15),
                      report("commit", "index", 16, attempt=2, worker="backup",
                             started=15, reference="verified"), event("restart", 17),
                      report("commit", "index", 18, reference="stale")])
    if n == 23:
        return panel([submit([job("index")]), claim(), event("tick", 10)], heartbeat_seconds=5)
    if n == 24:
        return panel([submit(many("preview", 1000, "preview")), claim("subscriber"),
                      claim("more"), submit([job("collect", source="B")], 1), claim("reader", 1)],
                     preview_per_tenant=1)
    if n == 25:
        steps = [submit(many("scan", 330, "ocr")), event("sample", 0)]
        for i in range(40):
            steps.extend([claim(when=i), report("commit", f"scan{i}", i, started=i)])
        return panel(steps + [submit(many("incoming", 10, "ocr"), 60)])
    if n == 26:
        return panel([submit([job("late", "ocr")]), submit([job("fresh")], 301), claim(when=301),
                      report("commit", "fresh", 302, started=301)])
    raise ValueError("Unsupported scenario")
