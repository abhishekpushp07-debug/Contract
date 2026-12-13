"""Synthetic, local publisher registers and product exports for reproducible examples."""
from copy import deepcopy
from hashlib import sha256

from sampling import draw, freeze, open_holdout
from sampling.design import digest
from sampling.examples import design, source


def reference(d, counts, *, holdout=False):
    seed = 17
    frame = freeze(d, seed)
    manifest = draw(frame, seed)
    units = manifest["selected_ids"]
    truth = dict(seed=seed, frame=frame, unit="tender", origin="official_register", registers=[])
    if holdout:
        pin = manifest["holdout"]["sha256"]
        units = open_holdout(frame, seed, pin)
        truth["holdout"] = dict(commitment=pin, opened_at="2026-08-02T07:00:00Z", custodian="review-board")
    sources = {s["id"]: s for s in d["directory"]["sources"]}
    offset = 0
    for j, (uid, count) in enumerate(zip(units, counts, strict=True)):
        sid, day = uid.split("@")
        publisher = sources[sid]
        notices = []
        for i in range(1, count+1):
            code = "T" + str(i + offset)
            identity = dict(unit=uid, office=publisher["buyers"][0], year="2025-26", round="first", id=code)
            notices.append(dict(identity=identity, proof="listing", citation="page-" + code,
                                issued_at=day + "T03:00:00Z", title="Canal repair " + code,
                                lots=[], status="eligible"))
        offset += count
        truth["registers"].append(dict(unit=uid, frame_sha256=frame["frame_sha256"], route=publisher["route"],
                                       reference="official-" + str(j), saved_at="2026-08-01T06:00:00Z",
                                       reviewer="reader7", complete=True, confirmed_count=count, notices=notices))
    return truth


def appearance(identity, via="direct"):
    return dict(identity=deepcopy(identity), via=via, citation="product-" + via, judgment="notice")


def export(truth, recovered, *, false=0):
    rows = []
    for register, count in zip(truth["registers"], recovered, strict=True):
        register["sha256"] = digest({k: v for k, v in register.items() if k != "sha256"})
        rows.extend(appearance(r["identity"]) for r in register["notices"][:count])
    first = truth["registers"][0]["unit"]
    publisher = next(s for s in truth["frame"]["design"]["directory"]["sources"]
                     if s["id"] == first.split("@")[0])
    for i in range(false):
        obj = dict(unit=first, office=publisher["buyers"][0], year="2025-26", round="first", id=f"news-{i+1}")
        rows.append(dict(appearance(obj), judgment="news", reviewer="reader8", citation=f"news-proof-{i+1}"))
    return dict(tenant=truth["frame"]["design"]["directory"]["tenant"], corpus_sha256=digest(truth),
                version="v2", as_of="2026-08-03T08:00:00Z", reference="export2", complete=True, rows=rows)


