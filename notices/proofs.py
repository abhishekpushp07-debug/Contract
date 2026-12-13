"""Offline examples with independent observations of structured and rendered detail."""
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
import re

from identity.model import encode
from indexing.model import digest
from policy.model import fields, require
from .model import render_detail


ROOT = "https://works.example/"
PDF = b"%PDF-1.7\n% Synthetic retained evidence for an offline test only\n%%EOF\n"
HASH = "c31858b44289a4be29f96399b12454cc8292b6e0f5374006a1601a53d71584c0"
DAY = "2026-06-10"
CHECK = "2026-05-09T10:30:00Z"


def fixture(n):
    unit = dict(id="A", title="Drainage", changes=[], evidence=[], notes=[], deadline=DAY)
    tender = dict(id="T22", reference="NIT/15", source=ROOT + "notice/T22", buyer="North Council",
                  checked=CHECK, title="Street improvements", category="Works", lots=[unit])
    archive = [tender]
    lot = dict(id="A", documents=[])
    review = dict(lots=[lot])

    def add(role, name, **extra):
        url = ROOT + "files/" + name
        unit["evidence"].append(dict(label=role, url=url))
        lot["documents"].append(dict(url=url, **extra))
        return url

    if n == 1:
        archive.append(dict(deepcopy(tender), id="T23", buyer="South Council", source=ROOT + "notice/T23"))
    elif n == 2:
        review["portal_id"] = "X7"
    elif n == 3:
        tender.update(issued="2026-06-01", checked="2026-06-03T10:30:00Z")
    elif n in (4, 25):
        for i in range(3 if n == 4 else 1):
            revised = f"2026-06-{12 + i * 2}"
            citation = dict(label=f"Correction {i + 1}", url=ROOT + f"changes/{i + 1}.pdf#page=1")
            unit["changes"].append({"from": unit["deadline"], "to": revised, "evidence": citation})
            unit["deadline"] = revised
        if n == 25:
            review.update(revision=7, cached_revision=6)
    elif n in (5, 16):
        tender["lots"].append(dict(deepcopy(unit), id="B", title="Streetlights"))
        if n == 16:
            unit.pop("deadline")
            unit.update(status="cancelled")
            review["lots"].append(dict(id="B", active=True))
    elif n == 6:
        for role, name in [("NIT", "nit.pdf"), ("SBD", "sbd.pdf"), ("BOQ", "rates.xlsx"),
                           ("Drawing", "plan.dwg"), ("Annexure", "list.csv")]:
            add(role, name)
    elif n in (7, 14):
        record = dict(kind="signed-original" if n == 7 else "original", body_b64=b64encode(PDF).decode(),
                      sha256=HASH)
        citation = add("SBD", "sbd.pdf", retained=record)
        if n == 7:
            unit["evidence"][0]["access"] = "mirrored"
            record["grant"] = dict(tenant="archive", issuer="North Council", source=ROOT + "notice/T22",
                                   canonical_id="T22", lot="A", citation=citation, sha256=HASH,
                                   purpose="download-original")
        else:
            lot["documents"][0]["version"] = "V2"
    elif n == 8:
        add("BOQ", "rates.xlsx")
    elif n == 9:
        add("Drawing", "plan.dwg", restricted="Sign in on the issuer site to request this drawing.")
    elif n == 10:
        lot["missing"] = [dict(name="Schedule C", cited_by=add("SBD", "sbd.pdf#page=3"))]
    elif n == 11:
        add("BOQ", "rates-v1.xlsx", version="V1")
        add("BOQ", "rates-v2.xlsx", version="V2", supersedes="V1")
    elif n == 12:
        add("SBD", "sbd.pdf", locator=dict(label="Eligibility", physical_page=22))
    elif n == 13:
        add("BOQ", "rates.xlsx", locator=dict(label="Quantity", sheet="Rates", cell="E9"))
    elif n == 15:
        add("Pre-bid minutes", "minutes.pdf#page=4",
            reply=dict(question="Q6", response="Price the BOQ in cubic metres."))
    elif n in (17, 26):
        relation, related = ("predecessor", "T8") if n == 17 else ("successor", "T23")
        if n == 17:
            tender.update(title="Street improvements, third call")
        else:
            review["retired"] = True
        archive.append(dict(deepcopy(tender), id=related, source=ROOT + "notice/" + related,
                            reference="NIT/" + related[1:], title="Related works"))
        review[relation] = dict(id=related, citation=tender["source"])
    elif n == 18:
        review["published_ist"] = "2026-05-01T13:00"
    elif n == 19:
        lot["deposit_sources"] = [dict(url=add("NIT", "nit.pdf"), amount=5000),
                                  dict(url=add("SBD", "sbd.pdf"), amount=6000)]
    elif n == 20:
        review["first_seen"] = "2026-05-02T10:30:00Z"
    elif n == 21:
        review["ticket_expires"] = "2026-05-10T10:30:00Z"
        add("BOQ", "rates.xlsx")
    elif n == 22:
        add("Drawing", "large-plan.zip", size_bytes=125829120)
    elif n == 23:
        add("NIT", "nit.pdf")
    elif n == 24:
        lot["files_unavailable"] = dict(listing=tender["source"], file=add("Drawing", "plan.dwg"), checked=CHECK)
    else:
        raise ValueError("Unknown example")
    review["tender_sha256"] = digest(tender)
    request = dict(canonical_id="T22", archive=archive, review=review)
    if n == 21:
        request["lot"] = "A"
    return dict(request=request, compare=["T23"] if n == 1 else [], device="Android" if n == 22 else "desktop")


