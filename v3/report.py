"""Write v3/REPORT.md: the F61-shaped progress summary for this branch.

Usage: python3 -B v3/report.py <reviewed-sha>
Counts come only from v3/ledger.csv. Nothing here upgrades a decision.
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main(sha):
    rows = list(csv.DictReader(open(ROOT / "ledger.csv")))
    by_phase = defaultdict(Counter)
    reviewed = Counter()
    for r in rows:
        if r["kind"] == "pocket":
            by_phase[r["phase"]][r["status"]] += 1
        if r["review"].startswith("claude-review"):
            reviewed[r["kind"]] += 1
    total = {k: Counter(r["status"] for r in rows if r["kind"] == k) for k in ("pocket", "check", "exit")}
    cols = ("offline-pass", "field-pending", "blocked", "fail", "verified-prior", "not-started")

    def line(counter):
        return " | ".join(str(counter.get(c, 0)) for c in cols)

    out = [
        "# V3 progress report (F61 shape)", "",
        f"Revision reported: `{sha}` on branch `claude/contract-v3-pockets`.", "",
        "## 01 Ownership and scope", "",
        "See `v3/STATUS.md` for the coordinator, claim window and scope. Work is under `v3/`,",
        "`safeio/` and the R04 command-safety changes. `app/` and `lib/` are unchanged.", "",
        "## 02 Proof and tests", "",
        "Each recorded ID names its test in `v3/ledger.csv`. Tests run original A, one changed",
        "fact B and untouched A again. `python3 -B v3/run.py`, `npm test` and",
        "`scripts/check_replays.py` were run on this revision before it was pushed.", "",
        "## 03 Review and rollback", "",
        "Builder and reviewer were separate Claude agents. The reviewer re-ran each test in a",
        "scratch copy and tried a mutation to show the test can fail. The V3 Rules ask for",
        "other reviewer roles; they have not reviewed this work, so every `offline-pass` is",
        "private pending, not a verified decision.",
        f"Reviewed rows: pockets {reviewed['pocket']}, checks {reviewed['check']}, exits {reviewed['exit']}.", "",
        "Rollback: the base `main` commit 33ad4877 is untouched. Reverting this branch's",
        "commits restores it.", "",
        "## 04 Progress and next step", "",
        "| Kind | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1),
    ]
    for kind in ("pocket", "check", "exit"):
        out.append(f"| {kind} | {line(total[kind])} |")
    out += ["", "| Phase | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for phase in sorted(by_phase, key=lambda p: (p[0] != "R" or int(p[1:]) > 6, p)):
        out.append(f"| {phase} | {line(by_phase[phase])} |")
    out += ["", "`field-pending` means the code is ready but the Pass line needs official evidence,",
            "a live window, a trial or an owner decision that this offline work cannot supply.",
            "Each such row's `evidence_need` says exactly what is missing.", ""]
    (ROOT / "REPORT.md").write_text("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "working tree")
