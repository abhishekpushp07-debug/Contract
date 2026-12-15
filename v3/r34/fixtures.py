"""R34 Synthetic tender documents, tables and workbooks; every value here is invented for offline tests."""
from ocr.fixtures import scan  # reuse the bundled scan painter for an unreadable page
from tables.fixtures import grid, request as table_request
from workbook.fixtures import num, package, row, sheet
from v3.r34.source import read, read_pages

SYNTHETIC = True
NOTICE = "SYN-R34/2026/0001"   # synthetic replica reference, not an observed notice

# ---------------------------------------------------------------- group 1: experience

TITLE = "Strengthening of bituminous road, Lot 1 (synthetic)"


def experience_doc(extra_exclusion=None, republished="10.05.2026"):
    """R34.01-05 Notice dates plus a similar-work definition and a two-path experience clause."""
    excluded = "maintenance contracts" + (f" and {extra_exclusion}" if extra_exclusion else "")
    return read([
        f"1 Notice {NOTICE} (synthetic replica)",
        "1.1 NIT originally published on 10.04.2026.",
        f"1.2 NIT republished on {republished}.",
        "2 Qualification",
        "2.1 ‘similar work’ means construction of bituminous roads,",
        f"excluding {excluded}.",
        "2.2 The bidder shall have completed, in the 7 years",
        "before the date of original publication of the NIT,",
        "either one similar work of value not less than",
        "₹80 lakh or two similar works each of value not",
        "less than ₹50 lakh.",
    ], name="NIT")


def work(wid, value, status="completed", completed_on="2024-06-30", kind="bituminous road"):
    """R34 Synthetic past-work record used only by rule-fidelity probes."""
    return {"id": wid, "type": kind, "value": value, "status": status,
            "completed_on": completed_on if status == "completed" else None, "synthetic": True}

# ---------------------------------------------------------------- group 2: turnover


def turnover_doc(estimate=False, scale="crore", reference="30.11.2025"):
    """R34.06-10 Average and each-year turnover clauses, a reference date and a proof clause."""
    # estimate=True puts a plain ₹12 crore estimate first; "governed" phrases it with "not less than" as well.
    opening = {True: "3.1 For this work estimated at ₹12 crore, the average",
               "governed": "3.1 For works of not less than ₹12 crore, the average"}
    first = ([opening[estimate],
              "annual turnover of the bidder in the last three",
              f"completed financial years shall be at least ₹2 {scale}."] if estimate else
             ["3.1 Average annual turnover of the bidder in the last",
              "three completed financial years shall be at least",
              f"₹2 {scale}."])
    return read(["3 Financial capacity (synthetic)", *first,
                 "3.2 Financial years are counted back from the",
                 f"reference date {reference}.",
                 "3.3 Turnover shall be certified by a Chartered",
                 "Accountant in Form T-1.",
                 "3.4 For lot 2, annual turnover in each of the last",
                 "three completed financial years shall be at least",
                 "₹2 crore.",
                 "3.5 A self-declaration on blacklisting shall be submitted."], name="SBD")


def figures(*values, years=("2022-23", "2023-24", "2024-25")):
    """R34 Synthetic yearly turnover sample keyed by financial year label."""
    return dict(zip(years, values))

# ---------------------------------------------------------------- group 3: other conditions


def conditions_doc(waiver_evidence=True, pre_bid="shall"):
    """R34.11-15 Licence, EMD waiver, equipment, staff, joint venture, meetings and certificates."""
    waiver = (["4.2 EMD of ₹4 lakh shall be paid. MSE bidders are",
               "exempt from EMD on submission of a valid Udyam",
               "registration certificate."] if waiver_evidence else
              ["4.2 EMD of ₹4 lakh shall be paid. MSE bidders are",
               "exempt from EMD."])
    return read(["4 Other conditions (synthetic)",
                 "4.1 The bidder shall hold a Class I contractor",
                 "registration issued by the Government of Bihar.",
                 *waiver,
                 "4.3 The bidder shall own or lease one hot mix plant.",
                 "4.4 The bidder shall deploy one site engineer and one",
                 "quality engineer.",
                 "4.5 The lead partner of a joint venture shall hold at",
                 "least 51% share and the joint venture together shall",
                 "meet the full turnover requirement.",
                 f"4.6 Bidders {pre_bid} attend the pre-bid meeting.",
                 "4.7 Bidders shall submit a site inspection certificate.",
                 "4.8 Bidders may attend the briefing at the site office."], name="SBD")

