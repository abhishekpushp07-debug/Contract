"""B02.16: an award naming works, goods or services adds no invitation in any category."""
from collections import Counter
import unittest

from _b02_4_support import admitted, arm, check_tripwire, dump, item
from live.classify import classify


def setUpModule():
    arm(unittest.addModuleCleanup)


INVITATIONS = {
    "works": item("NIT for construction of CC road from Ward 4 to Ward 9", notice_type="Tender",
                  reference="RWD3/NIT-11/2026-27"),
    "goods": item("Tender for supply of 40 desktop computers", notice_type="Tender",
                  reference="RWD3/NIT-12/2026-27"),
    "services": item("Tender for providing housekeeping services at Community Health Centre",
                     notice_type="Tender", reference="RWD3/NIT-13/2026-27"),
}
AWARDS = {
    "works": item("Letter of Acceptance for construction of CC road from Ward 4 to Ward 9",
                  notice_type="Award of Contract", reference="RWD3/NIT-11/2026-27"),
    "goods": item("Tender result: supply of 40 desktop computers", notice_type="Tender Result",
                  reference="RWD3/NIT-12/2026-27"),
    "services": item("Work order issued for providing housekeeping services at Community Health "
                     "Centre", notice_type="Work Order", reference="RWD3/NIT-13/2026-27"),
}
_AWARD = dict(kind="award", submission="conflict_review", parent=None, reasons=["submission_unstated"])
EXPECTED = {
    "works": dict(_AWARD, category="works", evidence=[
        "notice_type:award:award of contract", "title:award:letter of acceptance",
        "veto_district_result", "veto_state_lifecycle"]),
    "goods": dict(_AWARD, category="goods", evidence=[
        "notice_type:award:tender result", "title:award:tender result",
        "veto_district_result", "veto_state_lifecycle"]),
    "services": dict(_AWARD, category="services", evidence=[
        "notice_type:award:work order", "title:award:work order"]),
}

# Award and result wording that an earlier build let through as an invitation.
MISSED = {
    "Contract generated": "award", "GeM contract generated": "award",
    "PO issued to vendor": "award", "Order placed on M/s ABC for supply of pipes": "award",
    "Work Allotted to M/s X": "award", "Allotment letter": "award",
    "Contract Agreement signed with M/s X": "award", "Agreement executed": "award",
    "Tender Finalisation": "award", "Tender Finalization": "award",
    "Rate contract for supply of cement concluded": "award",
    "Technical bid opened": "prequalification_result", "Tender Decision": "award",
    "आदेश जारी": "award", "अनुबंध प्रदान": "award",
}
# Invitation wording beside award, sale or result wording.
CUE_CONFLICTS = (
    "Tender for award of work of road construction",
    "Result of tender for supply of 40 desktop computers",
    "e-Tender for sale of scrap by e-auction",
    "Bids invited from short-listed firms for construction of ROB at Km 12",
)

