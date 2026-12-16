"""L10.19 Categories: a live title takes a category from portal wording (drains, bridges, hand pumps, repairs,
supplies, services) instead of Other. The titles are real-looking portal titles with any person's name removed.
The archive LABELS are not touched: test_l04_01_map keeps them in step with scripts/import_archive.py."""
import re
import unittest

from live import eproc2 as p
from live import eproc2_export as ee
from live import gepnic_export as ex

OTHER = ex.OTHER
NEW = {"Repair and maintenance", "Goods supply", "Facility services", "Auction and fee collection"}
CASES = (
    # Auction and fee collection (LIVE_FIRST): beats the bridge in the same title
    ("Collection of User Fee through the Agency Selected on Competitive Bidding (e-Tender) Basis on Ara-Chapra Bridge", "Auction and fee collection"),
    ("E-Auction for settlement of Sand Ghat Rohtas Block-02 (Rohtas block 02)", "Auction and fee collection"),
    ("Allotment of Shop No 12 Reserved for ST Category at Ward No 15 New Bus Stand", "Auction and fee collection"),
    ("Engagement of user fee agency through EQ for Belgada Fee Plaza in the state of Uttar Pradesh", "Auction and fee collection"),
    ("Appointment of toll collection agency for Shambhu plaza on NH-44", "Auction and fee collection"),
    # (review) a toll plaza to be built is a road work, and a supply or service word inside a building work stays the building work
    ("Construction of Toll Plaza at Km 45.200 on NH-27 section near Darbhanga", "Road works"),
    ("Construction of canteen building at district hospital campus Sitamarhi", "Building works"),
    ("Construction of medicine store room at PHC Sonpur", "Building works"),
    ("Renovation of security guard room at the collectorate", "Building works"),
    ("Hiring of security guards for district hospital Patna", "Facility services"),
    # Goods supply
    ("Supply of firewood for lighting a bonfire", "Goods supply"),
    ("Supply of Bearings (Super Critical category A2) under source standardization to thermal power stations", "Goods supply"),
    ("Supply of woollen blanket having dimension of 235 cm and net weight of minimum 1.5 kg", "Goods supply"),
    ("Supply of Hematology Analyzer and Advanced Bio-chemistry Analyzer for the veterinary Hospital", "Goods supply"),
    ("Rate contract for medicines and surgical items for district hospital", "Goods supply"),
    ("Request for Proposal (RFP) for Library Book Acquisition at Government Engineering College", "Goods supply"),
    ("Procurement of spare parts of KSB make drain valves and boiler feed pump", "Goods supply"),
    ("Inviting rates for supply of plants for central verge and pots", "Goods supply"),
    # Road works
    ("Hard shoulders and interlocking tiles work including widening of structures from Kupra Village to Banswara of NH-927A", "Road works"),
    ("Restoration of Rain damages on 130 Mtr Span Suspension Bridge over Neugal Khad", "Road works"),
    ("Ward No. 07 Dahirpur mein Hanuman Mandir se Jagai ke makan ke paas tak mitti khadanja ka karya.", "Road works"),
    ("Ward No. 02 Gauspur Harijan Basti mein Ram ke makan se puliya tak interlock resetting / R.C.C. nali ka nirman", "Road works"),
    ("Cement Concrete Work on Lane No. 01, 02 and Remain Lanes at Devdharam Tanki in Ward No. 15 under Zone No. 12", "Road works"),
    ("Repairing of the Pul on the village approach in Ward 4 Kherwara", "Road works"),
    ("Maintenance Works for the Government Roads of Udhagamandalam Sub Division", "Road works"),
    ("Construction of the Flyover at Ch. 59.200 on Ranakpur Highway junction", "Road works"),
    ("Repair and restoration of Gramin sampark Km 0/0 to 2/8000 M.D.R. 12 with culvert at rD 1/580", "Road works"),
    # Water systems
    ("Improvement of Passage and Drainage System at Laxmi Chawl in G/North Ward", "Water systems"),
    ("Ward No. 17 Mo. Indralok Colony mein Akshardham Mandir se Dr. Verma ke makan tak R.C.C. nali ka nirman karya.", "Water systems"),
    ("RE-BOARING MINI TUBEWELL 12 NAG.", "Water systems"),
    ("Installation of 12 India Marka-II hand pumps in the town area", "Water systems"),
    ("Repair of H.P. No. 5 at Rampur village", "Water systems"),
    ("Providing RCC Covers for SWD drain at various place in Beat no.83. in K/South Ward.", "Water systems"),
    ("C/o STORAGE BANDHARA AT USEGAON TAH WADSA DIST GADCHIROLI", "Water systems"),
    ("Dewatering Desilting Cleaning Repairing of Public Wells in Nehru Nagar Zone No.5 for Summer 2027", "Water systems"),
    ("Construction of RCC drain near the Government School at Ward 9", "Water systems"),  # LIVE_FIRST beats the school
    # Electrical works
    ("Improvement of Lighting arrangement of SHM Poles at various Locations in ward -39 under North West Zone.", "Electrical works"),
    ("Maintenance of Street Light Fittings Installed at Various PWD Roads under PWD EMD South East, New Delhi", "Electrical works"),
    ("MOEI and Fans, RMO Pump Sets i/c Compound Lights at D-II Flats, Vasant Kunj, New Delhi during the year 2026-27", "Electrical works"),
    # Facility services
    ("Outsourcing of services of Security guard, Housekeeping Staff, Gardener, Electrician and Plumber at Government office", "Facility services"),
    ("Work of bi annual caretaking and catering at camping house or rest house at Rajghat", "Facility services"),
    ("Request for Empanelment of Vendor for Mess Management", "Facility services"),
    # Repair and maintenance (LIVE_AFTER)
    ("Special Repairs to Leaky roof in 2 Class room, Keezhmampattu", "Repair and maintenance"),
    ("Annual Maintenance and Contract for 16 Number Passenger Elevator (Lift No. D3271 Hospital-B-01A)", "Repair and maintenance"),
    ("Comprehensive Maintenance of Civil works for Day to day Maintenance including Labours, Supply of material", "Repair and maintenance"),
    ("Annual rewinding of 15/20 HP Crompton make horizontal submersible motor pump at Bherugarh pump house", "Repair and maintenance"),
    ("Annual Repairing of different size Sluice Valve at Dewas Gate and Kshir Sagar OHT Zone.", "Repair and maintenance"),
    # Other existing labels reached through LIVE_AFTER
    ("Hiring of One number air conditioned Car with engine capacity up to 1150 CC for monthly basis", "Transport services"),
    ("HIRING LABOUR AND PURNER FOR MAINTENANCE OF VARIOUS GARDEN, CENTRAL VERGE AND SIDE VERGE", "Staffing"),
    ("Day to Day Activities related sanitation work for Nagar panchayat Pirpainti", "Waste management services"),
    ("Upgradation of existing Panasonic make of CCTV system at Greater Kailash-1. New Delhi", "Technology"),
    ("Reconstruction of west side collapsed compound wall in Ambattur HO", "Building works"),
    ("C/o 02 Nos Shops and 01 No. Pharmacy at Dr. RKGMC at Jolsapper Distt. Hamirpur", "Building works"),
    ("WARD NO. 10 ME ANGANWADI BHAVAN NIRMAN KARYA", "Building works"),
    # the archive LABELS still decide what they decided: a titled road with a drain stays a road work
    ("Improvement of Passage and Drainage System at Zamzam Shop, Andheri Gully, 60 Feet Road", "Road works"),
    ("Supply of laptop for the district office", "Technology"),
    # L10.28 moved these two from NEGATIVES: a plain supply is a goods supply now; the intent (no bridge or router rule) holds
    ("Supply of broadband router for the district office", "Goods supply"),
    ("Purchase of a bridge crane for the central workshop", "Goods supply"),
)
NEGATIVES = (  # no rule fires inside another word, and a bare title says too little
    "Pulse oximeter units for the district hospital wards",
    "Popular science books for the district library shelves",
    "Nalini Devi memorial lecture series arrangements for students",
    "Pulverised fuel handling arrangements at the depot yard",
    "Tender for the Shimla H.P. office rent and arrangements",
    "Hiring of weigh bridge services at the transit yard",
    "Canalside cafe fit out arrangements for visitors",
    "Roadshow event for tourism promotion in the district",
    "Kuwait trade fair stall arrangement for the district",
    "Spare room allotment at the guest house for visitors",
    "Drugstore shelving arrangement for the new campus",
    "Desilting of drain",
    "Annual maintenance",
    "Maintenance work",
)