def replay(panel):
    fields(panel, "request compare device")
    req = panel["request"]
    return dict(page=render_detail(**req),
                comparisons=[render_detail(key, archive=req["archive"]) for key in panel["compare"]])


# These are observations at the reader boundary, independent of the fixture
# construction. The negative variant changes the view a person actually sees.
CHECKS = {
    1: ("North Council · NIT/15", "NIT/15", "issuer missing beside shared reference"),
    2: ("<dt>Canonical ID</dt><dd>T22</dd><dt>Portal ID</dt><dd>X7</dd>", "X7", "portal ID substituted without labels"),
    3: ("<dt>Notice issue date</dt><dd>2026-06-01</dd>", "<dt>Notice issue date</dt><dd>2026-06-10</dd>", "issue and close reversed"),
    4: ("From 2026-06-10 to 2026-06-12", "2026-06-16", "latest deadline only"),
    5: ("<h2>Lot A · Drainage</h2>", "<h2>Drainage and streetlights</h2>", "lot scopes merged"),
    6: ("<strong>Drawing</strong>", "", "PDF-only list"),
    7: ('download="sbd.pdf">Download signed original', 'download="summary.pdf">Download signed original', "generated summary labelled original"),
    8: ('href="https://works.example/files/rates.xlsx">Open at source', 'href="/download/empty">Download', "empty internal download"),
    9: ("Restricted · Sign in on the issuer site to request this drawing.", "404", "unexplained restriction"),
    10: ("Schedule C · missing", "Complete package", "missing schedule hidden by completeness claim"),
    11: ("BOQ · V1 (historical)", "", "superseded V1 disappears"),
    12: ('sbd.pdf#page=22">Eligibility · Physical page 22', 'sbd.pdf#page=1">Eligibility', "PDF cover instead of physical page 22"),
    13: ("Quantity · Rates!E9", "Spreadsheet", "worksheet and cell omitted"),
    14: (HASH, sha256(b"Street improvements").hexdigest(), "title hash substituted for retained bytes"),
    15: ('minutes.pdf#page=4">Q6 · Official minutes', 'faq">FAQ', "unattributed FAQ"),
    16: ("Status · cancelled", "Entire bid cancelled", "cancellation applied to whole invitation"),
    17: ('href="/?tender=T8">Predecessor · T8', 'href="/?tender=T22">Merged calls', "two calls merged"),
    18: ("2026-05-01 13:00 IST", "2026-05-01 13:00", "publication zone omitted"),
    19: ("Unresolved · Check both sources", "EMD ₹5000", "single arbitrary EMD asserted"),
    20: ("<dt>Notice issue date</dt><dd>Unconfirmed</dd>", "<dt>Notice issue date</dt><dd>2026-05-02</dd>", "observation presented as publication"),
    21: ('href="/?tender=T22&amp;lot=A">Permanent link', 'href="/?tender=T22&amp;lot=A&amp;ticket=temporary">Permanent link', "expiring ticket in permalink"),
    22: ('href="https://works.example/files/large-plan.zip">Open at source · large-plan.zip', 'href="/viewer">Open viewer again', "mobile viewer loop"),
    23: ("<h2>Summary</h2>", "<h2>Details</h2>", "generic headings repeated"),
    24: ("listing available, document route unavailable", "Whole service down", "partial outage escalated"),
    25: ("<dt>Projection revision</dt><dd>7</dd>", "<dt>Projection revision</dt><dd>6</dd>", "stale revision and deadline"),
    26: ("Retired tender · Archived for reference", "404", "retired bookmark lost"),
}


