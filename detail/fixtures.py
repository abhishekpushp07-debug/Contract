"""Synthetic detail tables on a reserved domain. No publisher material."""
from base64 import b64encode
from html import escape

from sources.onboarding import evaluate


_ROWS = {
    1: [("Tender Type", "Open")],
    2: [("Organisation Chain", "Canal Board > Engineering Division")],
    3: [("Reference", "NIT/07/2026-27")],
    4: [("Tender Type", "Limited")],
    5: [("Procurement Category", "Civil Construction")],
    6: [("Offered Currency", "USD"), ("Accepted Price", "USD 74500")],
    7: [("Estimate", "INR 830000"), ("Accepted Price", "INR 798000")],
    8: [("Estimate", "12,34,567.80")],
    9: [("Estimate", "INR 1.25 crore"), ("Accepted Price", "98 lakh"), ("EMD", " ")],
    10: [("Tender Fee", "Nil"), ("EMD", "Nil")],
    11: [("Estimate", "Refer NIT"), ("EMD", "Refer to NIT")],
    12: [("EMD Exemption", "MSME exemption only on submission of a valid certificate.")],
    13: [("EMD", "10000"), ("Tender Fee", "500")],
    14: [("EMD", "INR 10000"), ("Processing Fee", "INR 200")],
    15: [("Submission Mode", "Offline sealed bid")],
    16: [("Issue Date", "1 March 2026"), ("Submission Start", "2 March 2026")],
    17: [("Submission End", "12 March 2026 15:00 IST")],
    18: [("Submission End", "12 March 2026 15:00 IST"), ("Bid Opening", "12 March 2026 16:30 IST")],
    19: [("Pre-bid Meeting", "4 March 2026")],
    20: [("Work Duration", "Within 90 calendar days")],
    21: [("Contract Period", "18 months")],
    22: [("Inviting Authority", "Canal House, East Bank"), ("Work Location", "South lock")],
    23: [("Tender Status", "Technical Evaluation")],
    24: [("Reference", "NIT/08"), ("Tender Type", "Open"), ("EMD", "₹1000"),
         ("Canal Section", "West"), ("Estimate", "₹96,500")],
    25: [("Submission Start", "13 March 2026 12:30 IST"), ("Submission End", "12 March 2026 15:00 IST")],
    26: [("Submission End", "12 March 2026")],
}


def sample(body, *, notice=False, tenant="delta", official_id="CNL-007"):
    url = "https://canals.example/delta/" + ("invitation.txt" if notice else "detail")
    scope = dict(buyer="canals", source_id="works", tenant=tenant, selector="gates")
    route = dict(scope, url=url)
    citation = dict(kind="official", source="Canal directory p. 4", observed_at="2026-01-07T09:00:00Z")
    identity = dict(candidates=[dict(route, display_name="Canal works")],
                    links=[dict(route, evidence=citation)])
    source_key = evaluate(identity)["profiles"][0]["source_key"]
    capture = dict(source_key=source_key, url=url, mime="text/plain" if notice else "text/html",
                   observed_at="2026-03-01T08:30:00Z", fetched_at="2026-03-01T08:30:02Z",
                   processed_at="2026-03-01T08:31:47Z", body_b64=b64encode(body.encode()).decode())
    return dict(identity=identity, request=dict(scope, operation="detail", official_id=official_id),
                capture=capture)


def table(rows, *, official_id="CNL-007", title="Gate & channel repair — Lot 2"):
    entries = [("Tender ID", official_id), ("Title", title), *rows]
    cells = "".join(f"<tr><th>{escape(label)}</th><td>{escape(raw)}</td></tr>" for label, raw in entries)
    return f"<table>{cells}</table>"


def fixture(n):
    panel = sample(table(_ROWS[n]))
    if n == 26:
        heading = "Notice Inviting Tender\nTender ID: CNL-007\n"
        panel["nit"] = sample(heading + "\f" + heading + "Submission End: 12 March 2026 17:00 IST",
                              notice=True)
    return panel
