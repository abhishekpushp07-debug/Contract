"""Fictional standard bidding documents and example local requests."""
from hashlib import sha256

from ingestion import replay
from ingestion.fixtures import example, joint
from pdftext.fixtures import pdf

from .index import extract_sections


def sample(*pages, **options):
    """Each list contains one string per physical line on one synthetic page."""
    body = pdf([dict(runs=[(40, 680-16*i, text) for i, text in enumerate(lines)]) for lines in pages])
    file, = joint([("SBD", "sbd", body, "SBD.pdf", None)])
    source = example(file, readers=("pdf", "review"))
    source["manifest"]["terminal"] = [
        dict(job_id=job["job_id"], outcome="done", at="2026-04-07T12:30:00Z",
             citation="Synthetic clearance for the example page")
        for job in replay(source)["jobs"] if job["reader"] == "review"]
    return dict(source=source, hash=sha256(body).hexdigest(), **options)


def fixture(n):
    if type(n) is not int or not 1 <= n <= 26:
        raise ValueError("Unknown clause example")
    lines = {
        1: ["3 Eligibility", "3.2 Capacity", "3.2(a) Plant and equipment."],
        2: ["4.9 Vehicles.", "4.10 Machinery."],
        3: ["5 Submissions", "5(a) Documents", "5(a)(ii) Include the affidavit."],
        4: ["1.4 ‘similar works’ means stone paving.", "7 List similar works."],
        5: ["6 Submit designs as per Schedule IV.", "Schedule VI: Wages.", "Schedule IV: Plans."],
        6: ["9 See Annexure C.", "Annexure A: Cover.", "Annexure C: Format."],
        7: ["8 two roads in previous 5 years."],
        8: ["4 average turnover ₹2 cr in 3 FY."],
        9: ["8 EMD payable by NEFT.", "9 Document fee payable by RTGS."],
        10: ["4 MSME bid security exemption conditional on valid certificate as proof."],
        11: ["3 lead JV partner ≥51%."],
        12: ["7 continuous work for six months."],
        13: ["2 annual value USD 20000."],
        14: ["8 bid validity from opening 90 days."],
        15: ["4 one work at 80% OR two at 50%."],
        16: ["7 Firms may inspect the site.", "8 Firms shall sign the register."],
        17: ["2 subcontract experience shall not count."],
        18: ["6 All completed works are eligible, except maintenance contracts."],
        21: ["2 Minimum turnover ₹2 cr.", "3 Minimum turnover ₹3 cr."],
    }
    if n in lines:
        return sample(lines[n])
    if n == 19:
        return sample(["9 Paving is eligible subject to a signed completion certificate."], excerpt_limit=27)
    if n == 20:
        return sample(["9 Paving is eligible subject to"], [], ["10 Include photographs."])
    if n == 22:
        document = sample(["4 Review net-worth calculations."])
        prior = extract_sections(dict(document, parser="V4"))
        return dict(document, previous=prior)
    if n == 23:
        return sample(["3 State net-worth in rupees."], queries=[
            dict(mode="raw", text="net-worth"), dict(mode="normalized", text="net worth")])
    if n == 24:
        return sample(*[[f"Front matter leaf {i}."] for i in range(1, 44)], ["12 Submit the detailed plan."])
    if n == 25:
        document = sample(["5 The lead JV partner shall hold at least 60%."])
        section_id = extract_sections(document)["sections"][0]["id"]
        change = dict(previous="JV partner", corrected="lead JV partner", reviewer="reviewer-7",
                      reason="The share applies to the lead member.", at="2026-04-07T12:50:00Z")
        return dict(document, annotations=[dict(section_id=section_id, reading="JV partner",
                                               corrections=[change])])
    return sample(["3 Submit work completion evidence."], estimates=dict(turnover="₹4 cr"))
