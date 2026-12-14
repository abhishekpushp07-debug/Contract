"""R04.14/R04-3: map each public command and probe its paths in disposable synthetic scratch."""
import contextlib
from hashlib import sha256
import importlib
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC = True
MARKER = b'{"synthetic": true, "marker": "R04-cmd prior receipt"}\n'
_ROUTE = re.compile(r'if argv(?: and argv\[0\] == "(?P<one>[a-z]+)"|\[:2\] == \["(?P<a>[a-z]+)", "(?P<b>[a-z]+)"\]):\n'
                    r'\s+from (?P<module>[a-z_.]+) import main')


def groups():
    """Return (phase, command words, paired pocket) for the 92 public replay commands."""
    from scripts.check_replays import GROUPS
    return [(phase, command, paired) for phase, command, paired, _count, _digest in GROUPS]


def tenderctl():
    """Load the dispatcher script as a module without running it."""
    loader = importlib.machinery.SourceFileLoader("r04_tenderctl", str(ROOT / "tenderctl"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def routes():
    """Map each selector (one or two words) to the module whose main it imports."""
    table = {}
    for match in _ROUTE.finditer((ROOT / "tenderctl").read_text(encoding="utf-8")):
        key = match["one"] or f'{match["a"]} {match["b"]}'
        table.setdefault(key, match["module"])
    return table


def module_for(command):
    table = routes()
    return table.get(command) or table[command.split()[0]]


def run(command, args):
    """Invoke a command's own main in-process; return (exit code, stdout, stderr)."""
    main = importlib.import_module(module_for(command)).main
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main([*command.split(), *args])
        except SystemExit as stop:
            code = stop.code if isinstance(stop.code, int) else 2
    return code, out.getvalue(), err.getvalue()


def tree(root):
    """Relative file listing with SHA-256 (links listed as link:target-free markers)."""
    root = Path(root)
    found = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_symlink():
            found[rel] = "link"
        elif path.is_file():
            found[rel] = sha256(path.read_bytes()).hexdigest()
        elif path.is_dir():
            found[rel + "/"] = "dir"
    return found


def leaks(text, *roots):
    """Return the local values an error message must never show."""
    shown = []
    for value in {str(Path.cwd()), str(ROOT), str(Path.home()), tempfile.gettempdir(), *map(str, roots)}:
        if value and value != "/" and value in text:
            shown.append("local-path")
    if "Traceback" in text or 'File "' in text:
        shown.append("traceback")
    if re.search(r"\b[0-9a-f]{32,}\b", text):
        shown.append("token")
    return sorted(set(shown))


class OpenSpy:
    """Record every path opened while active (Python audit events)."""
    installed = None

    def __init__(self):
        self.paths = []
        self.active = False

    def __enter__(self):
        if OpenSpy.installed is None:
            OpenSpy.installed = self
            sys.addaudithook(OpenSpy._hook)
        OpenSpy.installed.paths = self.paths
        OpenSpy.installed.active = True
        return self

    def __exit__(self, *exc):
        OpenSpy.installed.active = False
        return False

    @staticmethod
    def _hook(event, args):
        spy = OpenSpy.installed
        if spy is not None and spy.active and event == "open" and args:
            path, flags = args[0], args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            if isinstance(path, (str, bytes, os.PathLike)):
                spy.paths.append((os.fsdecode(path), bool(flags & os.O_NOFOLLOW)))


def case_id(phase, number):
    return f"P{phase[1:]}.{number:02}"


def pocket_id(phase, number):
    return f"{phase}.{number:02}"


def probe_pair(phase, command, paired, scratch):
    """Clean paired run, then the same pair with its second destination preloaded twice."""
    scratch = Path(scratch)
    clean = scratch / "clean"
    code, _out, err = run(command, ["--case", pocket_id(phase, paired), "--out", str(clean)])
    files = tree(clean)
    second = case_id(phase, paired + 1)
    names = sorted({key.split("/", 1)[1] for key in files if key.startswith(second + "/") and "/" in key[:-1]
                    and not key.endswith("/")})
    report = names[0] if names else "report.json"
    trial = scratch / "occupied"
    target = trial / second / report
    target.parent.mkdir(parents=True)
    target.write_bytes(MARKER)
    attempts = []
    for _ in range(2):
        acode, _o, aerr = run(command, ["--case", pocket_id(phase, paired), "--out", str(trial)])
        after = tree(trial)
        attempts.append({
            "exit": acode,
            "marker_intact": target.read_bytes() == MARKER,
            "first_output_present": any(k.startswith(case_id(phase, paired) + "/") and not k.endswith("/")
                                        for k in after),
            "extra_entries": sorted(k for k in after if k not in (second + "/", f"{second}/{report}")),
            "leaks": leaks(aerr, scratch),
        })
    return {"clean_exit": code, "clean_files": files, "clean_leaks": leaks(err, scratch),
            "report_names": names, "attempts": attempts}


def probe_output_links(phase, command, scratch, report_names):
    """Linked output parent, linked output leaf directory and linked report file."""
    scratch = Path(scratch)
    real = scratch / "real"
    real.mkdir()
    link = scratch / "link"
    link.symlink_to(real, target_is_directory=True)
    results = {}
    for label, out in (("parent", link / "run"), ("leaf_dir", link)):
        code, _o, err = run(command, ["--case", case_id(phase, 1), "--out", str(out)])
        results[label] = {"exit": code, "wrote_through_link": bool(tree(real)), "leaks": leaks(err, scratch)}
        for child in sorted(real.rglob("*"), reverse=True):
            child.unlink() if not child.is_dir() or child.is_symlink() else child.rmdir()
    victim = scratch / "victim.json"
    victim.write_bytes(MARKER)
    out = scratch / "leaf"
    names = report_names or ["report.json"]
    for name in names:
        (out / case_id(phase, 1)).mkdir(parents=True, exist_ok=True)
        (out / case_id(phase, 1) / name).symlink_to(victim)
    code, _o, err = run(command, ["--case", case_id(phase, 1), "--out", str(out)])
    results["leaf_file"] = {"exit": code, "victim_intact": victim.read_bytes() == MARKER,
                            "links_intact": all((out / case_id(phase, 1) / n).is_symlink() for n in names),
                            "leaks": leaks(err, scratch)}
    return results


def _input_args(command, panel, out, scratch):
    args = ["--input", str(panel), "--out", str(out)]
    if command in ("budget admit", "frontier claim"):
        args += ["--db", str(Path(scratch) / "queue.sqlite")]
    return args


@contextlib.contextmanager
def opened_identities(targets):
    """Record each os.open descriptor that resolves to one of targets ((st_dev, st_ino) pairs).

    This catches opens relative to a directory descriptor, whose audit event shows only a bare name.
    """
    real_open, hits = os.open, []

    def spy(path, flags, mode=0o777, *, dir_fd=None):
        fd = real_open(path, flags, mode, dir_fd=dir_fd)
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) in targets:
            hits.append(info.st_ino)
        return fd

    with mock.patch.object(os, "open", spy):
        yield hits


def probe_input_links(phase, command, scratch):
    """Linked input parent directory and linked input leaf file; detect any open through the link."""
    scratch = Path(scratch)
    real = scratch / "inputs"
    real.mkdir()
    panel = real / "panel.json"
    panel.write_bytes(b'{"synthetic": true}\n')
    link = scratch / "linked"
    link.symlink_to(real, target_is_directory=True)
    leaf = scratch / "leaf.json"
    leaf.symlink_to(panel)
    # The link targets: reaching either through any descriptor means the link was followed.
    targets = {(info.st_dev, info.st_ino) for info in (os.stat(real), os.stat(panel))}
    results = {}
    for label, given, prefix in (("parent", link / "panel.json", str(link) + os.sep),
                                 ("leaf", leaf, str(leaf))):
        out = scratch / f"out-{label}"
        with OpenSpy() as spy, opened_identities(targets) as hits:
            code, _o, err = run(command, _input_args(command, given, out, scratch))
        if label == "parent":
            opened = any(path.startswith(prefix) or path == str(link) for path, _nofollow in spy.paths)
        else:
            opened = any(path == prefix and not nofollow for path, nofollow in spy.paths)
        opened = opened or bool(hits)
        results[label] = {"exit": code, "read_through_link": opened, "wrote": bool(tree(out)) if out.exists() else False,
                          "leaks": leaks(err, scratch)}
    return results


def probe_selector(phase, command, scratch):
    out = Path(scratch) / "selector"
    code, _o, err = run(command, ["--case", f"{phase}.99", "--out", str(out)])
    return {"exit": code, "wrote": out.exists(), "leaks": leaks(err, scratch)}


def probe(phase, command, paired):
    """Full per-command finding set used for command_map.json."""
    with tempfile.TemporaryDirectory(prefix="r04cmd-") as temp:
        root = Path(temp)
        for name in ("pair", "outlinks", "inlinks", "selector"):
            (root / name).mkdir()
        pair = probe_pair(phase, command, paired, root / "pair")
        outlinks = probe_output_links(phase, command, root / "outlinks", pair["report_names"])
        inlinks = probe_input_links(phase, command, root / "inlinks")
        selector = probe_selector(phase, command, root / "selector")
    first = pair["attempts"][0]
    findings = {
        "overwrote_prior_receipt": not first["marker_intact"],
        "partial_pair_published": first["first_output_present"],
        "rejected_occupied_pair": first["exit"] != 0 and first["marker_intact"] and not first["first_output_present"]
        and not first["extra_entries"],
        "accepted_linked_input_parent": inlinks["parent"]["read_through_link"],
        "accepted_linked_input_leaf": inlinks["leaf"]["read_through_link"],
        "wrote_linked_output_parent": outlinks["parent"]["wrote_through_link"],
        "wrote_linked_output_dir": outlinks["leaf_dir"]["wrote_through_link"],
        "replaced_linked_report": not outlinks["leaf_file"]["victim_intact"],
        "invalid_selector_safe": selector["exit"] not in (0, None) and not selector["wrote"] and not selector["leaks"],
        "error_leaks": sorted({x for part in (pair["attempts"][0], pair["attempts"][1], selector,
                                              outlinks["parent"], outlinks["leaf_dir"], outlinks["leaf_file"],
                                              inlinks["parent"], inlinks["leaf"]) for x in part["leaks"]}),
    }
    return {"phase": phase, "command": command, "paired_pocket": pocket_id(phase, paired),
            "pair_cases": [case_id(phase, paired), case_id(phase, paired + 1)],
            "report_names": pair["report_names"], "findings": findings,
            "detail": {"pair": {k: v for k, v in pair.items() if k != "clean_files"},
                       "clean_file_count": len([k for k in pair["clean_files"] if not k.endswith("/")]),
                       "output_links": outlinks, "input_links": inlinks, "selector": selector}}
