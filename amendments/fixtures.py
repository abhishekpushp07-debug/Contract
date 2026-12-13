"""Reserved-domain examples, including the original source bytes."""
from base64 import b64encode
from hashlib import sha256
from html import escape

from adapter import replay
from documents.fixtures import pdf
from sources.onboarding import evaluate
from versions.fixtures import observation
from .captures import snapshot
from validators.metadata import utc

NOW = "2026-04-07T14:00:00Z"
PREVIOUS = "2026-04-07T09:30:00Z"
CURRENT = "2026-04-07T10:12:00Z"
PUBLISHED = "2026-04-07T10:00:00Z"


def row(tender="T42", native="", *, title="Harbour repairs", lot="1", body="Due 20 April",
        published="", visible="", zone="", changed="", label="", documents=None,
        extent="complete", required=""):
    return {"Tender ID": tender, "Lot": lot, "Title": title, "Corrigendum": native,
            "Body": body, "Published": published, "Visible": visible, "Timezone": zone,
            "Changed by": changed, "Change label": label, "Required": required,
            **({"Manifest": extent, "Documents": documents} if documents is not None else {})}


def _cell(name, value):
    if name == "Corrigendum" and value:
        return f'<a href="/orders/{escape(value)}.pdf">{escape(value)}</a>'
    if name == "Documents":
        return " ".join(f'<a href="/docs/{escape(d)}.pdf">{escape(d)}</a>' for d in value) or "None"
    return escape(value)


def pages(channel, batches, at=CURRENT, *, portal="board", tenant="east", buyer="canal"):
    result = []
    path = f"https://{portal}.example/{tenant}/{channel}/"
    tenant_scope = dict(buyer=buyer, source_id=portal, tenant=tenant, selector=tenant)
    citation = dict(kind="official", source="Canal bulletin directory, section 2",
                    observed_at="2026-04-01T00:00:00Z")
    for index, rows in enumerate(batches, 1):
        url = path + str(index)
        target = dict(tenant_scope, url=url)
        identity = dict(candidates=[dict(target, display_name="Harbour notices")],
                        links=[dict(target, evidence=citation)])
        source = evaluate(identity)["profiles"][0]["source_key"]
        html = "<p>No results</p>"
        if rows:
            columns = sorted(rows[0])
            lines = ["<tr>" + "".join(f"<th>{n}</th>" for n in columns) + "</tr>"]
            for r in rows:
                if sorted(r) != columns:
                    raise ValueError("Inconsistent fixture columns")
                lines.append("<tr>" + "".join(f"<td>{_cell(n, r[n])}</td>" for n in columns) + "</tr>")
            html = "<table>" + "".join(lines) + "</table>"
        if index < len(batches):
            html += f'<a rel="next" href="{path}{index+1}" data-page="{index+1}">Next</a>'
        body = html.encode()
        capture = dict(source_key=source, url=url, observed_at=at, fetched_at=at,
                       processed_at=at, mime="text/html", body_b64=b64encode(body).decode(),
                       sha256=sha256(body).hexdigest())
        result.append(dict(identity=identity, request=dict(tenant_scope, operation="listing"), capture=capture))
    return result


def stream(channel, current, previous=None, at=CURRENT, **kw):
    item = dict(channel=channel, current=pages(channel, current, at, **kw))
    if previous is not None:
        item["previous"] = pages(channel, previous, PREVIOUS, **kw)
    return item


def file_history():
    samples = [observation(ref, minute, pdf(["Notice Inviting Tender", "Due " + date]),
                           name="notice.pdf", role="nit")
               for ref, minute, date in (("prior", 2, "12 May"), ("replacement", 41, "24 May"))]
    return dict(as_of=NOW, observations=samples)


