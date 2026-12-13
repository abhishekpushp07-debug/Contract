"""Independent facts, deliberate faults and fresh recognition of saved inputs."""
from copy import deepcopy
from hashlib import sha256
import json

from identity.model import encode
from pdftext.fixtures import pdf
from policy.model import require
from transfers.stream import _blocks

from .fixtures import fixture, scan
from .worker import reopen, replay, validate

P = "pages.0."
R = P+"regions.0."
W = R+"words.0."
G = W+"readings.0.glyphs.0."
EXPECTED = {
    1: {P+"pixels": [1200, 64], P+"ppi.0": 120.0},
    2: {P+"skew": 2, P+"raw": "BID SUBMISSION DATE", W+"box": [16, 16, 58, 32],
        W+"baseline": [16, 30, 57, 30], W+"source_baseline": [16, 31, 57, 32],
        W+"locator.box": [16, 17, 58, 34], R+"locator.box": [16, 17, 282, 42]},
    3: {P+"orientation": 180, R+"kind": "heading", R+"raw": "NOTICE"},
    4: {P+"marks.0.kind": "stamp", R+"words.1.warnings": ["uncertain_glyph", "stamp_overlap"],
        R+"raw": "CLOSE 3��11/2026", R+"status": "unconfirmed", "review_required": True},
    5: {R+"scripts": ["Devanagari"], P+"regions.1.scripts": ["Latin"],
        P+"raw": "निविदा जमा समय\nSCHEDULE A1 B2"},
    6: {R+"model": "hi", R+"raw": "निविदा जमा समय अंतिम दिनांक"},
    7: {R+"model": "en", R+"kind": "table", R+"raw": "PART A19 B24 X7"},
    8: {W+"raw": "३०", W+"normalized": "30"},
    9: {G+"certain": False, R+"raw": "�", G+"alternatives": [
        dict(text="५", score=0.549856), dict(text="६", score=0.584038)]},
    10: {R+"status": "disputed", W+"readings.0.raw": "15:00", W+"readings.1.raw": "18:00",
         R+"raw": "1�:00", "alerts": []},
    11: {P+"character_errors": dict(errors=1, characters=10, cer=0.1)},
    12: {"field_error": dict(errors=1, fields=5, rate=0.2),
         P+"regions.2.comparison": dict(label="EMD", match=False, reference="₹300")},
    13: {P+"text_area": [4, 4, 356, 60], P+"raw": "BID 12"},
    14: {R+"warnings": ["handwriting_overlap", "uncertain_glyph"], R+"status": "unconfirmed",
         "review_required": True, "alerts": []},
    15: {P+"pixel_limit": 40000000, P+"pixels": [8001, 5000], P+"status": "oversized", P+"decoded": False},
    16: {W+"readings.0.revision": "V1", W+"readings.1.revision": "V2",
         W+"readings.0.raw": "NOTICE", W+"readings.1.raw": "NOTICE"},
    17: {W+"raw": "राशि", W+"locator.box": [40, 60, 68, 76], W+"locator.page": 1},
    18: {R+"status": "unconfirmed", R+"raw": "30 Nov 0�:00", "alerts": [],
         R+"words.2.locator.box": [114, 16, 184, 32], R+"words.2.locator.page": 1},
    19: {R+"raw": "₹100,000", R+"amount": dict(grouped="₹1,00,000", rupees=100000, separator_repaired=True)},
    20: {R+"lookup": [dict(term="earnest_money_deposit", raw="धरोहर राशि", span=[0, 10]),
                      dict(term="earnest_money_deposit", raw="EMD", span=[11, 14])]},
    21: {P+"status": "failed", P+"contrast": 38, "retry_jobs.0.reason": "contrast_review",
         "retry_jobs.0.page": 1},
    22: {P+"status": "failed", P+"warnings": ["caller_reading", "empty_output"], P+"ink_present": True},
    23: {"page_count": 12, "retry_jobs.0.page": 4, "pages.3.status": "failed"},
    24: {W+"correction.prior": "05", W+"correction.corrected": "08", W+"readings.0.raw": "05",
         W+"correction.locator.box": [16, 16, 44, 32]},
    25: {W+"correction.corrected": "08:00", W+"readings.0.raw": "05:00"},
    26: {R+"locator.page": 4, R+"locator.box": [16, 16, 86, 32], R+"raw": "FIRST",
         P+"regions.1.locator.page": 4, P+"regions.1.locator.box": [16, 48, 100, 64],
         "pages.1.regions.0.locator.page": 5, "pages.1.regions.0.locator.box": [16, 16, 86, 32],
         "pages.1.regions.0.raw": "THIRD"},
}


