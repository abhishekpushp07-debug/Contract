"""Small invented checklists and saved, inert responses. No collection code."""
from base64 import b64encode
from hashlib import sha256

from budget.model import digest
from inspection.fixtures import archive, pdf, workbook
from sampling import freeze
from sampling.examples import design, source

NOW = "2026-01-25T07:00:00Z"
OBSERVED = "2026-01-25T05:00:00Z"
START = "2026-01-24T08:00:00Z"
LATER = "2026-01-26T08:00:00Z"
TITLES = {"NIT": "Notice Inviting Tender", "SBD": "Standard bid contract booklet",
          "BOQ": "Priced schedule", "SK4": "Drawing SK4", "Bundle": "Archive"}


def checksum(body):
    return sha256(body).hexdigest()


def response(body, reference):
    return dict(reference=reference, checked_at=NOW, status=200, body_b64=b64encode(body).decode())


def request():
    scope = dict(tenant="demo", source_id="road", buyer="road office", route="https://road.example/notices")
    return dict(truth=dict(scope=scope, as_of=NOW, inspection_review=dict(reference="offline-review-4",
                           effect="allow", since=START, until=LATER), packets=[]),
                published=dict(scope=scope.copy(), as_of=NOW, reference="export-13", rows=[]))


def packet(data, tender, names, *, missing=(), gated=()):
    docs = []
    for i, name in enumerate(names):
        body = workbook(("Priced Schedule",)) if name == "BOQ" else pdf(width=600+i)
        filename = name + (".xlsx" if name == "BOQ" else ".pdf")
        url = f"https://road.example/{tender}/{filename}"
        locked = name in gated
        version = dict(version="V1", replaces=None, effective_at=START, name=filename,
                       url=url, access="gated" if locked else "public",
                       link="deny" if locked else "allow", mirror=None, sha256=checksum(body))
        if locked:
            version["gate"] = "login"
        docs.append(dict(id=name, label=TITLES.get(name, "Annexure " + name),
                         critical=name in ("BOQ", "SBD"), versions=[version]))
        if not locked and name not in missing:
            data["published"]["rows"].append(dict(tender_id=tender, lot="01", id=name, version="V1",
                                                  url=url, source=response(body, tender+"-"+name)))
    manifest = dict(kind="register", reference="screen-"+tender, observed_at=OBSERVED,
                    sha256=digest(["synthetic issuer screen", tender, names]))
    result = dict(tender_id=tender, lot="01", origin="manual", manifest=manifest, total=len(docs), files=docs)
    data["truth"]["packets"].append(result)
    return result


def revised(data, doc, *, rename=False):
    original = doc["versions"][0]
    filename = "Rates-New.xlsx" if rename else original["name"]
    url = original["url"].rsplit("/", 1)[0] + "/" + filename
    body = workbook(("Revised Rates",))
    doc["versions"].append(dict(original, version="V2", replaces="V1", effective_at="2026-01-25T03:00:00Z",
                                name=filename, url=url, sha256=checksum(body)))
    data["published"]["rows"].append(dict(tender_id="R01", lot="01", id=doc["id"], version="V2", url=url,
                                          source=response(body, "rechecked-rates")))


def exit_example():
    """Full ten-file packet with a superseded BOQ observation retained separately."""
    data = request()
    header = packet(data, "R01", ["BOQ", *[f"A{i}" for i in range(1, 10)]])
    revised(data, header["files"][0], rename=True)
    return data


def _zip(version, row, damaged):
    names = ["R2", "F", "G", "H"] if damaged else ["R2", "F"]
    entries = [(f"plans/{name}.pdf", pdf(width=670+i)) for i, name in enumerate(names)]
    body = archive(entries)
    if damaged:
        # Preserve directory and local metadata. Damage only the fourth payload.
        body = body.replace(b"0 0 673 792", b"0 0 674 792")
    members = [dict(id=name, label=("Drawing " if name == "R2" else "Annexure ") + name,
                    path=path, sha256=checksum(payload), critical=True)
               for name, (path, payload) in zip(names, entries)]
    url = "https://road.example/R01/Plans.zip"
    version.update(name="Plans.zip", url=url, members=members, sha256=checksum(body))
    row.update(url=url, source=response(body, "check-zip"))


def _mirror(version, row, *, until=LATER):
    version["mirror"] = dict(effect="allow", reference="review-" + row["id"], since=START, until=until,
                             sha256=version["sha256"])
    row["copy"] = row.pop("source")


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown example")
    data = request()
    rows = data["published"]["rows"]
    if n in (1, 2):
        header = packet(data, "R01", ["NIT", "SBD", "BOQ"], missing=["BOQ"])
        if n == 2:
            header["manifest"]["kind"] = "screenshot"
    elif n in (3, 4):
        packet(data, "R01", ["NIT", "SBD", "SK4"], gated=["SK4"])
    elif n == 17:
        packet(data, "R01", ["NIT", "SBD", "BOQ", "A"])
        packet(data, "R02", ["NIT", "SBD", "BOQ", "A"], missing=["A"])
    elif n in (18, 26):
        for i in range(10):
            header = packet(data, f"R{i+1:02}", ["NIT", "BOQ"], missing=[] if i < 7 else ["BOQ"])
            if n == 26 and i in (1, 3):
                _mirror(header["files"][1]["versions"][0], rows[-1])
        if n == 26:
            data["truth"]["sample"] = dict(frame=freeze(design(source()), 72), seed=72)
    elif n == 19:
        packet(data, "R01", ["BOQ", *[f"A{i}" for i in range(1, 10)]], missing=["BOQ"])
    elif n == 15:
        header = packet(data, "R01", ["NIT", "SBD"])
        _mirror(header["files"][0]["versions"][0], rows[0], until=NOW)
        _mirror(header["files"][1]["versions"][0], rows[1])
    else:
        name = {7: "SBD", 8: "BOQ", 9: "Bundle", 10: "BOQ", 13: "Bundle", 22: "Bundle",
                23: "BOQ", 25: "SBD"}.get(n, "NIT")
        header = packet(data, "R01", [name])
        doc = header["files"][0]
        version = doc["versions"][0]
        row = rows[0]
        if n in (9, 22):
            _zip(version, row, n == 22)
        elif n in (10, 23):
            revised(data, doc, rename=n == 23)
        elif n == 11:
            short = pdf().ljust(8000)
            version.update(bytes=8192, sha256=checksum(short))
            row["source"] = response(short, "short-check")
            _mirror(version, row)
            version.pop("sha256")
        elif n == 12:
            _mirror(version, row)
            other = pdf(width=602)
            row["copy"] = response(other, "mirror-J")
            version["mirror"]["sha256"] = checksum(other)
        elif n in (13, 16):
            version.pop("sha256")
            if n == 13:
                version["name"] = "Accounting.zip"
                version["url"] = row["url"] = "https://road.example/R01/Accounting.zip"
            row["source"] = response(b"<html>Login required</html>" if n == 13
                                     else b"<!doctype html><body>Error</body>", "check-template")
        elif n in (14, 20, 24):
            row["source"] = dict(checked_at=NOW, reference="check-dead", status=404)
            if n == 20:
                version["removed"] = dict(at="2026-01-25T06:30:00Z", reference="issuer-removal")
            elif n == 24:
                version["expires_at"] = "2026-01-25T12:00:00+05:30"
        elif n == 21:
            header["total"] = None
            header["manifest"]["reference"] = "notice-other-documents"
        elif n == 25:
            row["issue"] = dict(reference="missing-sbd", opened_at=OBSERVED, scheduled_at="2026-01-25T06:00:00Z")
    return data