def fixture(n):
    data = dict(as_of=NOW, scans=[])
    add = data["scans"].append
    tender = row()
    correction = row(native="C-8", published=PUBLISHED)
    existing = row(native="C-7", published="2026-04-07T09:10:00Z")
    if n == 1:
        add(stream("notices", [[tender]], [[tender]]))
        add(stream("corrections", [[correction]], [[]]))
    elif n == 2:
        add(stream("notices", [[row(changed=PUBLISHED)]], [[row(changed="2026-04-06T10:00:00Z")]]))
    elif n in (3, 18, 19):
        new = "Due  20 April" if n == 18 else "Due 23 April" if n == 3 else "Due 20 May"
        add(stream("notices", [[row(body=new)]], [[tender]]))
    elif n in (4, 10, 11, 15):
        prior = ["NIT", "BOQ"]
        current = ["NIT", "BOQ", "SBD"]
        if n == 10:
            current = ["NIT"]
        if n == 11:
            prior, current = current, prior
        if n == 15:
            prior, current = ["NIT"], ["NIT", "Drawings"]
        add(stream("notices", [[row(documents=current)]], [[row(documents=prior)]]))
        if n == 15:
            source = data["scans"][0]["current"][0]["capture"]["source_key"]
            data["watches"] = [dict(source_key=source, tender="T42", lot="1", active=True)]
    elif n == 5:
        data["files"] = file_history()
    elif n == 6:
        add(stream("corrections", [[correction, existing]], [[existing]]))
    elif n == 7:
        late = row(tender="T05", published="2026-04-07T08:00:00Z")
        prior = row(tender="T04", published="2026-04-07T07:00:00Z")
        newest = row(tender="T07", published="2026-04-07T09:10:00Z")
        add(stream("notices", [[newest], [late, prior]], [[newest], [prior]]))
    elif n == 8:
        add(stream("newspaper", [[row(tender="17", title="Newspaper clipping",
                                      body="Harbour Daily, page 4, cites NIT 17")]]))
    elif n == 9:
        add(stream("corrections", [[row(native="C-8", body="Tender cancelled", label="Correction")]]))
    elif n == 12:
        for portal in ("board", "district"):
            add(stream("corrections", [[correction]], portal=portal))
        refs = [replay(s["current"][0])["observations"][0]["reference"] for s in data["scans"]]
        data["syndications"] = [dict(primary=refs[0], secondary=refs[1], citation="Joint issue 8, page 3")]
    elif n in (13, 23):
        c4, c5, c6 = [row(native="C-" + str(i)) for i in (4, 5, 6)]
        if n == 13:
            prior, now = [[existing, c6], [c5, c4]], [[correction, existing], [c6, c5], [c4]]
        else:
            prior, now = [[existing], [c6], [c4]], [[existing], [c6], [c5, c4]]
        channel = stream("corrections", now, prior)
        channel["cursor"] = snapshot("corrections", channel["previous"], utc(PREVIOUS))[0]["cursor"]
        add(channel)
    elif n == 14:
        add(stream("corrections", [[row(tender="T31", native="C-11")]]))
    elif n == 16:
        add(stream("corrections", [[correction]]))
    elif n == 17:
        add(stream("corrections", [[row(native="C-8", published="2026-04-07T10:00:00", zone="IST")]]))
    elif n == 20:
        add(stream("corrections", [[row(native="C-12", body="See amended BOQ", required="BOQ",
                                         documents=["NIT"])]]))
    elif n == 21:
        daily = row(native="C7")
        add(stream("corrections", [[daily]], [[daily]]))
        add(stream("archive", [[row(native="C8"), daily]]))
    elif n in (22, 25):
        add(stream("notices", [[tender]], [[tender]]))
        if n == 22:
            data["scans"][0]["previous"] = pages("notices", [[tender]], "2026-04-07T08:55:00Z")
            source = data["scans"][0]["current"][0]["capture"]["source_key"]
            data["outages"] = [dict(source_key=source, start="2026-04-07T09:00:00Z",
                                    end="2026-04-07T09:20:00Z", citation="Availability log, window 3")]
    elif n == 24:
        add(stream("corrections", [[row(native="C-9", visible="2026-04-07T10:02:00Z")]],
                   at="2026-04-07T10:08:00Z"))
    elif n == 26:
        add(stream("archive", [[row(native="C9", published="2026-04-05T10:12:00Z")]]))
    else:
        raise ValueError("Unknown example")
    return data
