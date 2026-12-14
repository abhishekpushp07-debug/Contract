"""R32.09 Parser entry point that runs inside a separate bounded process."""
import json
import os
import sys

from inspection.limits import Budget, Hold
from inspection.pdf import read_pdf

MEMORY_EXIT = 3


def pdf_pages(data, limits):
    """R32.09 Open the page tree, charging the page cap as each page is reached."""
    budget = Budget({"pages": limits["pages"]})
    report = dict(warnings=[])
    try:
        read_pdf(data, report, budget)
    except Hold as hold:
        state = "limit" if hold.state == "oversized" else "error"
        return dict(outcome=state, reason=hold.reason, pages_opened=budget.used["pages"])
    return dict(outcome="done", reason=None, pages_opened=budget.used["pages"],
                text_layers=[p["text_layer"] for p in report["pages"]])


def pdf_text(data, limits):
    """R32.09 Full per-page text extraction (R32 group 4 reader) inside the bound."""
    from v3.r32.pages import read_pages
    try:
        pages = read_pages(data, page_cap=limits["pages"])
    except Hold as hold:
        state = "limit" if hold.state == "oversized" else "error"
        return dict(outcome=state, reason=hold.reason)
    return dict(outcome="done", reason=None, pages=pages)


def synthetic_spin(data, limits):
    """R32.09 Synthetic faulty parser that never returns."""
    while True:
        pass


def synthetic_grow(data, limits):
    """R32.09 Synthetic faulty parser that asks for twice its memory allowance."""
    hoard = bytearray(limits["memory_bytes"] * 2)
    return dict(outcome="done", reason=None, size=len(hoard))


KINDS = dict(pdf_pages=pdf_pages, pdf_text=pdf_text, synthetic_spin=synthetic_spin,
             synthetic_grow=synthetic_grow)


def main(argv):
    kind, limits = argv[0], json.loads(argv[1])
    data = sys.stdin.buffer.read()
    try:
        result = KINDS[kind](data, limits)
    except MemoryError:
        os._exit(MEMORY_EXIT)
    sys.stdout.write(json.dumps(result, sort_keys=True))
    sys.stdout.flush()
