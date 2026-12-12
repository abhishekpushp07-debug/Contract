"""Synthetic issuers and in-memory file responses. No DNS queries or live hosts."""
from copy import deepcopy


SOURCE = "https://bids.example"
FILE = "https://cdn.example"
EXTERNAL = "https://unlisted.example"
START = SOURCE + "/public/lot-12"
FINAL = FILE + "/files/boq"
PIN = "93.184.216.34"
OTHER = "2606:2800:220:1:248:1893:25c8:1946"


def redirect(location, **extra):
    return dict(status=302, location=location, **extra)


def fixture(n):
    page = dict(id="portal", origin=SOURCE, path="/public/", addresses=[PIN])
    cdn = dict(id="documents", origin=FILE, path="/files/", addresses=[OTHER])
    rules = dict(source="ferry", revision="r1", agent="Tender/1 (ops@bids.example)",
                 grants=[page, cdn], limits=dict(read_ms=2000, total_ms=6000))
    ok = dict(chunks=[dict(data="BOQ")])
    trial = dict(policy=rules, url=START, dns={"bids.example": [PIN], "cdn.example": [OTHER]},
                 steps=[ok])
    urls = {
        1: "ftp://bids.example/public/lot-12",
        2: "https://synthetic-reader@bids.example/public/lot-12",
        3: "https://BiDs.Example/public/lot-12",
        4: "https://bids.example:443/public/lot-12",
        5: SOURCE + "/public-other/file",
        6: START + "a"*16,
        7: EXTERNAL + "/files/lot-12",
        26: FINAL,
    }
    if n in urls:
        trial["url"] = urls[n]
    if n == 6:
        rules["limits"]["url_bytes"] = 40
    elif n == 8:
        trial["dns"]["bids.example"] = ["127.0.0.1"]
    elif n == 9:
        trial["dns"]["bids.example"] = [OTHER]
    elif n in (10, 25):
        trial["steps"] = [redirect(EXTERNAL + ("/a" if n == 10 else "/files/boq")), ok]
    elif n == 11:
        trial["steps"] = [redirect(f"/public/{k}") for k in range(1, 5)] + [ok]
    elif n == 12:
        rules["grants"].append(dict(page, id="insecure", origin="http://bids.example"))
        trial["steps"] = [redirect("http://bids.example/public/details"), ok]
    elif n == 13:
        trial["steps"] = [dict(tls_error=True)]
    elif n == 14:
        ok["connect_ms"] = 5001
    elif n == 15:
        ok["chunks"] = [dict(data="B"), dict(ms=2001, data="OQ")]
    elif n == 16:
        ok["chunks"] = [dict(ms=1600, data="x") for _ in range(4)]
    elif n in (17, 20, 24):
        trial["steps"] = [redirect(FINAL, signed=n == 20), ok]
        if n == 17:
            trial["credential_origin"] = SOURCE
    elif n == 21:
        del trial["dns"]["bids.example"]
    elif n == 22:
        trial.update(signed=True, steps=[dict(status=403)])
    elif n == 23:
        trial["steps"] = [redirect("linked"), redirect(START), ok]
    panel = dict(trial=trial)
    if n == 19:
        panel["proxy"] = "http://proxy.example:8080"
    if n == 26:
        panel.update(previous=deepcopy(rules), queued=[dict(id="boq", grants=["portal", "documents"]),
                                                     dict(id="notice", grants=["portal"])])
        rules.update(revision="r2", grants=[page])
    return panel
