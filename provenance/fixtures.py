"""Small, original offline records. Every address uses the reserved .example suffix."""
from base64 import b64encode


_BOARD = "https://water.gov.example/notices/46"
_MIRROR = "https://gazette.gov.example/water/46"
_CLOSE = "2026-03-31 17:00 IST"


def _pdf():
    """Make a four-page PDF with the deadline in the final page's content stream."""
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Count 4 /Kids [4 0 R 6 0 R 8 0 R 10 0 R] >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for line in ("Water board", "Pump repairs", "Schedule", f"Deadline {_CLOSE}"):
        stream = f"BT /F1 14 Tf 40 680 Td ({line}) Tj ET\n"
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 500 750] "
                       "/Resources << /Font << /F1 3 0 R >> >> "
                       f"/Contents {len(objects)+2} 0 R >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}endstream")
    pdf = "%PDF-1.4\n"
    xref = f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n"
    for n, item in enumerate(objects, start=1):
        xref += f"{len(pdf):010} 00000 n \n"
        pdf += f"{n} 0 obj\n{item}\nendobj\n"
    trailer = f"trailer\n<< /Root 1 0 R /Size {len(objects)+1} >>\nstartxref\n{len(pdf)}\n%%EOF\n"
    return (pdf + xref + trailer).encode("ascii")


def _fact(raw=_CLOSE, name="deadline", kind="time", **location):
    return dict(name=name, raw=raw, kind=kind, **location)


def _capture(seq=1, *, facts=None, body=None, day=4, seen="11:06", fetched="11:07",
             processed="11:09", source="water", url=_BOARD, parser="reader-A",
             mapping="mapping-1", **extra):
    facts = facts or [_fact()]
    if body is None:
        body = "".join(f"{f['name']} = {f['raw']}\n" for f in facts).encode()
    prefix = f"2026-03-{day:02}T"
    return dict(sequence=seq, fields=facts, source_key=source, url=url,
                observed_at=prefix+seen+":00Z", fetched_at=prefix+fetched+":00Z",
                processed_at=prefix+processed+":00Z", body_b64=b64encode(body).decode(),
                parser_version=parser, normalization_version=mapping, **extra)


def _amendment(seq, name, day, effective_day, value):
    event = dict(id=name, valid_from=f"2026-03-{effective_day:02}T08:00:00Z")
    return _capture(seq, day=day, event=event, facts=[_fact(value)])


def fixture(n):
    options = {}
    if n == 1:
        observations = [_capture(facts=[_fact("09:30", "opening")])]
    elif n == 2:
        observations = [_capture(facts=[_fact("02/03/26", "issued")])]
    elif n == 3:
        observations = [_capture()]
    elif n == 4:
        citation = dict(kind="official", source="Water board time convention, section 2",
                        observed_at="2026-02-20T08:00:00Z")
        options["defaults"] = dict(water=dict(name="UTC", evidence=citation))
        observations = [_capture(facts=[_fact("2026-03-19 16:45")])]
    elif n == 5:
        observations = [_capture(facts=[_fact("04/05/2026")])]
    elif n == 6:
        observations = [_capture(facts=[_fact("31 March")])]
    elif n == 7:
        observations = [_capture(facts=[_fact("")])]
    elif n == 8:
        observations = [_capture(seen="10:04", fetched="10:05", processed="10:06"),
                        _capture(2, seen="10:10", fetched="10:11", processed="10:12")]
    elif n == 9:
        observations = [_capture(facts=[_fact("Pump repair", "title", "text")])]
    elif n == 10:
        # A second extraction supplies a real, different processing clock for the control.
        observations = [_capture(), _capture(2, processed="11:16", parser="reader-fix")]
    elif n == 11:
        observations = [_capture(), _capture(2, day=11)]
    elif n == 12:
        observations = [_capture(server_at="2026-03-04T11:08:30Z")]
    elif n == 13:
        observations = [_amendment(1, "extension", 4, 5, "2026-04-02 17:00 IST")]
    elif n == 14:
        observations = [_capture(12), _capture(7)]
    elif n == 15:
        observations = [_capture(), _capture(2, parser="reader-B", processed="15:13")]
    elif n == 16:
        money = [_fact("₹2,50,000", "amount", "text")]
        observations = [_capture(facts=money, mapping="money-3"),
                        _capture(2, facts=money, processed="15:30", mapping="money-4")]
    elif n == 17:
        observations = [_capture(), _capture(2, source="gazette", url=_MIRROR)]
    elif n == 18:
        observations = [_capture(), _capture(2, day=5, facts=[_fact("2026-04-01 15:00 IST")])]
    elif n == 19:
        observations = [_capture(url=_BOARD+".pdf", body=_pdf(), facts=[_fact(page=4)])]
    elif n == 20:
        table = f"stage,when\nopening,2026-03-01\ndeadline,{_CLOSE}\n".encode()
        cell = dict(table="schedule", row=3, column=2)
        observations = [_capture(url=_BOARD+".csv", body=table, facts=[_fact(cell=cell)])]
    elif n == 21:
        page = f"deadline = {_CLOSE}\nstatus = open\nLegend: open or closed\n"
        observations = [_capture(body=page.encode(), facts=[_fact(), _fact("open", "status", "text")])]
        options["elapsed_status"] = dict(deadline="deadline", status="status",
                                          as_of="2026-03-31T12:00:00Z")
    elif n == 22:
        observations = [_capture(facts=[_fact("2026-03-26")]),
                        _capture(2, source="gazette", url=_MIRROR, facts=[_fact("2026-03-28")])]
    elif n == 23:
        observations = [_amendment(14, "correction", 5, 6, "2026-04-02"),
                        _amendment(9, "extension", 4, 6, "2026-04-01")]
    elif n == 24:
        observations = [_amendment(1, "initial", 4, 4, "2026-03-19"),
                        _amendment(2, "revised", 5, 5, "2026-03-25"),
                        _amendment(3, "initial", 12, 4, "2026-03-19")]
    elif n == 25:
        observations = [_capture(facts=[_fact("2026-03-31 17:00 UTC+05:30")])]
    elif n == 26:
        observations = [_capture(facts=[_fact("2026-03-31")]),
                        _capture(2, day=5, parser="reader-B", mapping="mapping-2",
                                 url=_BOARD+".pdf", body=_pdf(), facts=[_fact(page=4)])]
    else:
        raise ValueError("Unknown evidence case")
    return dict(record_id="water-46", observations=observations, **options)
