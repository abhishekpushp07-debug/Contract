"""Stable UTF-8 audit tables and no-replacement publication on a private POSIX volume."""
import csv
import fcntl
from hashlib import sha256
from io import StringIO
import os
from tempfile import NamedTemporaryFile

from identity.model import encode
from policy.model import require

CSV = "attachment-audit.csv"
REPORT = "attachment-audit.json"


def _records(report):
    sections = ("tenders", "references", "misses", "holds", "remediation")
    summary = {k: v for k, v in report.items() if k not in (*sections, "counts", "strata")}
    yield dict(section="summary", **summary, **report["counts"])
    for dimension, strata in sorted(report["strata"].items()):
        for group, counts in sorted(strata.items()):
            yield dict(section="stratum", dimension=dimension, group=group, **counts)
    for section in sections:
        for record in report[section]:
            yield dict(section=section, **record)


def _cell(value):
    if isinstance(value, (dict, list, bool)):
        return encode(value)
    if isinstance(value, str) and value and not value[0].isalnum():
        # Quote CSV structurally as well. Leading whitespace, layout marks
        # and compatibility variants must not hide spreadsheet operators.
        return "'" + value
    return value


def csv_bytes(report):
    records = list(_records(report))
    names = ["section", "dimension", "group", "source_id", "tenant", "tender_id", "lot", "role", "id"]
    names.extend(sorted(set().union(*(row.keys() for row in records)) - set(names)))
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=names, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writeheader()
    for row in records:
        writer.writerow({k: _cell(v) for k, v in row.items()})
    return buffer.getvalue().encode()


def pair_files(record):
    """The audit table and its receipt for one record, receipt last (it acts as the commit marker)."""
    csv_data = csv_bytes(record["decision"])
    checksum = sha256(csv_data).hexdigest()
    require(checksum == record.get("csv_sha256", checksum), "Inconsistent CSV")
    return ((CSV, csv_data), (REPORT, (encode(dict(record, csv_sha256=checksum)) + "\n").encode()))


def write_pair(folder, record):
    (_, csv_data), (_, json_data) = pair_files(record)
    for parent in reversed((folder.absolute(), *folder.absolute().parents)):
        require(not parent.is_symlink(), "Unsafe destination")
        parent.mkdir(mode=0o700, exist_ok=True)
    descriptor = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        require(not os.listdir(descriptor), "Use an empty destination")
        with NamedTemporaryFile(dir=folder) as table, NamedTemporaryFile(dir=folder) as decision:
            for stream, data in ((table, csv_data), (decision, json_data)):
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            # The JSON acts as a commit marker. Interrupted or failed runs
            # never combine with a second writer, even after a process exit.
            os.link(table.name, CSV, dst_dir_fd=descriptor)
            try:
                os.link(decision.name, REPORT, dst_dir_fd=descriptor)
            except OSError:
                os.unlink(CSV, dir_fd=descriptor)
                raise
    finally:
        os.close(descriptor)
