"""Fictional public checklists and corresponding, sometimes incomplete, captures."""
from base64 import b64decode
from datetime import timedelta
from hashlib import sha256

from budget.model import digest
from documents.fixtures import pdf
from identity.fixtures import delivery
from lots import scope
from manifest import discover
from manifest.fixtures import REF, notice, review
from packs import publication_digest
from packs.fixtures import DIRECTORY, NOTICE, panel, publication, register
from validators.metadata import stamp, utc
from versions import review_digest
from versions.fixtures import book
from .evidence import locator, clause_locator


def freeze(*samples):
    return dict(samples=list(samples), sha256=digest(list(samples)))


def expected(name, role, url, *, lot="1", version=None, clause=None, mandatory=True):
    return dict(id=name, role=role, locator=locator(url), lot=lot, version=version, access="public",
                clause=clause or "Schedule A item " + name, mandatory=mandatory)


def _sample(pack, files, *, source="board", tenant="east", family="municipal", age=4):
    # Create the issuer side from the printed identifiers and an explicit file
    # list. Do not use the pack report to infer its own denominator.
    parent = delivery(source=source, tenant=tenant, reference=REF, portal_id="BR-0071")
    profile = scope(parent)
    identity = dict(source_key=profile["source_key"], buyer="canal", tenant=tenant,
                    selector=tenant, source_id=source)
    ref = dict(origin="manual", citation=f"{source} {tenant} issuer checklist p. 7",
               identity=identity, lots=list(pack["request"]["lots"]), tender_id=profile["tender_id"],
               as_of=pack["delivery_at"], family=family, authority_notices=7, value_inr=1500000,
               opened_at=stamp(utc(pack["delivery_at"]) - timedelta(days=age)),
               closes_at="2026-04-16T13:40:00Z", files=files)
    return dict(reference=ref, pack=pack, collector=dict(citation=f"{source} {tenant} pack export",
                                                       complete_badge=None, failures=[]))


def _town(source, tenant, family="municipal", age=4):
    manifest = register(["1"], common=True)
    invite = manifest["invitation"]
    parent = delivery(source=source, tenant=tenant, reference=REF, portal_id="BR-0071")
    invite.update(delivery=parent)
    event, = invite["events"]
    base = f"https://{source}.example/{tenant}/"
    event["scope"] = scope(parent)
    event["evidence"]["url"] = base + "lots.txt"
    url = base + "NIT.pdf"
    event["documents"][0]["url"] = url
    pack = panel([publication(manifest)], ["1"])
    snapshot, = pack["terms"]["snapshots"]
    snapshot.update(origin=f"https://{source}.example", url=base + "policy")
    return _sample(pack, [expected("notice", "nit", url)], source=source, tenant=tenant,
                   family=family, age=age)


def _drawing(index, lot="1"):
    name = f"drawing-{index}.pdf"
    return (lot, f"Drawing {index}", name, DIRECTORY + name)


def drawings(count, listed, copied, mirrored):
    """An adjustable checklist, export, verified receipt set and pack-terms grant set."""
    if not (0 < listed <= count <= 16 and 0 <= mirrored <= copied <= listed):
        raise ValueError("Invalid drawing quantities")
    entries = [_drawing(k) for k in range(1, count + 1)]
    files = [expected(f"plan-{i}", "drawing", row[3], version="R1") for i, row in enumerate(entries, 1)]
    copies = {url: [(name, pdf(["Title block: Site Plan", label]))]
              for _, label, name, url in entries[:copied]}
    pub = publication(register(["1"], rows=entries[:listed]), copies=copies)
    pack = panel([pub], ["1"])
    for rule in pack["terms"]["snapshots"][0]["rules"]:
        if rule["action"] == "mirror" and not any(rule["path"].endswith("/" + r[2])
                                                  for r in entries[:mirrored]):
            rule["effect"] = "deny"
    return _sample(pack, files)


def exit_example():
    sample = drawings(10, 10, 8, 2)
    # Keep the eighth validated retrieval, with no current-version timeline.
    pub, = sample["pack"]["publications"]
    pub["timelines"].pop()
    pub["sha256"] = publication_digest(pub)
    return freeze(sample)


def _office(count):
    lines = [f"Group 1 | Clause {i} | Drawing {i} :: Mandatory :: Office inspection at Division Office"
             for i in range(1, count + 1)]
    page = notice(*lines)
    checksum = sha256(b64decode(page["capture"]["body_b64"])).hexdigest()
    files = [dict(id=f"site-{i}", role="drawing", lot="1", version=None, mandatory=True,
                  access="office", clause=f"Clause {i}",
                  locator=clause_locator(checksum, 1, 2 + i, f"Clause {i}"))
             for i in range(1, count + 1)]
    return _sample(panel([publication(register(["1"], notices=[page]))], ["1"]), files)


def _bills(lots, *, wrong=False, replace=False):
    files, rows, copies = [], [], {}
    for i, lot in enumerate(lots, 1):
        name = "BOQ_" + lot + ".xlsx"
        url = DIRECTORY + name
        files.append(expected("bill-" + lot, "boq", url, lot=lot, version="R2" if replace else "R1"))
        if wrong and i > 1:
            continue
        rows.append((lots[-1] if wrong else lot, "BOQ R2" if replace else "BOQ", name, url))
        if not wrong:
            copies[url] = [(name, book(30+i))]
            if replace:
                copies[url].insert(0, (name, book(20)))
    manifest = register(lots, rows=rows)
    if replace:
        manifest["details"][0]["capture"].update(observed_at="2026-04-03T10:25:00Z",
                 fetched_at="2026-04-03T10:26:00Z", processed_at="2026-04-03T10:50:00Z")
        files[0].update(replacement_visible_at="2026-04-03T10:00:00Z", replacement_label="BOQ R2")
    pub = publication(manifest, copies=copies)
    return _sample(panel([pub], lots), files[:1] if wrong else files)


