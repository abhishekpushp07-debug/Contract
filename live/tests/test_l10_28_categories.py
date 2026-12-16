"""L10.28 Fewer live tenders in Other procurement: a plain supply, an auction, an MDR/ODR road, a high-tension line,
debris or dead cattle take their label. Titles are real live portal titles (16 Dec). Precision first: a reference alone,
a supply of manpower or with installation, and a mine's debris stay out. LABELS are not touched."""
import re
import unittest

from live import gepnic_export as ex

OTHER = ex.OTHER
CASES = (
    ("Supply of Raman Imaging Microscope", "Goods supply"),
    ("Procurement of Safety Helmets, Safety shoes and Gum boot for plant personnel at SSTPP, Dongalia.", "Goods supply"),
    ("Procurement of Runner Wheel Assembly for Wagon Tippler Nos.1 and2 at CHP, KTPS.", "Goods supply"),
    ("Purchase of GPU workstation", "Goods supply"),
    ("Tender for Procurement of Orthopedic Implants ", "Goods supply"),  # prefix stripped
    ("2nd call for Procurement of SUSPENSN CLAMP WO BRKT 50SQMM MSGR WIRE", "Goods supply"),
    ("Supply, Installation, Testing & Commissioning of 20 MTPD Curd Plant at Tirhut Dugdh Utpadak Sakhari Sangh", "Goods supply"),
    ("Supply of dry fuel wood (jalauni lakdi ) at nagar palika parishad mirzapur", "Goods supply"),
    ("Alaw Jalane Hetu Sukhi Jalauni Lakdi Ki Apurti at Nagar Paliak Parishad Nanpara", "Goods supply"),  # aapurti = supply
    ("Supply of 11KV Insulators of different size  and ratings for Operation Circle Kullu.", "Electrical works"),  # insulators are line fittings
    ("LT LINE EXTENSION WITH RS JOIST POLE AT VARIOUS PLACE IN WARD NO 09 AND 10 UNDER NAGAR PALIKA PARISHAD SIDHI", "Electrical works"),
    ("Shifting of EB Poles and DT Structure for Formation of Bypass to Valangaiman Town at Km.0-0  5-655 - Valangaiman", "Electrical works"),
    ("Diversion of 11kv overhead line near Damalia Village at Nimcha (R) Colliery under Satgram-Sripur Area.", "Electrical works"),
    ("Decorative Illumination of Kadapa Airport on Special occasions for the year 2027", "Electrical works"),
    ("Improvements to MDR Kotumuchagi Baradur km 29.50 to 30.75 and 32.00 to 33.50 9Selected Reaches) Mundaragi Taluk Gadag Dist. CRIF-K", "Road works"),
    ("Janpad Banda mein Baberu Tindwari ODR marg KM-3 se Byonja Baghela Singhpur hote hue jamuwa sampark marg", "Road works"),
    ("Auction  for allotment of  shop no 53  located in Ward 42 Civic Center Bilaunji", "Auction and fee collection"),
    ("Shop No. 12 located near the proposed new bus stand near Kendriya Vidyalaya Shop Auction Notice", "Auction and fee collection"),
    ("Allotment  of   Shop No 12 Reserved for ST Category at Ward No 15 New Bus Stand", "Auction and fee collection"),
    ("Removal of debris and cleaning-related work in the area of Ward No. 4 B, Wagholi", "Waste management services"),
    ("Task of removing dead cattle within the municipal area", "Waste management services"),
    ("Supply of manpower for the district office at Patna", "Staffing"),  # never a goods supply
    ("Supply of Hot dipped galvanized welded wire mess roll and RCC POLE prestressed", "Goods supply"),  # a pole is not an electric pole
    ("SITC of Octagonal Poles and LED Fittings at various locations in Hashmat Chowk, Jubli Park", "Electrical works"),
    ("NIT for Supply of Hydraulic Jack for the central workshop", "Goods supply"),
    ("Supply, Installation, Testing, Commissioning and Operations of ICT Lab in Govt. Schools and BRC", OTHER),
    ("Disposal of carcasses at the municipal slaughter house yard", "Waste management services"),
    # review of L10.28: an auction facility to be built or repaired is the work; MDR-TB is a disease; MDR alone needs a road
    ("Construction of auction platform at Krishi Upaj Mandi Samiti Kota", "Building works"),
    ("Construction of Auction Shed at Mandi Yard Guna", "Building works"),
    ("Repair of auction hall roof at krishi upaj mandi", "Repair and maintenance"),
    ("Auction of scrap material lying at depot", "Auction and fee collection"),
    ("Construction of boundary wall of the auction ground at Mandi Samiti Bina", "Building works"),
    ("Construction of MDR TB ward at District Hospital Gaya", "Building works"),
    ("Supply of MDR TB drugs to district hospitals", "Goods supply"),
    ("Improvement of MDR 45 from km 2 to 5", "Road works"),
    ("Strengthening of MDR Kotumuchagi Baradur road", "Road works"),
)
NEGATIVES = (
    "NIT No. 13 (2026-27) Item No.7",  # a reference says nothing about the work
    "KMC/GRBU/T32/26-27",
    "E-Tender for supply of 2 Nos. HMV Driver-cum-Attenders on Contract Basis at Milma Thrissur Dairy",
    "supply of 1piece 50 feet long truck on rent",
    "SUPPLY AND SPREADING OF RED BAJRI FOR WALKWAY AT VARIOUS PARKS IN WARD NO. 187",
    "04/EE(M-33kV)/Elect./2026-27",
    "NIRMAN WORK",
    "Supply of labour for garden work at the guest house",
    "Supply and installation of 110 MM PVC pipe in ward 19 of the town",  # a work, not a bare supply
    "Purchase of land for the new depot at the town",
    "Supply of tractor on hire for one year at the office",
    "Cleaning of coal/debris/slurry from below and sides of C-3 belt and C-5 Belt in the seam",  # a mine, not municipal waste
    "Hiring of auctioneer services for the district office events",  # auctioneer is not auction
    "Improvement to SH near the town of Rampur",  # SH with no number: "sh" is too short to stand alone
    "Demdr okay mdrs and odrs of other things for the office",  # word-bounded
    "Supply of Goods",  # too short for a live rule
    "ODR settlement services for consumer disputes portal",  # ODR with no road, km or chainage is no road
)


class MoreCategories(unittest.TestCase):
    def test_every_title_takes_its_label(self):
        for title, label in CASES:
            with self.subTest(title=title):
                self.assertEqual(ex.categorize(title), label)

    def test_a_reference_a_service_or_a_work_stays_other(self):
        for title in NEGATIVES:
            with self.subTest(title=title):
                self.assertEqual(ex.categorize(title), OTHER)

    def test_whitespace_in_a_multiword_pattern_is_any_run_of_space(self):
        for rules in (ex.LIVE_FIRST, ex.LIVE_AFTER):
            for label, pattern in rules:
                with self.subTest(label=label, pattern=pattern[:40]):
                    self.assertNotRegex(re.sub(r"\[[^\]]*\]|\(\?[<!=]+[^)]*\)", "", pattern), r"[a-z)?] [a-z(]")

    def test_supply_pattern_is_the_last_goods_rule_and_labels_are_untouched(self):
        self.assertEqual(ex.LIVE_AFTER[-1], ("Goods supply", ex.SUPPLY))
        self.assertEqual(ex.categorize("Supply of laptop for the district office"), "Technology")  # a specific label still wins
        self.assertEqual(ex.categorize("Supply of drinking water pipes for the ward area"), "Water systems")


if __name__ == "__main__":
    unittest.main()