class Categories(unittest.TestCase):
    def test_every_title_in_the_table_takes_its_label(self):
        for title, label in CASES:
            with self.subTest(title=title):
                self.assertEqual(ex.categorize(title), label)

    def test_the_table_covers_every_new_label_and_every_rule(self):
        self.assertGreaterEqual(len(CASES), 40)
        self.assertTrue(NEW <= {label for _, label in CASES})
        for rules in (ex.LIVE_FIRST, ex.LIVE_AFTER):
            for label, pattern in rules:
                with self.subTest(label=label, pattern=pattern[:40]):
                    self.assertTrue(any(re.search(pattern, t + " ", re.I) and (rules is ex.LIVE_AFTER or ex.categorize(t) == label)
                                        for t, _ in CASES))

    def test_no_pattern_fires_inside_another_word_or_on_a_bare_title(self):
        self.assertGreaterEqual(len(NEGATIVES), 10)
        for title in NEGATIVES:
            with self.subTest(title=title):
                self.assertEqual(ex.categorize(title), OTHER)

    def test_the_labels_stay_the_archives_and_the_new_ones_are_not_among_them(self):
        self.assertFalse(NEW & {label for label, _ in ex.LABELS})
        self.assertNotIn(OTHER, {label for label, _ in ex.LIVE_FIRST + ex.LIVE_AFTER})

    def test_bihar_eproc2_takes_the_same_label(self):
        row = p.Row(id=900100, ref="DEMO/REF/1", title="Installation of 12 India Marka-II hand pumps in the town area", dept=2,
                    published=1797309000000, end=1798111800000, status=3, cancelled=False)
        depts = {1: ("Government of Bihar", 0), 2: ("Demo Roads Department", 1)}
        record = ee.to_tender(row, depts, ex._instant("2026-12-20T06:00:00Z"))
        self.assertEqual(record["category"], "Water systems")


if __name__ == "__main__":
    unittest.main()