def fixture(n):
    total, recovered = {2: (14, 7), 4: (2, 1), 6: (2, 0), 8: (0, 0), 9: (1, 0),
                        11: (10, 8), 12: (18, 18), 13: (15, 12), 14: (31, 21),
                        21: (3, 2), 22: (40, 34), 24: (1, 0)}.get(n, (1, 1))
    d = design(source())
    totals, hits = [total], [recovered]
    if n == 4:
        d["directory"]["sources"][0]["buyers"] = ["North", "South"]
    elif n == 5:
        d = design(source("A"), source("B", family="Issuer"))
        for s in d["directory"]["sources"]:
            s["buyers"] = ["Water"]
            s["route"] = s["route"].lower()
        totals, hits = [1, 1], [0, 1]
    elif n == 15:
        d = design(source(), days=4, sample=4)
        totals, hits = [3] * 4, [2] * 4
    elif n == 16:
        d = design(source("a"), source("b"), days=2)
        d["allocation"][1]["ordinary"]["sample"] = 2
        totals, hits = [1, 1, 1], [1, 0, 0]
    elif n == 17:
        d = design(source("a", state="A"), source("b", state="B"))
        totals, hits = [5, 1], [4, 1]
    elif n == 18:
        d = design(source(level="rural"), days=2, sample=2)
        totals, hits = [1, 1], [1, 1]
    elif n == 20:
        d = design(source("city", level="municipal"), source("state"))
        totals, hits = [7, 20], [4, 18]
    elif n == 25:
        d = design(source(), days=2, sample=2, reserve=1)
        totals, hits = [3], [1]
    elif n == 26:
        d = design(*(source("board" + str(i)) for i in range(1, 7)), days=31)
        d["window"] = dict(start="2026-06-30T18:30:00Z", end="2026-07-31T18:30:00Z", holidays=[])
        totals, hits = [2] * 6, [2, 2, 1, 2, 1, 1]

    truth = reference(d, totals, holdout=n == 25)
    first = truth["registers"][0]
    rows = first["notices"]
    if n == 1:
        rows[0]["lots"] = ["lot1", "lot2", "lot3", "lot4"]
    elif n == 3:
        signed = dict(signed_sha256=sha256(b"Fictional signed notice NIT-04").hexdigest(),
                      reviewer="reader9", checked_at="2026-08-01T08:00:00Z")
        rows[0].update(proof="signed_notice", citation="NIT-04-signed", signature=signed)
        rows[0]["identity"]["id"] = "NIT-04"
    elif n == 4:
        for row, office in zip(rows, ("North", "South")):
            row["identity"].update(id="NIT 7", office=office)
    elif n == 5:
        left = rows[0]["identity"]
        right = truth["registers"][1]["notices"][0]["identity"]
        left["id"], right["id"] = "X", "Y"
        truth["links"] = [dict(primary=deepcopy(left), alternate=deepcopy(right), reviewer="link-reader",
                               citation="issuer-cites-X", decision="link")]
    elif n == 6:
        for row, title in zip(rows, ("Canal repair north", "Canal repairs north")):
            row.update(title=title, closing_at=None)
    elif n == 9:
        rows[0]["identity"]["id"] = "T6"
    elif n == 10:
        rows[0]["identity"]["id"] = "T9"
        rows[0].update(status="ambiguous", reason="private-or-open")
    elif n == 14:
        for row in rows[27:30]:
            row.update(status="ambiguous", reason="review")
        rows[30].update(status="excluded", reason="private")
    elif n == 19:
        truth["omissions"] = [dict(source="town", level="municipal", state="Bihar", citation="directory-errata")]
    elif n == 23:
        truth["exclusions"] = [dict(unit=first["unit"], resource="document", reason="paywall",
                                    citation="access-review")]
    elif n == 24:
        rows[0]["closing_at"] = "2026-01-25T04:00:00Z"
    elif n == 26:
        for register in truth["registers"]:
            for row in register["notices"]:
                row["identity"]["year"] = "2026-27"

    observed = export(truth, hits, false={8: 1, 12: 2}.get(n, 0))
    if n == 6:
        candidate = appearance(dict(rows[0]["identity"], id="unknown-7"))
        candidate.update(judgment="uncertain", reviewer="reader8", title="Canal repair north",
                         closing_at=None, candidates=[deepcopy(row["identity"]) for row in rows])
        observed["rows"].append(candidate)
    elif n == 7:
        observed["rows"] = [appearance(rows[0]["identity"], via=f"mirror{i}") for i in range(1, 4)]
    elif n == 21:
        observed["traces"] = [dict(identity=deepcopy(rows[2]["identity"]), reference="trace6",
                                   completed=["acquisition", "parsing"], failed="classification")]
    elif n == 22:
        observed["previous"] = dict(export(truth, [31]), version="v1", reference="export1",
                                    as_of="2026-08-03T07:00:00Z")
    elif n == 24:
        observed["traces"] = [dict(identity=deepcopy(rows[0]["identity"]), reference="trace9",
                                   completed=["acquisition"], failed="parsing", reproduced="trace10")]
    elif n == 25:
        development = draw(truth["frame"], truth["seed"])["selected_ids"][0]
        prior = dict(rows[0]["identity"], unit=development, id="prior1")
        observed["blind"] = dict(locked_at="2026-08-01T09:00:00Z", used_to_tune=False,
                                 training_complete=True, prior_identities=[prior], reference="training-log")
    return dict(truth=truth, observed=observed)