def _large():
    row = _drawing(7)
    body = pdf(*[["Title block: Site Plan", f"Engineering details {i}"] +
                 ["Site boundary survey point " + "12  " * 14] * 30 for i in range(48)])
    pub = publication(register(["1"], rows=[row]), copies={row[3]: [(row[2], body)]})
    obs = pub["timelines"][0]["observations"][0]
    obs["source"]["transfer"]["max_bytes"] = len(body) + 512
    obs["review_sha256"] = review_digest(obs)
    pub["sha256"] = publication_digest(pub)
    return _sample(panel([pub], ["1"]), [expected("plan", "drawing", row[3], version="R1")])


def _broken():
    row = _drawing(4)
    manifest = register(["1"], rows=[row])
    pub = publication(manifest, when="2026-04-09T12:00:00Z")
    doc, = discover(manifest)["documents"]
    checks = [dict(outcome="failed", reason="HTTP 404", url=row[3], at=f"2026-04-{d:02}T11:00:00Z")
              for d in (6, 9)]
    pub["manifest"]["reviews"] = [dict(review(doc), attempts=checks)]
    pub["sha256"] = publication_digest(pub)
    pack = panel([pub], ["1"])
    pack.update(started_at="2026-04-09T12:05:00Z", generated_at="2026-04-09T12:10:00Z",
                delivery_at="2026-04-09T12:15:00Z")
    return _sample(pack, [expected("plan", "drawing", row[3])])


def fixture(n):
    if type(n) is not int or n not in range(1, 27):
        raise ValueError("Unknown audit example")
    if n == 1:
        row = _drawing(1)
        pub = publication(register(["1"], rows=[row, row]),
                          copies={row[3]: [(row[2], pdf(["Title block: Site Plan"]))]})
        first = _sample(panel([pub], ["1"]), [expected("drawing", "drawing", row[3], version="R1")])
    elif n in (2, 3, 23, 24):
        samples = [_town("river", "east", age=1), _town("works", "north", "state", 90)]
        if n == 2:
            samples[1]["reference"]["files"].append(expected("bill", "boq", "https://works.example/north/B.xlsx"))
        if n in (23, 24):
            samples.append(_town("harbour", "south"))
        if n == 24:
            for sample in samples:
                ref = sample["reference"]
                site = ref["identity"]["source_id"]
                ref["files"].append(expected("spec", "sbd", f"https://{site}.example/SBD.pdf"))
                sample["collector"]["failures"].append(dict(id="spec", decoder="pdf-4", owner="docs-team",
                                                  citation=f"{site} PDF decoder error log line 7"))
        return freeze(*samples)
    elif n in (4, 6, 20, 22, 26):
        first = _town("canal", "west")
        ref = first["reference"]
        if n == 4:
            ref["value_inr"] = None
        if n == 6:
            ref["authority_notices"] = 1
        if n in (20, 26):
            ref["files"].append(expected("conditions", "sbd", "https://canal.example/west/SBD.pdf",
                                         clause="NIT page 2 clause 9"))
        if n in (22, 26):
            ref["files"].append(expected("bill", "boq", "https://canal.example/west/BOQ.xlsx"))
            first["collector"]["complete_badge"] = n == 22
            ref["files"][0]["mandatory"] = False
    elif n == 5:
        bill = ("1", "BOQ", "prices.xlsx", DIRECTORY+"prices.xlsx")
        plan = _drawing(1)
        pub = publication(register(["1"], common=True, rows=[bill, plan]))
        first = _sample(panel([pub], ["1"]), [expected("notice", "nit", NOTICE),
                        expected("price", "boq", bill[3]), expected("plan", "drawing", plan[3])])
    elif n in (7, 8, 15, 16, 18, 25):
        lots = ["A", "B", "C", "D", "E"] if n == 15 else ["A", "B"] if n in (8, 16) else ["1"]
        first = _bills(lots, wrong=n == 16, replace=n == 18)
        if n == 7:
            first["reference"]["closes_at"] = "2026-04-08T13:40:00Z"
        elif n == 15:
            first["reference"]["files"][-1]["version"] = "R2"
        elif n == 25:
            west = _town("board", "west")
            west["reference"]["files"].append(expected("bill-1", "boq", "https://board.example/west/b.xlsx"))
            return freeze(first, west)
    elif n in (9, 21):
        first = _office(1 if n == 9 else 4)
    elif n == 10:
        first = _large()
    elif n in (11, 12, 13, 14):
        first = drawings(8, 6, 4, 2)
    elif n == 17:
        rows = [("1", f"Other annexure {s}", f"{s}.pdf", DIRECTORY+f"{s}.pdf") for s in ("X", "Y")]
        first = _sample(panel([publication(register(["1"], rows=rows))], ["1"]),
                        [expected(r[2], "annexure", r[3]) for r in rows])
    elif n == 19:
        first = _broken()
    else:
        raise ValueError("Incomplete example")
    return freeze(first)
