"""Synthetic private register extracts. The example publisher only uses .example URLs."""
from base64 import b64encode
from copy import deepcopy

from sources.onboarding import evaluate
from .model import key


TITLE = "Canal bank repair"
REF = "NIT-001/A"


def _notice(page, values):
    """Write a synthetic ASCII PDF whose final sheet carries the cited lines."""
    pages = " ".join(f"{4 + index} 0 R" for index in range(page))
    stream = "BT /F 12 Tf 25 525 Td 18 TL\n"
    for name, value in values.items():
        text = (name + " = " + value).encode("ascii").hex()
        stream += f"<{text}> Tj T*\n"
    stream += "ET\n"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {page} /Kids [{pages}] /MediaBox [0 0 600 600] "
        "/Resources << /Font << /F << /Type /Font /Subtype /Type1 /BaseFont /Courier >> >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
        *(["<< /Type /Page /Parent 2 0 R >>"] * (page - 1)),
        "<< /Type /Page /Parent 2 0 R /Contents 3 0 R >>",
    ]
    payload = bytearray(b"%PDF-1.5\n")
    offsets = ["0000000000 65535 f "]
    for object_id, contents in enumerate(objects, 1):
        offsets.append(f"{len(payload):010d} 00000 n ")
        payload.extend(f"{object_id} 0 obj\n{contents}\nendobj\n".encode())
    index = len(payload)
    payload.extend(f"xref\n0 {len(offsets)}\n".encode())
    payload.extend("\n".join(offsets).encode())
    payload.extend(f"\ntrailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
                   f"startxref\n{index}\n%%EOF\n".encode())
    return bytes(payload)


def delivery(record="works-1", *, seq=1, buyer="canal", source="board", tenant="east",
             kind="listing", section="list", page=None, title=TITLE, **facts):
    suffix = "notice.pdf" if page else section
    url = f"https://{source}.example/{tenant}/{suffix}"
    scope = dict(buyer=buyer, source_id=source, tenant=tenant, selector=tenant, url=url)
    profile = dict(scope, evidence=dict(kind="official", observed_at="2026-04-01T10:00:00Z",
                                       source="Works directory, page 8"))
    identity = evaluate(dict(candidates=[dict(scope, display_name="Works")], links=[profile]))
    values = facts if kind == "removed" else dict(title=title, **facts)
    body = "\n".join(f"{name} = {value}" for name, value in values.items()).encode()
    if page:
        body = _notice(page, values)
    items = [dict(name=name, raw=value, kind="time" if name == "deadline" else "text",
                  **(dict(page=page) if page else {})) for name, value in values.items()]
    clock = f"2026-04-{seq+1:02}T11:00:00Z"
    observation = dict(sequence=seq, source_key=identity["profiles"][0]["source_key"],
                       url=url, observed_at=clock, fetched_at=clock, processed_at=clock,
                       parser_version="extract-1", normalization_version="mapping-1",
                       body_b64=b64encode(body).decode(), fields=items)
    return dict(profile=profile, record=record, kind=kind, envelope=f"fetch-{seq}",
                observation=observation)


def fixture(n):
    issue = delivery(reference=REF)
    portal = delivery(portal_id="P-14")
    if n == 1:
        records = [issue, delivery(seq=2, reference=REF, title="Canal bank restoration")]
    elif n == 2:
        records = [portal, delivery(source="works", portal_id="P-14", seq=2)]
    elif n == 3:
        records = [delivery(reference="NIT-03"),
                   delivery(buyer="roads", reference="NIT-03", seq=2)]
    elif n == 4:
        records = [delivery("index", reference=REF), delivery("archive", section="archive", reference=REF, seq=2)]
    elif n == 5:
        records = [issue]
    elif n == 6:
        records = [delivery(reference="NIT-001/a")]
    elif n == 7:
        records = [delivery(reference="NIT / 07"), delivery("detail", reference="NIT/07", seq=2)]
    elif n == 8:
        records = [issue, delivery("works-2", reference="NIT-001/B", seq=2)]
    elif n == 9:
        records = [delivery(reference="NIT 10", financial_year="2025-26"),
                   delivery(reference="NIT 10", financial_year="2026-27", seq=2)]
    elif n == 10:
        records = [issue, delivery("call2", reference=REF + " Second Call", seq=2)]
    elif n == 11:
        records = [portal, delivery(seq=2, kind="detail", page=2, reference=REF)]
    elif n == 12:
        records = [delivery(portal_id="P-14", reference=REF)]
    elif n in (13, 26):
        records = [delivery(portal_id="P-14", reference=REF),
                   delivery("gazette-8", source="gazette", reference=REF, seq=2,
                            bulletin="April-2026", publication_id="B-8")]
    elif n in (14, 15):
        records = [portal, deepcopy(portal)]
    elif n == 16:
        return dict(deliveries=[portal, delivery("other", reference="NIT-02", seq=2)],
                    conflicting=delivery("other", portal_id="P-14", seq=3))
    elif n == 17:
        records = [delivery(kind="detail")]
    elif n == 18:
        records = [delivery("rural", title="Roadwork"), delivery("urban", title="Roadwork")]
    elif n == 19:
        records = [delivery(reference=REF, deadline="2026-04-18T15:00Z"),
                   delivery(reference=REF, seq=2, deadline="2026-04-25T15:00Z")]
    elif n in (20, 21):
        records = [issue, delivery("crosspost", source="notices", seq=2)]
    elif n == 22:
        related = delivery("mirror", seq=2, source="register", page=7,
                           clause="Cross-post of NIT-001/A under the works programme.")
        related["approval"] = dict(operator="reviewer-4", approved_at="2026-04-04T00:00:00Z",
                                   target_observation=key("obs", issue["observation"]["source_key"],
                                                          issue["record"], issue["envelope"]),
                                   cited_alias=REF)
        records = [issue, related]
    elif n == 23:
        records = [issue, delivery(seq=2, kind="removed", removed="removed")]
    elif n == 24:
        records = [delivery(reference=REF, title="Canal, bank repair", deadline="2026-04-18T15:00Z"),
                   delivery(reference=REF, title="Canal bank repair", deadline="2026-04-25T15:00Z",
                            seq=2)]
    elif n == 25:
        records = [delivery("15", buyer="district", portal_id="15", financial_year="2025-26"),
                   delivery("15", buyer="district", portal_id="15", financial_year="2026-27", seq=2)]
    else:
        raise ValueError("Unknown identity case")
    return dict(deliveries=records)