# ---------------------------------------------------------------- group 4: rule structure


def structure_doc(site="shall", annexure=True):
    """R34.16-20 Site visit, licence tree, common experience clause and an annexure-defined work list."""
    pages = [["5 Site, licences and references (synthetic)",
              f"5.1 Bidders {site} visit the site before bidding.",
              "5.2 Bidders shall submit the inspection certificate",
              "signed by the engineer.",
              "5.3 The bidder shall hold a Class I civil licence or",
              "a Class I electrical licence, and GST registration.",
              "5.4 Experience for all lots: two similar works each",
              "of value not less than ₹40 lakh.",
              "5.5 Similar works shall be of the types listed in Annexure B.",
              "5.6 Works counted under clause 5.5 shall be completed works.",
              "5.7 Average annual turnover shall be at least ₹2 crore."]]
    if annexure:
        pages.append(["Annexure B: Acceptable work", "Rigid and flexible pavement works."])
    return read(*pages, name="SBD")


def corrigendum_doc(scope="all lots"):
    """R34.18 Revision 1 replaces the experience clause, for all lots or for one lot only."""
    return read(["1 Corrigendum 1 (synthetic)",
                 f"1.1 Clause 5.4 is replaced for {scope} by: two similar",
                 "works each of value not less than ₹60 lakh."], name="Corrigendum-1")


def nit_doc(turnover="₹2 crore"):
    """R34.20 The notice repeats the turnover and experience thresholds of the bidding document."""
    return read([f"1 Notice {NOTICE} (synthetic replica)",
                 f"1.4 Average annual turnover shall be at least {turnover}.",
                 "1.5 Experience: two similar works each of value not",
                 "less than ₹40 lakh."], name="NIT")

# ---------------------------------------------------------------- group 5: contractor display

def qualification_table():
    """R34.22 One-page qualification summary drawn as a real PDF table."""
    return table_request([grid([["Sl No", "Particulars", "Amount"],
                                ["1", "Average annual turnover", "₹2 crore"],
                                ["2", "Value of each similar work", "₹50 lakh"]])])


def _inline(ref, text):
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


def qualification_book(turnover="2.00"):
    """R34.22 Two sheets share the cell address C4 but hold different criteria."""
    first = sheet(row(4, _inline("B4", "Average annual turnover (Rs crore)") + num("C4", turnover)))
    second = sheet(row(4, _inline("B4", "Value of each similar work (Rs lakh)") + num("C4", "50.00")))
    return package([("Turnover", "visible", first), ("Experience", "visible", second)])


def invitation_doc():
    """R34.23 Synthetic replica of a society's invitation; not an observed notice."""
    return read(["1 Invitation for proposals (synthetic replica, BRLPS)",
                 "1.1 Date of issue: 02.03.2026.",
                 "2 Eligibility",
                 "2.4 Trusts and societies are not eligible to bid.",
                 "2.5 Average annual turnover shall be at least ₹50 lakh."], name="BRLPS-invitation")


def clarification_doc(printed="20.03.2026"):
    return read(["1 Clarification 2 (synthetic replica, BRLPS)",
                 f"1.1 Date of order: {printed}.",
                 "1.2 Clause 2.4 is revised: registered trusts and",
                 "societies are eligible to bid."], name="BRLPS-clarification-2")


CLARIFICATION_RECORD = {"document": "BRLPS-clarification-2", "date": "2026-03-20", "synthetic": True}


def scanned_doc():
    """R34.24 Clause 7.2 runs onto a scanned page, so its full text cannot be read."""
    image, _ = scan(["LAST 3 YEARS"], width=480)
    return read_pages([dict(runs=[(40, 680, "7 Other conditions (synthetic)"),
                                  (40, 664, "7.1 Bidders shall submit a bank solvency"),
                                  (40, 648, "certificate."),
                                  (40, 632, "7.2 Bidders shall submit income tax returns")]),
                       dict(image=image["image"], runs=[(40, 40, "Scanned page (synthetic)")])], name="SBD-scan")
