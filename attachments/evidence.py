"""Join an independent issuer checklist to the exact current lot packs."""
from datetime import timedelta
from hashlib import sha256
import re

from audit import baseline
from budget.model import code, digest, number
from lots.model import amount, bounded, plain
from manifest import discover
from packs import build
from policy.model import fields, require
from validators.metadata import utc


def locator(url):
    """Fingerprint an exact printed URL without adding a clickable target."""
    return sha256(url.encode()).hexdigest()


def clause_locator(source_sha256, page, line, clause):
    """For a public notice that names a file without giving any URL."""
    return digest([source_sha256, page, line, clause])


def _locator(document, sources):
    if document["url"]:
        return locator(document["url"])
    ref, = document["references"]
    point = ref["evidence"]
    return clause_locator(sources[point["source_id"]]["sha256"], point["page"],
                          point["line"], point["clause"])


def _check_reference(ref, header, packs):
    fields(ref, "origin citation identity tender_id as_of lots family authority_notices "
           "opened_at closes_at value_inr files")
    require(ref["identity"] == header["identity"] and ref["tender_id"] == header["scope"]["tender_id"]
            and ref["as_of"] == header["delivery_at"] and not header["historical"],
            "Wrong tender, tenant or snapshot")
    require(sorted(bounded(ref["lots"], "lots", 8)) == sorted(p["lot"] for p in packs),
            "Checklist and requested lots differ")
    code(ref["family"])
    plain(ref["citation"])
    now = utc(ref["as_of"])
    opened = utc(ref["opened_at"])
    require(opened <= now, "Future opening")
    if ref["closes_at"] is not None:
        require(utc(ref["closes_at"]) >= opened, "Closing before opening")
    if ref["value_inr"] is not None:
        amount(ref["value_inr"])
    if ref["authority_notices"] is not None:
        number(ref["authority_notices"], 10**9)
    expected, ids = {}, set()
    for item in bounded(ref["files"], "official files", 256):
        fields(item, "id lot locator role clause access mandatory version",
               "replacement_visible_at replacement_label")
        ident = code(item["id"])
        key = item["lot"], item["locator"]
        require(re.fullmatch("[a-f0-9]{64}", item["locator"]) and item["lot"] in ref["lots"]
                and key not in expected and ident not in ids, "Invalid or duplicate reference")
        require(item["access"] in ("public", "office", "restricted", "unknown")
                and type(item["mandatory"]) is bool, "Invalid checklist status")
        plain(item["clause"], 512)
        if item["role"] is not None:
            require(re.fullmatch("[a-z][a-z0-9_]{0,63}", item["role"]), "Unsupported role")
        if item["version"] is not None:
            plain(item["version"], 128)
        require(("replacement_visible_at" in item) == ("replacement_label" in item),
                "Incomplete replacement")
        if "replacement_visible_at" in item:
            require(item["version"] and item["version"] in plain(item["replacement_label"]).split()
                    and utc(item["replacement_visible_at"]) <= now,
                    "Unsupported replacement")
        ids.add(ident)
        expected[key] = item
    require(expected, "No independent checklist")
    return expected


def _compare(ref, expected, observed, collector):
    # Both populations describe references in public lists. Access to the
    # file itself (office, link, copy) is evaluated separately.
    tender = ref["tender_id"]
    day = (utc(ref["as_of"]) + timedelta(hours=5, minutes=30)).date().isoformat()

    def files(index):
        return [dict(invitation=tender, lot=lot, id=key, kind="reference", status="public")
                for lot, key in index]

    window = dict(source=ref["identity"]["source_key"], stratum=ref["family"],
                  label=tender, start=day, end=day,
                  reference=dict(origin=ref["origin"], citation=ref["citation"],
                                 invitations=[dict(id=tender, lots=ref["lots"])], files=files(expected)),
                  collector=dict(citation=collector, invitations=[tender], files=files(observed)))
    result = baseline(dict(documents=[window]))["windows"][0]["files"]
    return {name: [(row["lot"], row["id"]) for row in result[name]]
            for name in ("matched", "missing", "collector_only")}


def reconcile(sample):
    """Recompute the collector side. Never accept a supplied result or aggregate."""
    fields(sample, "reference pack collector")
    collector = sample["collector"]
    fields(collector, "citation complete_badge failures")
    plain(collector["citation"])
    require(collector["complete_badge"] is None or type(collector["complete_badge"]) is bool,
            "Invalid badge")
    pack = build(sample["pack"])
    header = pack["header"]
    ref = sample["reference"]
    expected = _check_reference(ref, header, pack["packs"])
    pub, = [p for p in sample["pack"]["publications"] if p["sha256"] == header["sha256"]]
    catalogue = discover(pub["manifest"])
    docs = {d["document_id"]: d for d in catalogue["documents"]}
    observations = [o for t in pub["timelines"] for o in t["observations"]]
    observed = {}
    for lot in pack["packs"]:
        require(lot["lot_state"] != "withdrawn", "Withdrawn lot")
        for row in lot["current"]:
            doc = docs[row["document_id"]]
            key = lot["lot"], _locator(doc, catalogue["sources"])
            require(key not in observed and doc["revision_id"] == row["revision_id"],
                    "Ambiguous file binding")
            limit = None
            if row["evidence"]:
                evidence = row["evidence"]
                source, = [o["source"] for o in observations
                           if o["review_sha256"] == evidence["review_sha256"]
                           and o["source"]["transfer"]["grant"]["binding"] == evidence["binding"]
                           and o["source"]["id"] == evidence["ref"]]
                require(source["digest"] == doc["last_attempt"]["sha256"], "Detached transfer")
                limit = source["transfer"]["max_bytes"]
            observed[key] = dict(row=row, doc=doc, limit=limit, pack_id=lot["pack_id"])
    comparison = _compare(ref, expected, observed, collector["citation"])
    # Only an unambiguous surplus occurrence is evidence of assignment to
    # a sibling lot. Never give it retrieval or version credit here.
    siblings = {}
    for key in comparison["missing"]:
        choices = [k for k in comparison["collector_only"] if k[1] == key[1]]
        if len(choices) == 1 and sum(k[1] == key[1] for k in comparison["missing"]) == 1:
            siblings[key] = observed[choices[0]]["row"]
    failures = {}
    missing = {expected[k]["id"] for k in comparison["missing"]}
    for failure in bounded(collector["failures"], "decoder failures", 256):
        fields(failure, "id decoder owner citation")
        require(failure["id"] in missing and failure["id"] not in failures,
                "Failure does not explain a unique discovery miss")
        code(failure["decoder"])
        code(failure["owner"])
        plain(failure["citation"])
        failures[failure["id"]] = failure
    matches = {key: observed[key] for key in comparison["matched"]}
    extras = [dict(lot=k[0], locator=k[1], document_id=observed[k]["row"]["document_id"])
              for k in comparison["collector_only"]]
    return pack, catalogue["sources"], expected, matches, siblings, extras, failures
