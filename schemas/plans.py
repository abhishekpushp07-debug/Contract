"""Bounded, synthetic SQL workloads. Compare real planner choices, not estimated latency."""
from contextlib import closing
import re
import sqlite3
from statistics import median
from time import perf_counter_ns

from policy.model import fields, require
from .runner import number

TABLE = "CREATE TABLE observations(tick INTEGER PRIMARY KEY, source TEXT, tender TEXT, payload BLOB)"
LOAD = """WITH RECURSIVE ids(i) AS
          (VALUES(1) UNION ALL SELECT i+1 FROM ids WHERE i<?)
          INSERT INTO observations SELECT i,'S'||(1+(i-1)%8),'T'||(1+(i-1)%100),zeroblob(?) FROM ids"""


def _plan(db, sql, args):
    lines = [r[3].upper() for r in db.execute("EXPLAIN QUERY PLAN " + sql, args)]
    return dict(search=any("SEARCH OBSERVATIONS" in x for x in lines),
                scan=any("SCAN OBSERVATIONS" in x for x in lines),
                sort=any("TEMP B-TREE" in x for x in lines),
                indexes=[m[1].lower() for x in lines
                         if (m := re.search(r"USING (?:COVERING )?INDEX (\w+)", x))])


def write_sample(rows, width, wide):
    """Return measured growth and elapsed time for a single fresh insert workload."""
    number(rows, 10000)
    number(width, 1024)
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("PRAGMA page_size=4096")
        db.execute(TABLE)
        if wide:
            db.execute("CREATE INDEX wide ON observations(source,tender,payload,tick)")
        before = db.execute("PRAGMA page_count").fetchone()[0]
        start = perf_counter_ns()
        db.execute(LOAD, (rows, width))
        db.commit()
        elapsed = perf_counter_ns() - start
        after = db.execute("PRAGMA page_count").fetchone()[0]
        return (after-before)*4096, elapsed


def measure(data):
    workload = data["workload"]
    rows = number(data["rows"], 1_000_000)
    report = dict(synthetic=True, rows=rows)
    if workload == "writes":
        fields(data, "action retention workload rows width", "sample")
        width = data["width"]
        baseline, _ = write_sample(rows, width, False)
        indexed, _ = write_sample(rows, width, True)
        if "sample" in data:
            sample = data["sample"]
            fields(sample, "rows width baseline_ns indexed_ns")
            a, b = sample["baseline_ns"], sample["indexed_ns"]
            require(type(sample["rows"]) is int and type(sample["width"]) is int
                    and (sample["rows"], sample["width"]) == (rows, width)
                    and isinstance(a, list) and isinstance(b, list)
                    and 1 <= len(a) == len(b) <= 31, "Mismatched insert measurements")
            for ns in a + b:
                number(ns, 86_400_000_000_000)
            report["supplied_median_ns"] = [median(a), median(b)]
            report["supplied_rows_per_second"] = [int(rows * 1e9 / median(s)) for s in (a, b)]
        return dict(report, baseline_bytes=baseline, indexed_bytes=indexed,
                    extra_bytes=indexed-baseline, recommendation="review_write_cost")
    fields(data, "action retention workload rows limit key")
    require(workload in ("latest", "timeline", "predicate"), "Unknown workload")
    limit = number(data["limit"], 100)
    timeline = workload == "timeline"
    key = data["key"]
    require(re.fullmatch(r"T(?:[1-9][0-9]?|100)" if timeline else r"S[1-8]", key),
            "Key outside synthetic population")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(TABLE)
        db.execute(LOAD, (rows, 0))
        column = "tender" if timeline else "source"
        db.execute(f"CREATE INDEX newest_{column} ON observations({column},tick DESC)")
        sql = f"SELECT tick FROM observations WHERE {column}=? ORDER BY tick DESC LIMIT ?"
        args = (key, limit)
        report.update(count=db.execute("SELECT count(*) FROM observations").fetchone()[0],
                      plan=_plan(db, sql, args), key=key,
                      ticks=[r[0] for r in db.execute(sql, args)])
        if workload == "predicate":
            revised = sql.replace("source=?", "lower(source)=?")
            args = (key.lower(), limit)
            change = _plan(db, revised, args)
            db.execute("CREATE INDEX folded_source ON observations(lower(source),tick DESC)")
            # A different SQL comment avoids statement-cache reuse after DDL.
            fixed = _plan(db, revised + " /* replan */", args)
            require([r[0] for r in db.execute(revised, args)] == report["ticks"],
                    "Predicate changed workload meaning")
            report.update(regression=change, corrected=fixed)
        return report
