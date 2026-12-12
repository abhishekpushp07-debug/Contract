"""Invented supplier, issuer, audit and delivery data for local exercises."""
from base64 import b64encode
from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
import struct
from zlib import crc32

from sources.onboarding import evaluate


def agreement():
    origin = "https://partner.example"
    scope = dict(buyer="Civic Data", source_id="works", tenant="north", selector="water")
    location = dict(scope, url=origin + "/north/works")
    evidence = dict(kind="official", source="Water board directory 3",
                    observed_at="2026-01-01T00:00:00Z")
    identity = dict(candidates=[dict(location, display_name="Works feed")],
                    links=[dict(location, evidence=evidence)])
    key = evaluate(identity)["profiles"][0]["source_key"]
    contract = dict(location, source_key=key, product="civil", contract="licence-6",
                    official_source="WaterBoard", issuer_tenant="district7",
                    issuer_origin="https://water.example", coverage="civil works",
                    cadence="nightly", clock="source_visibility", schemas=["v1", "v2"])
    rules = []
    for action in ("extract", "retain", "derivative"):
        rule = {"id": action, "action": action, "owner": "Civic Data", "class": "civil",
                "path": "/north/works", "contract": "licence-6",
                "start": "2026-01-01T00:00:00Z", "end": "2027-01-01T00:00:00Z",
                "effect": "deny" if action == "derivative" else "allow"}
        if action == "retain":
            rule["days"] = 30
        rules.append(rule)
    terms = dict(id="terms", origin=origin, url=origin + "/terms", evidence="Licence section 6",
                 observed_at="2026-01-01T00:00:00Z", rules=rules)
    return dict(agreement=contract, identity=identity, snapshots=[terms], first_sequence=12,
                as_of="2026-06-06T16:00:00Z", deliveries=[])


def notice(n=1, **updates):
    row = dict(official_id=f"W/{n:03}/2026-27", title="Drain repairs", lot="01",
               amount="2000.35", emd="100", supplier_id=f"S{n:03}",
               official_source="WaterBoard", issuer_tenant="district7",
               original_url=f"https://water.example/notice/{n}", visible_at="2026-06-01T06:00:00Z",
               deadline="2026-06-12T17:00:00Z", attachments=["SBD"], action="upsert")
    row.update(updates)
    return row


def _gzip(payload):
    # One uncompressed DEFLATE block keeps the fixture stable across zlib releases.
    size = len(payload)
    return (bytes.fromhex("1f8b08000000000000ff01") + struct.pack("<HH", size, size ^ 65535)
            + payload + struct.pack("<II", crc32(payload), size))


def delivery(panel, records, *, sequence=12, day=1, fmt="json", gzip=False, schema="v1"):
    header = list(records[0]) if records else list(notice())
    lines = [[record[key] for key in header] for record in records]
    if fmt == "csv":
        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(header)
        for line in lines:
            writer.writerow([json.dumps(v) if isinstance(v, list) else v for v in line])
        data = stream.getvalue().encode()
    else:
        data = json.dumps(dict(columns=header, rows=lines), ensure_ascii=False).encode()
    if gzip:
        data = _gzip(data)
    stream = {k: panel["agreement"][k] for k in ("source_key", "contract", "product")}
    batch = dict(stream, sequence=sequence, schema=schema, filename="works." + fmt,
                 format=fmt, encoding="utf-8", observed_at=f"2026-06-{day:02}T08:00:00Z",
                 received_at=f"2026-06-{day:02}T09:00:00Z", count=len(records),
                 body_b64=b64encode(data).decode(), sha256=sha256(data).hexdigest())
    panel["deliveries"].append(batch)
    return batch


def sample(panel, ids, attachments):
    scope = {k: panel["agreement"][k] for k in
             ("source_key", "contract", "product", "official_source", "issuer_tenant", "coverage")}
    panel["sample"] = dict(scope, start="2026-06-01T00:00:00Z", end="2026-06-05T00:00:00Z",
                           observed_at="2026-06-06T01:00:00Z", evidence="Issuer ledger, audit A",
                           notices=[dict(official_id=notice(i)["official_id"], lot="01",
                                         attachments=attachments) for i in ids])


def example(number):
    panel = agreement()
    row = notice()
    records = [row]
    if number in (5, 15, 16, 17, 23):
        records.append(notice(lot="02"))
    if number == 7:
        row["original_url"] = None
    elif number == 9:
        row["title"] = "पुल की मरम्मत"
    elif number == 10:
        del row["official_source"]
    elif number == 11:
        row["amount"] = [[250]]
    elif number == 14:
        records = [notice(i) for i in range(1, 99)]
    elif number == 18:
        row["emd"] = None
    elif number == 19:
        row["deadline"] = "2026-06-02T00:00:00Z"
    elif number == 20:
        records = [notice(i) for i in range(1, 20)]
        sample(panel, range(1, 21), ["SBD"])
    elif number == 21:
        records = [notice(i) for i in range(1, 61)]
        sample(panel, range(11, 81), ["SBD"])
    elif number in (22, 26):
        size = 1 if number == 22 else 5
        records = [notice(i) for i in range(1, size + 1)]
        sample(panel, range(1, size + 1), ["SBD", "BOQ"])
    elif number == 24:
        row["zone"] = "East"
    elif number == 25:
        del row["official_id"]
    batch = delivery(panel, records, fmt="csv" if number in (8, 9, 10, 24, 25) else "json",
                     gzip=number == 8, schema={24: "v2", 25: "v3"}.get(number, "v1"))
    if number == 12:
        batch["sha256"] = "0" * 64
    elif number == 13:
        delivery(panel, [notice(2)], sequence=14, day=3)
    elif number == 14:
        batch["count"] = 100
    elif number in (15, 17):
        panel["deliveries"].append(deepcopy(batch))
    if number in (5, 16, 17, 23):
        new = notice(visible_at="2026-06-02T06:00:00Z", deadline="2026-06-15T17:00:00Z")
        if number == 16:
            new = notice(action="withdraw", visible_at="2026-06-02T06:00:00Z")
        delivery(panel, [new, notice(lot="02")], sequence=13, day=2)
    return panel