def _at(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def _fault(n, output):
    page = output["pages"][0]
    if n == 15:
        page["decoded"] = True
        return P+"decoded"
    region = page["regions"][0]
    word = region["words"][0]
    if n == 1:
        page["ppi"][0] = 1200.0
        return P+"ppi.0"
    if n == 2:
        page["inverse"] = None
        word["locator"]["box"] = word["box"]
        return P+"inverse"
    if n == 3:
        page["orientation"] = 0
        return P+"orientation"
    if n == 4:
        region["raw"] = "CLOSE 30/11/2026 OK"
        return R+"raw"
    if n == 5:
        page["regions"] = [dict(region, raw=page["raw"])]
        return P+"regions"
    if n in (6, 7):
        region["model"] = "en" if n == 6 else "hi"
        return R+"model"
    if n == 8:
        word["raw"] = ""
        return W+"raw"
    if n == 9:
        word["readings"][0]["glyphs"][0].update(certain=True, alternatives=[], raw="5", score=1.0)
        return G+"alternatives"
    if n == 10:
        region.update(status="confirmed", raw=max(word["readings"], key=lambda r: r["score"])["raw"])
        return R+"raw"
    if n == 11:
        page["character_errors"]["cer"] = 0.0
        return P+"character_errors.cer"
    if n == 12:
        output["field_error"] = dict(character_accuracy=0.95)
        return "field_error"
    if n == 13:
        page["raw"] = "IIII BID 12 IIII"
        return P+"raw"
    if n == 14:
        region.update(status="final", raw="SUBMIT 15:00")
        return R+"raw"
    if n == 16:
        word["readings"] = [dict(raw="NOTICE")]
        return W+"readings"
    if n == 17:
        word["locator"] = dict(box=[0.11, 0.5, 0.19, 0.68])
        return W+"locator"
    if n == 18:
        output["alerts"].append(dict(definitive="30 Nov 05:00"))
        return "alerts"
    if n == 19:
        region["amount"].update(grouped="₹10,000", rupees=10000)
        return R+"amount.grouped"
    if n == 20:
        region["lookup"][1]["term"] = "unrelated_fee"
        return R+"lookup.1.term"
    if n == 21:
        page.update(status="complete", raw="", warnings=[])
        output["retry_jobs"] = []
        return P+"raw"
    if n == 22:
        page["status"] = "blank"
        return P+"status"
    if n == 23:
        output["retry_jobs"] = [dict(output["retry_jobs"][0], page=i) for i in range(1, 13)]
        return "retry_jobs"
    if n == 24:
        word["raw"] = word.pop("correction")["corrected"]
        return R+"words.0"
    if n == 25:
        rewritten = pdf([scan(["08:00"])[0]])
        output["original_sha256"] = sha256(rewritten).hexdigest()
        return "original_sha256"
    for p in output["pages"]:
        for r in p["regions"]:
            r["locator"] = dict(hash=output["original_sha256"])
    return R+"locator"


def prove(n):
    data = fixture(n)
    encoded = encode(data).encode()
    expected = deepcopy(EXPECTED[n])
    if n == 25:
        transfer = data["page_image"]["source"]["file"]["transfer"]
        chunks = transfer["steps"][-1]["response"]["chunks"]
        original = b"".join(b for _, b in _blocks(chunks))
        expected["original_sha256"] = sha256(original).hexdigest()
    output = replay(data)
    require(encode(data).encode() == encoded, "Changed original evidence")
    for path, fact in expected.items():
        require(encode(_at(output, path)) == encode(fact), "Wrong expected "+path)
    if n == 2:
        require(abs(output["pages"][0]["inverse"]["slope"]-0.03492) < 0.00001, "Missing inverse")
    if n == 5:
        require(len(output["pages"][0]["regions"]) == 2, "Wrong region count")
    if n == 18:
        alternatives = _at(output, R+"words.2.readings.0.glyphs.1.alternatives")
        require({"5", "8"} == {a["text"] for a in alternatives}, "Missing time alternatives")
    if n == 23:
        require(len(output["retry_jobs"]) == 1 and
                [p["page"] for p in output["pages"] if p["status"] != "transcribed"] == [4],
                "Retry outside failed page")
    if n == 24:
        require(_at(output, W+"locator") == _at(output, W+"correction.locator"), "Unlinked correction")
    if n == 25:
        require(original == b"".join(b for _, b in _blocks(chunks)), "Changed original bytes")
    if n in (17, 24, 26):
        for page in output["pages"]:
            for region in page["regions"]:
                target = region if n == 26 else region["words"][0]
                crop = reopen(data, target["locator"])
                require(sha256(crop).hexdigest() == target["locator"]["crop_sha256"], "Wrong source crop")
    wrong = deepcopy(output)
    path = _fault(n, wrong)
    try:
        validate(data, wrong)
    except ValueError as error:
        reason = str(error)
        require(reason == "Wrong report."+path, "Wrong mutation reason "+reason)
    else:
        raise AssertionError("Missing fault detection")
    saved = json.loads(encoded)
    require(encode(replay(saved)) == encode(output), "Different saved reading")
    return dict(case=f"P053.{n:02}", pocket=f"C053.{n-int(n>6):02}", fixture=saved,
                input_sha256=sha256(encoded).hexdigest(), expected=expected,
                decision=output, mutation_detected=reason, result="pass", replay="pass")
