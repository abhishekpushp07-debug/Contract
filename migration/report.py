"""Private, reproducible side-by-side comparison and decision."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from policy.model import require


CSV = "migration-comparison.csv"
RECEIPT = "migration-decision.json"


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def _safe(value):
    return "'" + value if value.startswith(("=", "+", "-", "@")) else value


def render(result):
    """Use one row per opportunity, file, queue item or public preview."""
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    totals = ("old_count", "new_count", "verified", "unresolved")
    writer.writerow(("section", "reference", "status", "legacy_url", "replacement_url", *totals, "detail_json"))
    for section in sorted(result):
        data = result[section]
        entries = data if isinstance(data, list) and data else [data]
        for item in entries:
            row = item if isinstance(item, dict) else {}
            before = after = ""
            if section == "opportunities":
                for obs in row.get("observations", []):
                    if obs["source"] == result["routes"]["old"]["source"]:
                        before = obs["url"]
                    else:
                        after = obs["url"]
            elif section == "routes":
                before, after = row["old"]["base"], row["new"]["base"]
            elif section == "inventory":
                before = row.get("url", "")
            elif section == "public":
                before = row.get("historical_url") or ""
                after = row.get("official_url") or ""
                if after == before:
                    after = ""
            writer.writerow((section, _safe(row.get("reference", "")), row.get("status", ""),
                             before, after, *(row.get(key, "") for key in totals), encode(item)))
    return stream.getvalue().encode()


def outputs(report):
    """The comparison table and its receipt, in publication order (receipt last)."""
    table = render(report["decision"])
    checksum = sha256(table).hexdigest()
    require(report.get("csv_sha256", checksum) == checksum, "Changed comparison")
    receipt = dict(report, csv_sha256=checksum)
    return {CSV: table, RECEIPT: (encode(receipt) + "\n").encode()}


def publish(directory, report):
    require(not any(p.is_symlink() for p in (directory, *directory.parents)), "Unsafe output")
    files = outputs(report)
    directory.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.exists() and any(directory.iterdir()):
        require({p.name for p in directory.iterdir()} == set(files), "Use an empty directory")
        for name, content in files.items():
            path = directory / name
            require(not path.is_symlink() and path.is_file() and path.stat().st_size == len(content)
                    and path.read_bytes() == content, "Report changed")
        return
    with TemporaryDirectory(dir=directory.parent) as temp:
        staged = Path(temp) / "comparison"
        staged.mkdir(mode=0o700)
        for name, content in files.items():
            path = staged / name
            path.write_bytes(content)
            path.chmod(0o600)
        staged.rename(directory)
