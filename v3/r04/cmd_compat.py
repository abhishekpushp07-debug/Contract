"""R04.11/R04.15: trace legacy selectors to their targets and compare old and new command outcomes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import tempfile
from unittest import mock

from v3.r04 import cmd_probe

SYNTHETIC = True
LEGACY = Path(__file__).with_name("cmd_legacy.json")
VOLATILE = frozenset({"generated_at", "written_at", "timestamp"})
# Recorded with cmd_probe.probe_pair on a clean export of 33ad4877 (occupied second destination): these commands
# exited 0 and overwrote the different prior receipt there; the other 75 already exited 1 and kept it.
OCCUPIED_BASE = {"exit": 0, "marker_intact": False}
OCCUPIED_BASE_OVERWRITE = ("adapter replay", "audit baseline", "budget admit", "buyers lookup", "coverage evaluate",
                           "coverage publish", "evidence explain", "frontier claim", "geo resolve", "history import",
                           "http revalidate", "network decide", "ops triage", "render inspect", "rights evaluate",
                           "sources discover", "sources onboard")


class _Stop(Exception):
    pass


def _plain(value):
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def dispatch_trace(argv, dispatcher=None):
    """Return the module and parsed arguments tenderctl reaches for argv, without running the action."""
    dispatcher = dispatcher or cmd_probe.tenderctl()
    seen = []
    original = argparse.ArgumentParser.parse_args

    def spy(parser, args=None, namespace=None):
        parsed = original(parser, args, namespace)
        import sys
        seen.append((sys._getframe(1).f_globals.get("__name__"), {k: _plain(v) for k, v in sorted(vars(parsed).items())}))
        raise _Stop

    with mock.patch.object(argparse.ArgumentParser, "parse_args", spy):
        try:
            dispatcher.main(list(argv))
        except _Stop:
            pass
        except SystemExit as stop:
            return {"target": None, "exit": stop.code, "args": None}
    if not seen:
        return {"target": None, "exit": None, "args": None}
    target, args = seen[0]
    return {"target": target, "exit": None, "args": args}


def selectors(phase, command):
    """Expand every documented selector to the case numbers it runs (legacy selector snapshot)."""
    module = __import__(cmd_probe.module_for(command), fromlist=["main"])
    names = ["all", *(f"P{phase[1:]}.{n:02}" for n in range(1, 27)), *(f"{phase}.{n:02}" for n in range(1, 26))]
    table = getattr(module, "CASES", None) or getattr(module, "_CASES", None)
    if table:
        return {name: list(table[name]) for name in names if name in table}
    expand = getattr(module, "case_numbers")
    return {name: list(expand(name)) for name in names}


def canonical(report):
    """Digest of a parsed report object, ignoring only volatile timestamp fields."""
    def strip(value):
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k not in VOLATILE}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value
    return sha256(json.dumps(strip(report), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def outcome(phase, command, args):
    """Run one command in fresh scratch; return exit code and parsed report digests (no paths)."""
    with tempfile.TemporaryDirectory(prefix="r04cmp-") as temp:
        root = Path(temp)
        panel = root / "panel.json"
        panel.write_bytes(b'{"synthetic": true}\n')
        out = root / "out"
        filled = [a.replace("{panel}", str(panel)).replace("{out}", str(out)).replace("{db}", str(root / "q.sqlite"))
                  for a in args]
        code, _stdout, stderr = cmd_probe.run(command, filled)
        return {"exit": code, "reports": report_digests(out), "leaks": cmd_probe.leaks(stderr, root)}


def report_digests(out):
    """Relative report name -> parsed-report digest (raw SHA-256 for non-JSON files) under out."""
    out = Path(out)
    reports = {}
    if out.exists():
        for path in sorted(out.rglob("*")):
            if path.is_file() and not path.is_symlink():
                data = path.read_bytes()
                reports[path.relative_to(out).as_posix()] = (canonical(json.loads(data)) if path.suffix == ".json"
                                                             else sha256(data).hexdigest())
    return reports


def scenarios(phase, command, paired):
    """Saved inputs: one clean case, the clean pair, an invalid synthetic panel and an unknown selector."""
    extra = ["--db", "{db}"] if command in ("budget admit", "frontier claim") else []
    return {
        "case_01": ["--case", f"P{phase[1:]}.01", "--out", "{out}"],
        "pair": ["--case", f"{phase}.{paired:02}", "--out", "{out}"],
        "invalid_panel": ["--input", "{panel}", "--out", "{out}", *extra],
        "unknown_selector": ["--case", f"{phase}.99", "--out", "{out}"],
    }


def record(phase, command, paired):
    dispatcher = cmd_probe.tenderctl()
    argv = [*command.split(), "--case", f"{phase}.{paired:02}", "--out", "OUT"]
    return {
        "dispatch": dispatch_trace(argv, dispatcher),
        "selectors": selectors(phase, command),
        "outcomes": {name: outcome(phase, command, args) for name, args in scenarios(phase, command, paired).items()},
    }


def snapshot():
    return {"synthetic": True, "baseline": "33ad4877",
            "commands": {command: record(phase, command, paired) for phase, command, paired in cmd_probe.groups()}}


def load_legacy():
    return json.loads(LEGACY.read_text(encoding="utf-8"))


def compare(phase, command, paired, legacy, names=None):
    """List differences between the saved legacy record and the current command for chosen scenarios."""
    old = legacy["commands"][command]
    now = record(phase, command, paired) if names is None else None
    diffs = []
    if names is None:
        names = list(old["outcomes"])
        current = now["outcomes"]
        if now["dispatch"] != old["dispatch"]:
            diffs.append("dispatch")
        if now["selectors"] != old["selectors"]:
            diffs.append("selectors")
    else:
        current = {n: outcome(phase, command, scenarios(phase, command, paired)[n]) for n in names}
    for name in names:
        a, b = old["outcomes"][name], current[name]
        if a["exit"] != b["exit"]:
            diffs.append(f"{name}:exit")
        if a["reports"] != b["reports"]:
            diffs.append(f"{name}:reports")
    return diffs