# Round-two review: invitation wording followed by a status the cue lists missed.
STATUS_SUFFIXES = (
    "Tender for Road - Opened", "Tender for Road - Negotiation", "Tender for Road - Handover",
    "Tender for Road - Work started", "Tender for Road - Agreement", "Tender for Road (Selection)",
    "Tender for Road | Retendered", "Tender for Road: Evaluation report", "NIT 12 - Re-tender (2nd call)",
    "NIT 12 - Re-NIT", "Tender for Road - बंद", "Tender for Road - VII",  # No serial word.
    "EOI for empanelment of architects - Negotiation",
)
# Separated parts that are neutral: subjects, places, numbers, lots and invitations.
NEUTRAL_SUFFIXES = (
    "Tender - Construction of Road", "Tender for construction of road - Ward 4",
    "NIT for construction of road (Ward 4, Village Rampur)", "NIT for construction of road - 2nd call",
    "NIT No. 12/2026-27 dated 01.06.2026 - Construction of CC road",
    "NIT for construction of road | Lot 2", "निविदा आमंत्रण - सड़क निर्माण",
    "NIT No. 7: Tender for supply of 40 desktop computers",
    "Tender for supply of CCTV closed circuit cameras", "NIT for construction of closed drain at Ward 4",
)
# Status words with no separator at all.
STATUS_WORDS = {
    "cue_conflict": (
        "NIT 12 Karyadesh", "NIT 12 W.O. issued", "NIT 12 W/O issued", "NIT 12 Workorder",
        "NIT 12 L.O.A.", "NIT 12 Letter of Allotment", "NIT 5 वर्क ऑर्डर", "NIT 5 वर्कऑर्डर जारी",
        "NIT 5 अवार्ड", "NIT 5 एवार्ड", "NIT 5 कार्य सौंपा", "NIT 5 निविदा स्वीकृत", "NIT 5 ठेका दिया गया",
        "NIT 12 contract given to M/s X", "NIT 12 work given to M/s X", "NIT 12 agency selected",
        "NIT 12 agency finalised", "NIT 12 firm appointed", "NIT 12 winner declared",
        "NIT 12 lowest bidder is M/s X", "NIT 12 L1 declared", "Tender for Road A\u200bwarded",
        "Tender for Road Award\u00a0ed", "Tender for Road WO No. 5", "NIT 5 Road kary adesh issued",
        "NIT 5 Road kary-adesh", "NIT 5 Road karya adesh", "NIT 5 सड़क अनुबंध", "NIT 5 सड़क अनुबंध हुआ",
        "NIT 5 सड़क आवंटन पत्र", "Tender for Road - अनुबंध", "Tender for Road shortlisting",
        "Tender for Road empanelment list"),
    "cancellation": (
        "NIT 5 खारिज", "NIT 5 निविदा वापस", "NIT 5 निविदा समाप्त", "NIT 5 रद", "NIT 5 रद्द",
        "NIT 5 withdrawal", "NIT 5 withdrawn", "NIT 5 cancled", "NIT 5 canceled", "NIT 5 cancelled",
        "NIT 5 terminated", "NIT 5 rejected", "NIT 5 void", "NIT 5 revoked", "NIT 5 stayed",
        "NIT 5 closed", "NIT 5 expired", "NIT 5 scrapped", "NIT 5 dropped", "NIT 5 inactive",
        "NIT 5 archived", "NIT 5 Can\u200fcelled"),
}
# A status word after the invitation with no separator: any -ed or -en word that does
# not name the subject, and a few status phrases.
STATUS_PARTICIPLES = (
    "Tender for Road no longer valid", "Tender for Road not proceeded", "Tender for Road aborted",
    "Tender for Road discontinued", "Tender for Road suspended", "Tender for Road put on hold",
    "NIT for construction of road not to be proceeded with", "Tender for Road won by M/s X",
    "NIT 5 road work completed", "Tender for Road taken up", "Tender for Road retendered",
    "Tender for supply of cement finalized", "EOI for empanelment of architects deferred",
    "Tender for supply of selected brands of cement", "Tender for Road sus\u00adpended",
    # Status phrases and participles count anywhere, also before the cue; so does a
    # re-tender after the first cue.
    "Not proceeded: NIT for construction of road", "NIT 5 deferred - Tender No. 7 for construction of road",
    "Suspended - Tender for Road", "Deferred: NIT for construction of road", "Tender for Road re-tender",
    "Tender for Road retender", "Tender for Road Re-NIT",
)
# Words ending -ed or -en that name the subject keep an invitation open.
SUBJECT_PARTICIPLES = (
    "NIT for supply of galvanised iron pipes and insulated cables",
    "NIT for supply of selected items of medicines", "Tender for construction of kitchen shed at Ward 4",
    "Tender for supply and installation of LED street lights",
    "NIT for purchase of air-conditioned buses", "Tender for mechanised cleaning of elevated water tanks",
    "Tender for supply of printed forms dated 01.06.2026",
    "NIT for supply of prefabricated wooden furniture to children's park",
    "Abridged NIT for construction of road",  # Words before the cue are not read as a status.
)
# Weaker invitation wording opens a notice only beside a work-type subject.
RECALL = (
    "Applications invited for construction of community hall", "Quotation for supply of stationery",
    "Tender No. 5: Construction of CC road", "Tender ID 2026_RWD3_12345_1: Repair of school building",
    "Re-tender for construction of culvert", "Re-Tender Repair of Panchayat Bhawan",
    "आमंत्रण निविदा - सड़क निर्माण", "ई-टेंडर सड़क निर्माण", "टेंडर सूचना - भवन मरम्मत", "टेंडर सड़क निर्माण",
    "ईटेंडर सड़क निर्माण",
    # Serials, deadlines, years, calls and a trailing issuer are neutral parts.
    "Tender notice for annual maintenance of lifts (Phase II)", "Tender for construction of road - Phase 2",
    "NIT for construction of road | Example Municipal Corporation",
    "Tender for repair of school building | Example Division No. 2",
    "Tenders are invited for supply of uniforms - Last Date 20.01.2027",
    "Tenders are invited for supply of uniforms - Last Date: 20.01.2027 3 PM",
    "Tender for supply of medicines (2026-27)", "Tender for painting works [Ward 5] (Second Call)",
    "Tender for painting works (2nd Call)", "Tender for painting works (Re-call)",
    "Tender for construction of road - Package 3", "Tender for construction of road - Part 2",
)
NO_SUBJECT = ("Tender No. 5", "Re-tender (2nd call)", "Quotation for M/s ABC", "टेंडर",
              # A cue with numbers and at most two words that name no known subject.
              "NIT 5 Road open", "NIT-12/2026-27", "Notice Inviting Tender", "Short Tender Notice",
              "निविदा सूचना", "NIT 5 सड़क खुला", "NIT No. 7 Road panel", "EOI No. 5/2026",
              "NIT No. 7 of 2026-27 Road panel", "NIT 5 in Road panel")