def validate(n, result):
    page = result["page"]
    html = page["html"]
    lots = page["lots"]
    unit = lots[0]
    files = unit["documents"]
    wanted, _, reason = CHECKS[n]
    valid = wanted in html
    if n == 1:
        valid &= "South Council · NIT/15" in result["comparisons"][0]["html"]
    elif n == 2:
        valid &= page["canonical_id"] == "T22" and page["portal_id"] == "X7"
    elif n == 3:
        valid &= "<dt>Submission deadline</dt><dd>2026-06-10</dd>" in html
    elif n == 4:
        valid &= (re.findall(r"From (\S+) to (\S+)", html) == [
            ("2026-06-10", "2026-06-12"), ("2026-06-12", "2026-06-14"), ("2026-06-14", "2026-06-16")])
    elif n == 5:
        valid &= len(lots) == 2 and "</section><section><h2>Lot B · Streetlights</h2>" in html
    elif n == 6:
        valid &= re.findall(r"<strong>(.*?)</strong>", html) == ["NIT", "SBD", "BOQ", "Drawing", "Annexure"]
    elif n == 7:
        valid &= files[0]["access"] == "downloadable" and files[0]["sha256"] == HASH
        valid &= 'href="data:application/pdf;base64,' + b64encode(PDF).decode() + '"' in html
    elif n in (8, 22):
        valid &= files[0]["access"] == "source-only" and "download=" not in html
    elif n == 9:
        valid &= files[0]["access"] == "restricted" and "plan.dwg" not in html
    elif n == 10:
        valid &= "sbd.pdf#page=3" in html and "Complete package" not in html
    elif n == 11:
        valid &= "BOQ · V2 (current)" in html and "rates-v1.xlsx" in html and "rates-v2.xlsx" in html
    elif n in (12, 13):
        valid &= files[0]["locator"]["location"] == ("Physical page 22" if n == 12 else "Rates!E9")
    elif n == 14:
        valid &= files[0]["sha256"] == HASH and "SBD · V2 (current)" in html
    elif n == 15:
        valid &= "Price the BOQ in cubic metres." in html
    elif n == 16:
        valid &= "Status · active at observation" in html and lots[1]["status"] == "active at observation"
    elif n == 17:
        valid &= page["canonical_id"] == "T22" and "third call" in html
    elif n == 18:
        valid &= "<dt>Published</dt>" in html
    elif n == 19:
        valid &= "₹5000" in html and "₹6000" in html and unit["emd"] is None
    elif n == 20:
        valid &= "First seen</dt><dd>2026-05-02" in html and "Last verified</dt><dd>2026-05-09" in html
    elif n == 21:
        valid &= "ticket" not in html and page["permalink"] == "/?tender=T22&lot=A"
    elif n == 23:
        valid &= re.findall(r"<h([1-6])>(.*?)</h\1>", html) == [
            ("1", "Street improvements"), ("2", "Summary"), ("2", "Lot A · Drainage"), ("3", "Documents · Lot A")]
    elif n == 24:
        valid &= unit["health"] == "listing available, document route unavailable"
    elif n == 25:
        valid &= page["stale_cache"] and "Submission deadline</dt><dd>2026-06-12" in html
    elif n == 26:
        valid &= "Successor · T23" in html and page["retired"] and "No active deadline" in html
    require(valid, reason)


def mutate(n, result):
    page = result["page"]
    old, new, _ = CHECKS[n]
    original = page["html"]
    html = original.replace(old, new)
    if n == 3:
        html = html.replace("Submission deadline</dt><dd>2026-06-10", "Submission deadline</dt><dd>2026-06-01")
    elif n == 4:
        html = re.sub("<ol>.*?</ol>", "<p>2026-06-16</p>", original)
    elif n == 5:
        html = re.sub("</section><section>.*?</section>", "</section>", html)
    elif n == 6:
        html = re.sub(r"<li><strong>(?:BOQ|Drawing|Annexure)</strong>.*?</li>", "", original)
    elif n == 7:
        html = html.replace(b64encode(PDF).decode(), b64encode(b"%PDF-1.7\nSummary\n%%EOF").decode())
    elif n == 11:
        html = re.sub(r"<li><strong>BOQ · V1 .*?</li>", "", original)
    elif n == 15:
        html = re.sub(r"<li>.*?</li>", "<li>FAQ · Price the BOQ in cubic metres.</li>", html)
    elif n == 16:
        html = html.replace("Status · active at observation", "Status · cancelled")
    elif n == 19:
        html = re.sub(r"<ul>.*?</ul>", "", html, count=1)
    elif n == 23:
        html = re.sub(r"<h([1-6])>.*?</h\1>", r"<h\1>Details</h\1>", html)
    elif n == 25:
        html = html.replace("Submission deadline</dt><dd>2026-06-12", "Submission deadline</dt><dd>2026-06-10")
    elif n == 26:
        html = "<h1>404</h1>"
    require(html != original, "Mutation did not change the page")
    page["html"] = html


def prove(n):
    example = fixture(n)
    raw = encode(example).encode()
    decision = replay(example)
    validate(n, decision)
    altered = deepcopy(decision)
    mutate(n, altered)
    expected, _, reason = CHECKS[n]
    try:
        validate(n, altered)
    except ValueError as exc:
        require(str(exc) == reason, "Wrong mutation")
    else:
        raise AssertionError("Undetected detail error")
    require(replay(json.loads(raw)) == decision, "Serialized replay differs")
    return dict(case=f"P077.{n:02}", pocket=f"C077.{n - int(n > 7):02}", fixture=example,
                input_sha256=sha256(raw).hexdigest(), expected=expected, decision=decision,
                result="pass", replay="pass", mutation_detected=reason)
