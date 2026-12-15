"""R05 driver for one real clean-room restore of the public tree (run by hand, never by tests).

Needs network: `restore` runs npm ci with an empty cache and the shell's proxy settings, so every package is
downloaded from the npm registry. Keep it out of any automated path; `compare` is offline.

Usage (paths are arguments, never stored in the output):
  python3 -B -m v3.r05.restore_run restore --source SRC --commit C --workspace WS --port 3105 --out A.json
  python3 -B -m v3.r05.restore_run compare A.json B.json
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from v3.r05 import measure, public
from v3.r05.common import digest

PROBE_ID = "bsbccl-nit04-2026"
LIST_REQUESTS = ["/api/v1/tenders", "/api/v1/tenders?sort=deadline", "/api/v1/tenders?q=NIT-04%2F2026-27",
                 "/api/v1/tenders?state=Bihar"]
OTHER_REQUESTS = ["/api/v1/buyers", "/api/v1/portals", "/api/v1/coverage", "/api/v1/coverage/register"]
LOCAL_PATH = re.compile(r"(?<![\w:])/(?:[\w.@+-]+/)+[\w.@+-]*")
TRANSPORT_KEYS = ("HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "npm_config_https_proxy",
                  "npm_config_noproxy", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE")


def sha_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else None


def clean_env(home):
    """Restore shell: no inherited variables except a tool PATH and a workspace HOME."""
    tools = sorted({str(Path(shutil.which(t)).parent) for t in ("node", "git")} | {"/usr/bin", "/bin"})
    return {"PATH": os.pathsep.join(tools), "HOME": str(home), "NEXT_TELEMETRY_DISABLED": "1",
            "npm_config_userconfig": str(Path(home) / ".npmrc"), "npm_config_update_notifier": "false"}


def run(step, argv, cwd, env, steps, timeout=900):
    started = time.monotonic()
    proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    shown = [Path(argv[0]).name] + ["<path>" if os.path.isabs(a) else a for a in argv[1:4]]
    steps.append({"step": step, "argv": measure.redact(shown),
                  "rc": proc.returncode, "elapsed_s": round(time.monotonic() - started, 3)})
    if proc.returncode != 0:
        tail = LOCAL_PATH.sub("<path>", proc.stdout[-1500:] + proc.stderr[-1500:])
        raise RuntimeError(step + " failed rc=" + str(proc.returncode) + "\n" + tail)
    return proc


def fetch(port, path, timeout=10):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open("http://127.0.0.1:%d%s" % (port, path), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError):
        return None, b""


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def start_server(tree, env, port, log_path):
    log = open(log_path, "wb")
    proc = subprocess.Popen([str(tree / "node_modules" / ".bin" / "next"), "start", "-H", "127.0.0.1",
                             "-p", str(port)], cwd=tree, env=env, stdout=log, stderr=subprocess.STDOUT,
                            start_new_session=True)
    return proc, log


def stop_server(proc, log):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
    log.close()


def wait_lookup(port, proc, limit=180):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return None
        status, _ = fetch(port, "/api/v1/tenders/" + PROBE_ID, timeout=5)
        if status == 200:
            return time.monotonic()
        time.sleep(0.1)
    return None


def outside_links(root):
    """Symlinks or git alternates that would make this restore depend on another tree."""
    root = Path(root).resolve()
    bad = []
    for current, dirs, files in os.walk(root):
        for name in dirs + files:
            p = Path(current) / name
            if p.is_symlink():
                target = (p.parent / os.readlink(p)).resolve()
                if root not in target.parents and target != root:
                    bad.append(p.relative_to(root).as_posix())
    alt = root / "tree" / ".git" / "objects" / "info" / "alternates"
    if alt.exists():
        bad.append("tree/.git/objects/info/alternates")
    return bad


def original_state(source):
    git = shutil.which("git")
    head = subprocess.run([git, "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    return {"head": head, "lock": sha_file(Path(source) / "package-lock.json"),
            "build_id": sha_file(Path(source) / ".next" / "BUILD_ID")}


def restore(args):
    source, root, port = Path(args.source), Path(args.workspace), args.port
    result = {"label": args.label, "complete": False, "synthetic": False, "steps": []}
    steps = result["steps"]
    result["original_before"] = original_state(source)
    pre = public.preflight_empty(root)
    result["preflight"] = pre
    if not pre["ok"]:
        return result
    root.mkdir(parents=True, exist_ok=True)
    home, cache, tree, logs = root / "home", root / "npm-cache", root / "tree", root / "logs"
    for d in (home, cache, logs):
        d.mkdir()
    env = clean_env(home)
    git = shutil.which("git")
    marks = {}
    marks["clone_start"] = time.monotonic()
    run("clone", [git, "clone", "--quiet", "--no-hardlinks", "--no-checkout", str(source), str(tree)], root, env, steps)
    run("detach", [git, "-C", str(tree), "-c", "advice.detachedHead=false", "switch", "--quiet", "--detach",
                   args.commit], root, env, steps)
    marks["clone_end"] = time.monotonic()
    rev = lambda spec: run("rev-parse", [git, "-C", str(tree), "rev-parse", spec], root, env, steps).stdout.strip()
    result["source"] = {"commit": rev("HEAD"), "tree": rev("HEAD^{tree}"),
                        "lock_sha256": sha_file(tree / "package-lock.json"),
                        "package_sha256": sha_file(tree / "package.json"),
                        "sample_sha256": sha_file(tree / "data" / "sample.json")}
    listed = run("ls-files", [git, "-C", str(tree), "ls-files"], root, env, steps).stdout.split()
    on_disk = [p for p in ("private", "evidence", "data/archive.local.json") if (tree / p).exists()]
    result["private"] = {"tracked": public.private_paths_present(listed), "on_disk": on_disk,
                         "tracked_files": len(listed)}
    # R05.03 configuration from the documented example only
    sources = {}
    for pattern in ("app/**/*.ts", "app/**/*.tsx", "lib/**/*.ts", "next.config.ts"):
        for f in tree.glob(pattern):
            sources[f.relative_to(tree).as_posix()] = f.read_text(encoding="utf-8")
    reads = public.config_reads(sources)
    readme = (tree / "README.md").read_text(encoding="utf-8")
    documented = sorted(set(re.findall(r"\b([A-Z][A-Z0-9_]{2,})=", readme)))
    built = sorted(set(re.findall(r"^\s+([A-Z][A-Z0-9_]+):", (tree / "next.config.ts").read_text(encoding="utf-8"), re.M)))
    example_file = (tree / ".env.example").exists()
    cfg = public.recreate_config(reads, "", build_provided=set(documented) | set(built),
                                 inherited=dict(os.environ))
    result["config"] = {"reads": reads, "documented_in_readme": documented, "build_provided": built,
                        "env_example_file": example_file, "unresolved": cfg["unresolved"],
                        "inherited_keys_ignored": cfg["ignored_inherited"],
                        "restore_shell_keys": sorted(env)}
    # R05.02 dependencies from the lockfile only, into an empty per-workspace cache
    npm_env = dict(env)
    npm_env.update({k: os.environ[k] for k in TRANSPORT_KEYS if k in os.environ})
    result["cache_entries_before"] = sum(1 for _ in cache.rglob("*"))
    npm = shutil.which("npm")
    marks["install_start"] = time.monotonic()
    run("npm-ci", [npm, "ci", "--cache", str(cache), "--no-audit", "--no-fund", "--loglevel=error"],
        tree, npm_env, steps, timeout=1200)
    marks["install_end"] = time.monotonic()
    lock = json.loads((tree / "package-lock.json").read_text(encoding="utf-8"))
    deps = public.compare_unpacked(lock, public.unpacked_tuples(tree))
    result["dependencies"] = {k: deps[k] if isinstance(deps[k], (int, bool)) else len(deps[k]) for k in deps}
    result["dependencies"]["unlisted_names"] = deps["unlisted"][:10]
    result["dependencies"]["missing_names"] = deps["missing"][:10]
    result["versions"] = {"node": subprocess.run([shutil.which("node"), "--version"], capture_output=True,
                                                 text=True).stdout.strip(),
                          "npm": run("npm-version", [npm, "--version"], tree, env, steps).stdout.strip(),
                          "next": json.loads((tree / "node_modules/next/package.json").read_text())["version"]}
    # Build and start with the clean restore shell (no proxy, no NODE_PATH, no inherited config)
    result["next_dir_before_build"] = (tree / ".next").exists()
    marks["build_start"] = time.monotonic()
    run("build", [npm, "run", "build"], tree, env, steps, timeout=1500)
    marks["build_end"] = time.monotonic()
    if not port_free(port):
        result["error"] = "port_in_use"
        return result
    marks["service_start"] = time.monotonic()
    proc, log = start_server(tree, env, port, logs / "server.log")
    try:
        ok_at = wait_lookup(port, proc)
        if ok_at is None:
            result["error"] = "service_not_ready"
            return result
        marks["first_lookup_ok"] = ok_at
        home_status, _ = fetch(port, "/")
        health_status, _ = fetch(port, "/api/v1/tenders")
        status, body = fetch(port, "/api/v1/tenders/" + PROBE_ID)
        fixture = json.loads((tree / "data" / "sample.json").read_text(encoding="utf-8"))
        result["health"] = {"home": home_status, "list": health_status,
                            "detail": public.verify_detail(health_status, PROBE_ID, status,
                                                           json.loads(body), fixture)}
        requests = LIST_REQUESTS + ["/api/v1/tenders/" + r["id"] for r in fixture] + OTHER_REQUESTS
        responses = {}
        for path in requests:
            st, raw = fetch(port, path)
            data = json.loads(raw) if raw else None
            responses[path] = {"status": st, "sha256": hashlib.sha256(raw).hexdigest(),
                               "triples": measure.api_triples(data) if path.startswith("/api/v1/tenders") else None}
        result["responses"] = responses
    finally:
        stop_server(proc, log)
    result["timings"] = measure.recovery_times(marks)
    result["timings"].update({"clone_s": round(marks["clone_end"] - marks["clone_start"], 3),
                              "build_s": round(marks["build_end"] - marks["build_start"], 3)})
    # Data identity and loss against the source commit's sample
    original = json.loads(run("show", [git, "-C", str(source), "show", args.commit + ":data/sample.json"],
                              root, env, steps).stdout)
    recovered = json.loads((tree / "data" / "sample.json").read_text(encoding="utf-8"))
    rows = lambda recs: {r["id"]: digest(r) for r in recs}
    cutoffs = {}
    for r in original:
        host = r["source"].split("/")[2]
        if host not in cutoffs or measure.utc(r["checked"]) > measure.utc(cutoffs[host]):
            cutoffs[host] = r["checked"]
    gaps = measure.observation_gaps([{"source": r["source"].split("/")[2], "observed": r["checked"]}
                                     for r in recovered], cutoffs)
    result["data"] = {"records": len(recovered), "rows_digest": digest(sorted(rows(recovered).items())),
                      "changed_rows": sorted(k for k, v in rows(recovered).items() if rows(original).get(k) != v),
                      "missing_rows": sorted(set(rows(original)) - set(rows(recovered))),
                      "sources": len(cutoffs), "sources_with_gap": sorted(s for s, g in gaps.items() if g["lost"])}
    result["independence"] = {"outside_links": outside_links(root)}
    if args.break_package:
        quarantine = root / "quarantine"
        quarantine.mkdir()
        shutil.move(str(tree / "node_modules" / args.break_package), str(quarantine / "pkg"))
        miss = public.compare_unpacked(lock, public.unpacked_tuples(tree))
        started = time.monotonic()
        proc = subprocess.run([npm, "run", "build"], cwd=tree, env=env, capture_output=True, text=True, timeout=1500)
        text = proc.stdout + proc.stderr
        result["missing_package_exercise"] = {
            "package": args.break_package, "compare_ok": miss["ok"], "missing": miss["missing"][:5],
            "build_exit_code": proc.returncode, "elapsed_s": round(time.monotonic() - started, 3),
            "error_names_package": args.break_package in text,
            "error_line": next((l.strip()[:200] for l in text.splitlines()
                                if args.break_package in l and str(root) not in l), "")}
    result["original_after"] = original_state(source)
    result["complete"] = True
    return result


def compare(a, b):
    runs = [r for r in (a, b) if r.get("complete")]
    excluded = [r["label"] for r in (a, b) if not r.get("complete")]
    if len(runs) < 2:
        return {"ok": False, "excluded_incomplete": excluded}
    first = {p: v["triples"] for p, v in a["responses"].items() if v["triples"] is not None}
    second = {p: v["triples"] for p, v in b["responses"].items() if v["triples"] is not None}
    triples = measure.compare_runs(first, second)
    bodies = sorted(p for p in a["responses"] if a["responses"][p]["sha256"] != b["responses"].get(p, {}).get("sha256"))
    return {"ok": triples["ok"] and a["data"]["rows_digest"] == b["data"]["rows_digest"],
            "triples": {"requests": triples["requests"], "mismatches": triples["mismatches"]},
            "body_digest_differs": bodies, "status_pairs": sorted({(a["responses"][p]["status"], b["responses"][p]["status"]) for p in a["responses"]}),
            "same_source": a["source"] == b["source"], "same_rows": a["data"]["rows_digest"] == b["data"]["rows_digest"],
            "excluded_incomplete": excluded}


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("restore")
    for flag in ("--source", "--commit", "--workspace", "--out", "--label"):
        r.add_argument(flag, required=True)
    r.add_argument("--port", type=int, default=3105)
    r.add_argument("--break-package", default="")
    c = sub.add_parser("compare")
    c.add_argument("first")
    c.add_argument("second")
    args = parser.parse_args(argv)
    if args.cmd == "restore":
        try:
            out = restore(args)
        except Exception as error:  # record the failure, keep the workspace for quarantine
            out = {"label": args.label, "complete": False, "error": str(error)[-3000:]}
        Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True))
        print(json.dumps({k: out.get(k) for k in ("label", "complete", "error", "timings")}, indent=1))
        return 0 if out.get("complete") else 1
    a, b = (json.loads(Path(p).read_text()) for p in (args.first, args.second))
    print(json.dumps(compare(a, b), indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