# Status words in any position.
STATUS_TOKENS = (
    "NIT 5 सम्पन्न", "NIT 5 संपन्न", "NIT 5 बंद", "NIT 5 समाप्त", "NIT 5 आवंटित", "NIT 5 पूर्ण",
    "NIT 5 ठेकेदार चयनित", "NIT 5 सड़क निर्माण अंतिम सूची",
    "NIT 5 सड़क निर्माण मूल्यांकन", "NIT 5 outcome", "NIT 5 lowest", "NIT 5 finalisation",
    "NIT 5 finalization", "Tender for Road evaluation report", "Tender for Road under evaluation",
    "Tender for Road under process", "Tender for Road in progress", "Tender for Road done",
    "Tender for Road complete", "Tender for Road completion", "Tender for Road final list",
    "Tender for Road list of bidders", "Tender for Road bidders list", "Tender for Road supplier list",
    "Tender for Road no further action", "Tender for Road kept in abeyance", "Tender for Road wef",
    "Tender for Road null", "Tender for Road rate contract", "Tender for Road agreement",
    "Tender for Road final", "Tender for Road status", "Tender for Road evaluation",
    "Tender for Road comparative", "Tender for Road scrap", "Tender for Road close", "Tender for Road hold",
    "Under evaluation - NIT for construction of road",
)
# Words around those that still name the subject, and "Tender for <noun>", stay open.
STILL_OPEN = (
    "Notice Inviting Tender for benches", "Tender notice for buses", "NIT 45/2026 Road",
    "निविदा सूचना सड़क", "Re-invited tender for construction of road",
    "Tender for construction of road. Completion period 6 months", "Tender for supply of solar panel",
    "Tender for Annual Maintenance Contract", "Tender for supply of close circuit cameras",
    "Tender for hiring of vehicles for Example Division", "NIT for hiring of 4 light motor vehicles",
    "NIT 45/2026 Roads", "NIT 7 Buses", "NIT 3 Agencies",
)


def opened(register):
    return Counter(entry["category"] for entry in register.values() if entry["kind"] == "invitation")


