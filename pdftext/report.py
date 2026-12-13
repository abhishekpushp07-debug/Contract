"""Private evidence reports for a caller's saved PDF."""
from contextlib import closing
from pathlib import Path
from random import Random
import sqlite3
from tempfile import TemporaryDirectory

from budget.model import fields, number
from policy.model import require
from .reader import Reader, _checked_json, bind, extract_page


class _Interrupted(Exception):
    pass


def _restart(source, reader, stop):
    def committed(n, pin):
        if n == stop:
            raise _Interrupted(pin)

    with TemporaryDirectory() as folder:
        path = Path(folder)/"journal"
        try:
            with closing(sqlite3.connect(path)) as db:
                reader.resume(db, after_commit=committed)
        except _Interrupted as error:
            pin = error.args[0]
        else:
            raise ValueError("Missing interruption")
        restored = Reader(source, reader.version)
        with closing(sqlite3.connect(path)) as db:
            run = restored.resume(db, pin)
        run["previous_checkpoint"] = pin
        return run


def _compare(source, pages):
    baseline = Reader(source, "A")
    prior = [baseline.extract_page(row["hash"], row["page"]) for row in pages]
    changes = []
    for a, b in zip(prior, pages, strict=True):
        for left, right in zip(a["spans"], b["spans"], strict=True):
            if left != right:
                changes.append(dict(page=a["page"], span=left["id"], A=left["search"], B=right["search"]))
    return dict(versions=["A", "B"], previous=prior, changes=changes)


def _report(data):
    fields(data, "source hash", "page version quote compare interrupt_after sample")
    source, sha = data["source"], data["hash"]
    require(type(data.get("compare", False)) is bool, "Invalid comparison flag")
    with bind(source, data.get("version", "B")) as reader:
        require(sha == reader.sha256, "Digest mismatch")
        count = reader.page_count
        selected = range(1, count+1)
        output = dict(hash=sha, scope=reader.scope, version=reader.version, page_count=count,
                      tasks=reader.tasks, access="private", network_started=False,
                      download_allowed=False, publication_allowed=False)
        if "page" in data:
            selected = [number(data["page"], count)]
        if "interrupt_after" in data:
            require("page" not in data, "Restart requires whole PDF")
            result = _restart(source, reader, number(data["interrupt_after"], count-1))
            pages = result.pop("pages")
            output["restart"] = result
        else:
            pages = [extract_page(sha, n) for n in selected]
        output["pages"] = pages
        output["complete"] = len(pages) == count and all(p["status"] in ("complete", "blank") for p in pages)
        if "quote" in data:
            q = data["quote"]
            fields(q, "page text", "occurrence")
            require(number(q["page"], count) in selected, "Quotation outside selection")
            output["locator"] = reader.reopen(reader.quote(sha, **q))
        if data.get("compare"):
            require(reader.version == "B", "Use B for comparisons")
            output["comparison"] = _compare(source, pages)
        if "sample" in data:
            spec = data["sample"]
            fields(spec, "seed count")
            sample = Random(number(spec["seed"], 2**32-1, minimum=0)).sample(
                selected, number(spec["count"], min(16, len(pages))))
            output["sample"] = []
            for n in sorted(sample):
                page = extract_page(sha, n)
                span = next((s for s in page["spans"] if s.get("search", "").strip()), None)
                require(span, "Sampled page lacks a searchable run")
                output["sample"].append(reader.reopen(reader.quote(sha, n, span["search"].strip())))
        return output


def replay(data):
    try:
        return _report(_checked_json(data))
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError, RecursionError, UnicodeError):
        raise ValueError("Invalid PDF evidence") from None


def validate(data, result):
    def check(expected, actual, path):
        require(type(expected) is type(actual), "Wrong " + path)
        if type(expected) is list:
            require(len(expected) == len(actual), "Wrong " + path)
            for i, item in enumerate(expected):
                check(item, actual[i], f"{path}.{i}")
        elif type(expected) is dict:
            require(expected.keys() == actual.keys(), "Wrong " + path)
            for name in expected:
                check(expected[name], actual[name], path+"."+name)
        else:
            require(actual == expected, "Wrong " + path)
    check(replay(data), result, "report")
    return True
