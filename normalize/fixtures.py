"""Original, synthetic detail rows for an imaginary municipal directory."""
from base64 import b64encode
from html import escape

from sources.onboarding import evaluate


_ROWS = {
    1: [("Estimate", "1,23,45,678.90")],
    2: [("Estimate", "2.5 lakh")],
    3: [("Estimate", "0.375 crore")],
    4: [("Reference", "NIT/26-91"), ("Estimate", "₹575")],
    5: [("Estimate", "INR 73000 excludes taxes")],
    6: [("Estimate", "₹70,000 GST inclusive")],
    7: [("Estimate", "15 lakh"), ("Awarded Value", "13 lakh")],
    8: [("Estimated Value", "8–12 lakh")],
    9: [("Estimate", "Approximately 5 lakh")],
    10: [("Tender Fee", "  "), ("Processing Fee", "Nil")],
    11: [("Estimate", "Two lakh fifty thousand")],
    12: [("Estimate", "30000 (fifty thousand)")],
    13: [("Bid Security", "2% of quoted value")],
    14: [("Tender Fee", "700"), ("Portal Processing Fee", "300")],
    15: [("EMD", "₹12500"), ("EMD Exemption", "Exemption applies only to qualifying MSE.")],
    16: [("Turnover Threshold", "Not less than 2 crore")],
    17: [("Date Format", "DD/MM/YYYY"), ("Issue Date", "13/04/2027")],
    18: [("Issue Date", "04/05")],
    19: [("Submission End", "13 April 2027 17:00 IST")],
    20: [("Bid Opening", "14 April 2027")],
    21: [("Work Duration", "45 working days")],
    22: [("Contract Period", "18 months")],
    23: [("Portal Time Zone", "IST"), ("Submission End", "13 April 2027 16:00")],
    24: [("Estimate", "₹3.76 lakh")],
    25: [("Tender Fee", "1.005")],
    26: [("Estimate", " ₹1.5 crore "), ("EMD Exemption", "Only to qualifying MSE")],
}


def sample(rows, *, tenant="valley"):
    scope = dict(buyer="gardens", source_id="bids", tenant=tenant, selector="planting")
    route = dict(scope, url="https://gardens.example/planting/91")
    authority = dict(kind="official", source="Fictional park directory, entry 8",
                     observed_at="2026-04-11T10:15:00Z")
    identity = dict(candidates=[dict(route, display_name="Garden maintenance")],
                    links=[dict(route, evidence=authority)])
    source = evaluate(identity)["profiles"][0]["source_key"]
    entries = [("Tender ID", "GP-0091"), ("Title", "Replant the riverbank"), *rows]
    body = "<table>" + "".join(
        f"<tr><th>{escape(label)}</th><td>{escape(value)}</td></tr>" for label, value in entries
    ) + "</table>"
    capture = dict(url=route["url"], source_key=source, mime="text/html",
                   body_b64=b64encode(body.encode()).decode(), observed_at="2026-04-17T09:00:00Z",
                   fetched_at="2026-04-17T09:00:01Z", processed_at="2026-04-17T09:00:04Z")
    return dict(identity=identity, request=dict(scope, operation="detail", official_id="GP-0091"),
                capture=capture)


def fixture(n):
    panel = sample(_ROWS[n])
    if n == 25:
        panel["rounding"] = dict(places=2, mode="half_up")
    return panel