class AwardCategoryTests(unittest.TestCase):
    def test_network_is_unreachable(self):
        check_tripwire(self)

    def test_award_in_each_category_adds_no_invitation(self):
        register = {}
        for category, notice in INVITATIONS.items():
            # Control: the same scopes as invitations do enter the register.
            self.assertEqual(category, classify(notice)["category"])
            self.assertEqual("added", admitted(register, notice))
        before = dump(register)
        for category, award in AWARDS.items():
            with self.subTest(category=category):
                self.assertEqual(EXPECTED[category], classify(award))
                self.assertEqual("excluded", admitted(register, award))
        self.assertEqual(before, dump(register))
        self.assertEqual(Counter(works=1, goods=1, services=1), opened(register))

    def test_missed_award_wording_never_opens_or_writes(self):
        register = {}
        for title, kind in MISSED.items():
            for notice_type in ("", "Tender"):
                with self.subTest(title=title, notice_type=notice_type):
                    notice = item(title, notice_type=notice_type)
                    self.assertEqual(kind, classify(notice)["kind"])
                    self.assertEqual("excluded", admitted(register, notice))
            # A positive invitation label beside the same wording asks a person.
            decision = classify(item(title, notice_type="NIT"))
            self.assertEqual(("unknown_review", ["cue_conflict", "submission_unstated"]),
                             (decision["kind"], decision["reasons"]))
        self.assertEqual({}, register)

    def test_invitation_beside_award_sale_or_result_wording_goes_to_review(self):
        register = {}
        for title in CUE_CONFLICTS:
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual("unknown_review", decision["kind"])
                self.assertIn("cue_conflict", decision["reasons"])
                self.assertEqual("excluded", admitted(register, item(title)))
        self.assertEqual({}, register)

    def test_two_negative_kinds_go_to_review(self):
        for title in ("Corrigendum to Letter of Acceptance for construction of CC road",
                      "Cancellation of work order for repair of school building"):
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual(("unknown_review", ["conflicting_kinds", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))

    def test_plain_tender_label_without_invitation_cue_goes_to_review(self):
        register = {}
        for title, notice_type in (("Construction of CC road at Ward 4", "Tender"),
                                   ("Supply of 40 desktop computers", "Bid"), ("निविदा", "निविदा")):
            with self.subTest(title=title):
                notice = item(title, notice_type=notice_type)
                decision = classify(notice)
                self.assertEqual(("unknown_review", ["no_invitation_cue", "submission_unstated"], []),
                                 (decision["kind"], decision["reasons"], decision["evidence"]))
                self.assertEqual("excluded", admitted(register, notice))
        self.assertEqual({}, register)

    def test_status_after_an_invitation_goes_to_review_unwritten(self):
        register = {}
        for title in STATUS_SUFFIXES:
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual(("unknown_review", ["status_suffix", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertEqual("excluded", admitted(register, item(title)))
        for title in STATUS_PARTICIPLES:
            with self.subTest(title=title):
                decision = classify(item(title))
                self.assertEqual(("unknown_review", ["status_participle", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))
                self.assertEqual("excluded", admitted(register, item(title)))
        for reason, titles in STATUS_WORDS.items():
            for title in titles:
                with self.subTest(title=title):
                    decision = classify(item(title))
                    expected = ("unknown_review", [reason]) if reason == "cue_conflict" else (reason, [])
                    self.assertEqual(expected, (decision["kind"], decision["reasons"][:-1]))
                    self.assertEqual("excluded", admitted(register, item(title)))
        self.assertEqual({}, register)

    def test_neutral_parts_and_weaker_wording_with_a_subject_still_open(self):
        register = {}
        for title in NEUTRAL_SUFFIXES + SUBJECT_PARTICIPLES + RECALL:
            with self.subTest(title=title):
                self.assertEqual(("invitation", ["submission_unstated"]),
                                 (classify(item(title))["kind"], classify(item(title))["reasons"]))
                self.assertEqual("added", admitted(register, item(title)))
        self.assertEqual(len(NEUTRAL_SUFFIXES + SUBJECT_PARTICIPLES + RECALL), len(register))
        before = dump(register)
        for title in NO_SUBJECT:
            with self.subTest(title=title):
                self.assertEqual(("unknown_review", ["no_subject", "submission_unstated"]),
                                 (classify(item(title))["kind"], classify(item(title))["reasons"]))
                self.assertEqual("excluded", admitted(register, item(title)))
        # Mutation: the same invitations with a status appended open nothing more.
        for title in NEUTRAL_SUFFIXES + RECALL:
            with self.subTest(title=title):
                self.assertEqual("excluded", admitted(register, item(title + " - Negotiation")))
        self.assertEqual(before, dump(register))

    def test_status_words_anywhere_and_bare_cues_go_to_review_unwritten(self):
        register = {}
        for reason, titles in (("status_word", STATUS_TOKENS), ("no_subject", NO_SUBJECT)):
            for title in titles:
                with self.subTest(title=title):
                    decision = classify(item(title))
                    self.assertEqual(("unknown_review", [reason, "submission_unstated"]),
                                     (decision["kind"], decision["reasons"]))
                    self.assertEqual("excluded", admitted(register, item(title)))
        self.assertEqual({}, register)
        for title in STILL_OPEN:
            with self.subTest(title=title):
                self.assertEqual(("invitation", ["submission_unstated"]),
                                 (classify(item(title))["kind"], classify(item(title))["reasons"]))
                self.assertEqual("added", admitted(register, item(title)))
        # The invitation may come from the label alone; the title's status still counts.
        decision = classify(item("Road work suspended", notice_type="NIT"))
        self.assertEqual(("unknown_review", ["status_participle", "submission_unstated"]),
                         (decision["kind"], decision["reasons"]))
        # Hiring people stays a recruitment notice, even beside hired vehicles.
        for title in ("Tender for hiring of manpower",
                      "Tender for hiring of vehicles and recruitment of drivers"):
            with self.subTest(title=title):
                self.assertEqual(["submission_unstated", "veto_district_recruitment"],
                                 classify(item(title))["reasons"])

    def test_overlong_titles_and_labels_of_two_kinds_go_to_review(self):
        # A title in more than 16 parts is not trusted, even when every part is neutral.
        road = "Tender for construction of road"
        sixteen = road + "".join(" - Ward %d" % n for n in range(1, 16))
        self.assertEqual("invitation", classify(item(sixteen))["kind"])
        decision = classify(item(sixteen + " - Ward 16"))
        self.assertEqual(("unknown_review", ["status_suffix", "submission_unstated"]),
                         (decision["kind"], decision["reasons"]))
        # Weaker invitation wording beside another kind is still a label of two kinds.
        for label in ("टेंडर/नीलामी", "Applications invited / Auction"):
            with self.subTest(label=label):
                decision = classify(item("Construction of road", notice_type=label))
                self.assertEqual(("unknown_review", ["ambiguous_notice_type", "submission_unstated"]),
                                 (decision["kind"], decision["reasons"]))

    def test_conflicting_declared_category_leaves_award_unknown_and_unwritten(self):
        mutated = dict(AWARDS["works"], category="Goods")
        register = {}
        self.assertEqual(dict(EXPECTED["works"], category="unknown"), classify(mutated))
        self.assertEqual("excluded", admitted(register, mutated))
        self.assertEqual({}, register)

    def test_replay_is_byte_identical_without_duplicate_writes(self):
        notices = [*INVITATIONS.values(), *AWARDS.values()]
        inputs = dump(notices)
        register = {}
        first = [dump(classify(notice)) for notice in notices]
        outcomes = [admitted(register, notice) for notice in notices]
        written = dump(register)
        self.assertEqual(first, [dump(classify(notice)) for notice in notices])
        self.assertEqual(["duplicate"] * 3 + ["excluded"] * 3,
                         [admitted(register, notice) for notice in notices])
        self.assertEqual(["added"] * 3 + ["excluded"] * 3, outcomes)
        self.assertEqual(written, dump(register))
        self.assertEqual(inputs, dump(notices))


if __name__ == "__main__":
    unittest.main()
