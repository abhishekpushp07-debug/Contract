"""GePNIC edition exporter: the L03 tender store as a live edition for the site (L04).

    python3 -m live.gepnic_export --state-dir S --editions-dir E [--now ISO]

It reads the sealed L03 files S/store.json and S/portals.json and never opens a socket. Every
stored tender still open at `now` (default: the current UTC second; --now takes an ISO instant
with an offset, such as 2026-12-14T06:00:00Z) becomes one Tender record shaped like
data/sample.json, and the records go to E as one edition file plus E/current.json, the manifest
the site reads with CONTRACT_ARCHIVE=live (data/README.md, "Live editions").

Map: id "gepnic-<portal code>-<tenderId>"; buyer and division are the first and last parts of the
organisation chain; source is the portal origin + "/", because GePNIC has no stable public link
to one tender; one lot "notice" has the closing time in IST as its deadline. A city is never set, and the issuer's office
is not a worksite.
L10.13 PIN: the state is the issuing state (L10.01), else the state of the stored detail's work item PIN code (never
the page's; live/pin_areas.py, PIN areas (c) GeoNames, CC BY 4.0), each with a note. The district is the PIN's
when it lies in one district and in the lot's state. A PIN that lies in two states, in none known or in another
state than the issuing one adds nothing. Notes: state, district, then the L10.03 ones.
L10.18 Names: a lot with a state and no PIN district takes the one district of that state (pin_areas.districts, current
names with the old ones as aliases) named, as whole words, in the issuing office (the division, when the chain has more than
one element), else in the title; a name inside a longer one ("West Delhi" in "North West Delhi") does not count, a text naming two or more districts gives none, a lot without a state never takes one,
and TITLE_UNSAFE names count in the office only. The note says which: eproc2_export imports the two notes from here.
L10.25 Issuing body: the order of the district rules is the PIN, then the division (office), then the root organisation
(chain[0]), then the title. A root that is a local body of one district (a name with one of LOCAL_BODY_MARKERS, or the Maharashtra
"RDD-CEO-<name>", the Zilla Parishad's chief executive) works only in its own area, so it outranks a district the title names
(a Municipal Corporation of Greater Mumbai tender that mentions Thane is still Mumbai's), while a division that names a district
still wins over it. The body's district is the one district of the state the root names, or LOCAL_BODIES' for a body whose name
holds none or another's ("Navi Mumbai" is in Thane, not Mumbai); a root naming two districts, a body without a marker ("Nagpur
Metro Rail Corporation") and a state in NO_ROOT_DISTRICT (Delhi, whose corporations and council span districts) give none.
For West Bengal a division (else, after the root rule, the root) that is exactly an urban local body of live/wb_ulbs.py takes that
body's district at the same place in the order; a division body is read before the root rule. A record without a district stays byte-identical to before.
L10.03 Values: when the stored detail (never the page) has them, the lot carries estimate and emd (0 is kept; a
value the site would refuse is left out) and the notes follow the state note: "Estimated value as published on
the portal.", then one fees note ("Tender fee ₹4,712 + processing fee ₹500, as published on the portal.", or
just one of the two), with eproc2_export's exemption sentence appended once when the EMD may be exempted (its
own note when there is no fee). Amounts use Indian grouping (eproc2_export.indian). A row stored before L10.03
exports exactly as before.
Age: a portal's freshness is the newest last_seen among its entries (a stamp after `now` counts as
`now`), the time of its latest successful read. Individual tenders are never age-filtered, since a
large portal re-lists a rarely visited organisation only every few days. A portal whose freshness
is older than PORTAL_MAX_AGE (24 h) before `now` has all its rows excluded as "portal-not-recent"
(exactly 24 h old is kept, 24 h and 1 s is excluded). A last_seen that is no store stamp refuses the
export. generated_at of the edition is the newest freshness over all portals, never `now` itself
(an empty store gives `now`), so a stopped fetcher cannot make old tenders look current.
Select: a row is exported only when it is still listed, not withdrawn, has a title, a buyer and a
closing time, was published by `now` and not after it closes, and closes after `now`. Each excluded
row is counted under its first reason; the order is portal-not-recent (the whole portal, checked
first), absent, withdrawn, not-published, missing-title, missing-buyer, missing-closing, the
*-invalid dates, closes-before-published, published-in-future, closed, no-origin, then the record
refusals id-invalid and buyer-invalid.
Write: records sorted by (deadline, id) as canonical JSON (sorted keys, no spaces, UTF-8, no final
newline) in a file named gepnic-<first 16 hex digits of its sha256>.json, so equal content has an
equal name. With no open row the edition is empty ([], count 0), so closed tenders vanish. The
edition goes to a temp file in E, is fsynced and renamed, then current.json follows the same way.
current.json also carries generated_at (the newest fetch, see Age) and stale_after, generated_at + 6 h. The site drops each lot at its own IST
deadline and, from stale_after on, serves no live records (X-Edition-Refresh: stale) until a newer
manifest arrives, so neither a passed deadline nor a stopped exporter shows a closed tender as open.
Nothing is written while current.json names the same edition with the same generated_at and
stale_after; a changed edition or a newer fetch rewrites it. If stale_after is already at or before
`now` (the fetcher has stopped) the export is "stale": the edition and current.json are still written
(once, then unchanged) with the old generated_at and stale_after, never moved forward, so the site
serves no live records and says stale; exit 0. After a write
the 3 newest gepnic-*.json files are kept, by modification time and best effort, the one
current.json names is never deleted, and .gepnic-*.tmp files over an hour old are removed. Run one
exporter at a time per editions directory.

Exit codes: 0 written, unchanged or stale; 2 refused, with nothing written and the last good edition
kept (a record that fails the checks of validate() in lib/search.ts, a URL that WHATWG would
reject, an edition over 128 MiB, a date beyond year 9999, E or S missing or not a directory, a
missing store or corrupt state); 3 I/O error. stdout is one JSON line of counts: status
(written, unchanged, stale, refused or io-error), generated_at (the stamp, absent when refused),
exported, excluded (by reason), edition (sha256 or null), changed, and the reasons of a refusal.
It never holds tender text.
"""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
from urllib.parse import urlsplit

from live import gepnic_store as st
from live import pin_areas
from live import wb_ulbs

IST = timezone(timedelta(hours=5, minutes=30))  # India Standard Time has no DST
LIMIT = 128 * 1024 * 1024  # bytes: the site refuses a larger edition (L10.36: 64 MiB until 16 Dec, when 58,946 records outgrew it)
KEEP = 3  # edition files kept after a write, the current one included
CAP = timedelta(hours=6)  # the longest an edition is served without a newer export
PORTAL_MAX_AGE = timedelta(hours=24)  # a portal not read for longer is not exported
TMP_AGE = 3600  # seconds after which a leftover temp file is removed
BUYER_LIMIT = 256  # buyerNameLimit in lib/catalogue.ts, in UTF-16 code units as JS counts
EDITION = re.compile(r"gepnic-[0-9a-f]{16}\.json")
NOTE = "Portal tender ID {}. Search this ID on the portal; it has no stable public link to one tender."

# L10.01 The state a lot is listed under, so the site's state filter can find live tenders. It is the
# state whose own government portal published the tender, or the state of a known single-state body on
# a central portal; never a guess from a title. The note says so, because an issuing state is not a
# confirmed worksite. Labels are those of geo/data/directory.json.
PORTAL_STATES = {"mahatenders.gov.in": "Maharashtra", "etender.up.nic.in": "Uttar Pradesh",
                 "mptenders.gov.in": "Madhya Pradesh", "wbtenders.gov.in": "West Bengal",
                 "eproc.rajasthan.gov.in": "Rajasthan", "etenders.kerala.gov.in": "Kerala",
                 "hptenders.gov.in": "Himachal Pradesh", "jharkhandtenders.gov.in": "Jharkhand",
                 "tntenders.gov.in": "Tamil Nadu", "govtprocurement.delhi.gov.in": "Delhi",
                 # L10.32 sixteen more state portals (probe 16 Dec: each answers the four public endpoints); defproc.gov.in
                 # (Defence) and iocletenders.nic.in (IOCL) are central and name no state, as etenders and eprocure do
                 "jktenders.gov.in": "Jammu and Kashmir", "eproc.punjab.gov.in": "Punjab", "etenders.hry.nic.in": "Haryana",
                 "tendersodisha.gov.in": "Odisha", "assamtenders.gov.in": "Assam", "uktenders.gov.in": "Uttarakhand",
                 "eprocure.goa.gov.in": "Goa", "arunachaltenders.gov.in": "Arunachal Pradesh",
                 "manipurtenders.gov.in": "Manipur", "meghalayatenders.gov.in": "Meghalaya",
                 "nagalandtenders.gov.in": "Nagaland", "sikkimtender.gov.in": "Sikkim", "tripuratenders.gov.in": "Tripura",
                 "mizoramtenders.gov.in": "Mizoram", "etenders.chd.nic.in": "Chandigarh", "pudutenders.gov.in": "Puducherry",
                 # L10.33 four union territory portals and thirteen state PMGSY portals (probe 20261216-l11-moreportals); the
                 # nine central PSU portals read with them (NTPC, CPCL, BEL, BHEL, GRSE, GSL, HSL, MDL, MIDHANI) name no state
                 "dnhtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu",
                 "ddtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu", "tenders.ladakh.gov.in": "Ladakh",
                 "tendersutl.gov.in": "Lakshadweep", **{host: state for host, state in (
                     ("pmgsytendersap.gov.in", "Andhra Pradesh"), ("pmgsytendersasm.gov.in", "Assam"),
                     ("pmgsytendersbih.gov.in", "Bihar"), ("pmgsytenderscg.nic.in", "Chhattisgarh"),
                     ("pmgsytendersjk.gov.in", "Jammu and Kashmir"), ("pmgsytendersker.gov.in", "Kerala"),
                     ("pmgsytendersmp.gov.in", "Madhya Pradesh"), ("pmgsytendersori.gov.in", "Odisha"),
                     ("pmgsytendersraj.gov.in", "Rajasthan"), ("pmgsytenderstrp.gov.in", "Tripura"),
                     ("pmgsytendersup.gov.in", "Uttar Pradesh"), ("pmgsytendersuk.gov.in", "Uttarakhand"),
                     ("pmgsytenderswb.gov.in", "West Bengal"),
                     # L10.37 the other nineteen state PMGSY portals (probe 20261216-l11-moreportals: robots open, feed empty on 16 Dec)
                     ("pmgsytendersani.nic.in", "Andaman and Nicobar Islands"), ("pmgsytendersarn.gov.in", "Arunachal Pradesh"),
                     ("pmgsytendersgoa.gov.in", "Goa"), ("pmgsytendersguj.gov.in", "Gujarat"),
                     ("pmgsytendershry.nic.in", "Haryana"), ("pmgsytendershp.gov.in", "Himachal Pradesh"),
                     ("pmgsytendersjhr.gov.in", "Jharkhand"), ("pmgsytenderskar.gov.in", "Karnataka"),
                     ("pmgsytendersla.nic.in", "Ladakh"), ("pmgsytendersmah.gov.in", "Maharashtra"),
                     ("pmgsytendersman.gov.in", "Manipur"), ("pmgsytendersmeg.gov.in", "Meghalaya"),
                     ("pmgsytendersmiz.gov.in", "Mizoram"), ("pmgsytendersngl.gov.in", "Nagaland"),
                     ("pmgsytenderspy.nic.in", "Puducherry"), ("pmgsytenderspb.gov.in", "Punjab"),
                     ("pmgsytendersskm.gov.in", "Sikkim"), ("pmgsytenderstn.gov.in", "Tamil Nadu"),
                     ("pmgsytendersts.nic.in", "Telangana"))}}
# L10.32 a portal run by no "Government of ...", by hostname (L10.33: union territory administrations, PMGSY state portals)
PORTAL_BODIES = {"etenders.chd.nic.in": "Chandigarh Administration",
                 "dnhtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu Administration",
                 "ddtenders.gov.in": "Dadra and Nagar Haveli and Daman and Diu Administration",
                 "tenders.ladakh.gov.in": "Ladakh Administration", "tendersutl.gov.in": "Lakshadweep Administration",
                 **{host: "PMGSY " + PORTAL_STATES[host] for host in PORTAL_STATES if host.startswith("pmgsytenders")}}
ORG_STATES = {"Delhi Development Authority": "Delhi", "Municipal Corporation of Delhi": "Delhi"}  # names as the portals print them
# L10.13 The 36 states and union territories, as the labels of geo/data/directory.json (a test keeps them in step).
STATES = frozenset((
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh",
    "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha",
    "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir",
    "Ladakh", "Lakshadweep", "Puducherry"))
DISTRICT_LIMIT = 100  # characters; the site's filter reads at most 100
PIN_STATE_NOTE = "Listed under {}: the work item's PIN code {}{} is in {}."
PIN_DISTRICT_NOTE = "District {0}: from the work item's PIN code {1} (PIN areas \u00a9 GeoNames, CC BY 4.0)."
PORTAL_STATE_NOTE = "Listed under {0}: published on the Government of {0} portal."
PORTAL_BODY_NOTE = "Listed under {0}: published on the {1} portal."  # L10.32, for PORTAL_BODIES
ESTIMATE_NOTE = "Estimated value as published on the portal."
# L10.29 An estimate below ESTIMATE_FLOOR rupees (the portals print ₹1 for an RFP, an EOI or an empanelment that has no
# value) is a placeholder: no lot.estimate, so the value sort and range never treat it as a price, and this note instead.
ESTIMATE_FLOOR = 100
PLACEHOLDER_NOTE = "The portal shows ₹{} as the estimated value, a placeholder rather than a price, so no estimate is shown."
FEES_NOTE = "{}, as published on the portal."
GEPNIC_DOCS_NOTE = "Documents published with this tender on the portal: {}. Download them from the tender's page on the portal."
DOCS_BLOCKED = " The portal restricts downloading these documents."  # L10.23
ORG_STATE_NOTE = "Listed under {}: issued by {}."
DISTRICT_TITLE_NOTE = "District {}: named in the tender title."  # L10.18 (live/eproc2_export.py imports both)
DISTRICT_OFFICE_NOTE = 'District {}: named in the issuing office "{}".'
DISTRICT_ROOT_NOTE = 'District {0}: the issuing body "{1}" is a local body of {0} district.'  # L10.25
WB_BODY_NOTE = "District {0}: the issuing office {1} is an urban local body in {0} district."  # L10.25, as eproc2_export's Bihar note
# L10.25 The words (casefolded, as pin_areas.words gives) that make an organisation a local body of one district.
LOCAL_BODY_MARKERS = tuple(tuple(m.split()) for m in (
    "nagar nigam", "mahanagar nigam", "municipal corporation", "municipal corp", "mahanagar palika", "nagar palika",
    "nagar parishad", "nagar parisad", "nagar panchayat", "municipal council", "municipality",
    "zilla parishad", "zila parishad", "zilla panchayat", "zila panchayat", "jila panchayat", "district panchayat"))
RDD_CEO = ("rdd", "ceo")  # Maharashtra: "RDD-CEO-<name>", the Rural Development Department's chief executive of Zilla Parishad <name>
# L10.25 States whose local bodies span several districts, so a root there names none: Delhi's Municipal Corporation (Delhi Municipal
# Corporation Act 1957, its 12 zones lie across the districts) and the New Delhi Municipal Council (New Delhi, with parts of three more).
NO_ROOT_DISTRICT = frozenset({"Delhi"})
# L10.25 Local bodies whose name holds no district name or another district's: {(state, name words): district}. A root with
# a marker and these words in a row takes the district. Source for every Maharashtra and West Bengal row: the English Wikipedia
# page "List of municipal corporations in India" (CC BY-SA 4.0), revision 1391624147 of 15 December 2026, whose District column
# gives each (the corporations' own sites did not answer, or are scripts with no list). Spelling variants are the portal's.
LOCAL_BODIES = {
    ("Maharashtra", ("brihanmumbai",)): "Mumbai",
    ("Maharashtra", ("navi", "mumbai")): "Thane",
    ("Maharashtra", ("pimpri", "chinchwad")): "Pune",
    ("Maharashtra", ("kalyan", "dombivli")): "Thane",
    ("Maharashtra", ("kalyan", "dombivali")): "Thane",
    ("Maharashtra", ("mira", "bhayandar")): "Thane",
    ("Maharashtra", ("mira", "bhayander")): "Thane",
    ("Maharashtra", ("bhiwandi", "nizampur")): "Thane",
    ("Maharashtra", ("ulhasnagar",)): "Thane",
    ("Maharashtra", ("vasai", "virar")): "Palghar",
    ("Maharashtra", ("panvel",)): "Raigad",
    ("Maharashtra", ("malegaon",)): "Nashik",
    ("Maharashtra", ("ichalkaranji",)): "Kolhapur",
    ("West Bengal", ("bidhannagar",)): "North 24 Parganas",
    ("West Bengal", ("asansol",)): "Paschim Bardhaman",
    ("West Bengal", ("durgapur",)): "Paschim Bardhaman",
}
# L10.18 Districts a title names without the work being there, so they are taken from the issuing office only.
# {state: {district label}}; an entry needs a sample of live titles that shows the false positive.
TITLE_UNSAFE = {
    # "New Delhi" ends the postal address of work all over the capital ("... Janakpuri, New Delhi."), where the
    # revenue district is West Delhi: 2 of 48 sampled Delhi tenders took New Delhi from the title wrongly.
    "Delhi": frozenset({"New Delhi"}),
}
words = pin_areas.words  # the casefolded words of a text, as districts() keys them

_ID = re.compile(r"[a-zA-Z0-9._-]{1,128}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_JS_SPACE = ("\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
             "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")  # what JS trim() removes
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_LOCAL = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T(?:[01][0-9]|2[0-3]):[0-5][0-9])?")
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_NUMBER = re.compile(r"[0-9]+|0[xX][0-9a-fA-F]*")  # WHATWG reads such a last label as IPv4
STAMP = "%Y-%m-%dT%H:%M:%SZ"
_WITHDRAWN = re.compile(r"withdraw|cancel", re.I)
_MANIFEST_KEYS = {"count", "edition", "file", "generated_at", "stale_after"}
_TENDER_KEYS = {"id", "reference", "title", "buyer", "division", "category", "source", "checked", "issued", "lots"}
_LOT_KEYS = {"id", "title", "deadline", "timeZone", "evidence", "changes", "notes", "aliases", "estimate", "emd", "state", "district"}

# The patterns and fallback of categorize() in scripts/import_archive.py for a row with no tags
# and no category, in the same order: the first match wins. A test keeps the two in step.
LABELS = (
    ("Waste management services", r"\b(?:waste|refuse|garbage|sludge)\b"),
    ("Road works", r"\b(road|blacktopping|metalling)\b"),
    ("Architectural services", r"\b(architect|design|consultancy|consultant)\b"),
    ("Electrical works", r"\b(electrical|transformer|substation|solar|wiring)\b"),
    ("Water systems", r"\b(water|sprinkler|sewerage|pipeline)\b"),
    ("Transport services", r"\b(vehicles?|travel|transport)\b"),
    ("Furniture", r"\b(furniture|chairs?|desks?)\b"),
    ("Technology", r"\b(equipment|software|computers?|desktop|laptop|laser)\b"),
    ("Staffing", r"\b(manpower|staffing|recruitment)\b"),
    ("Building works", r"\b(construction|buildings?|court|school|hostel|boundary|stadium|renovation|sports)\b"),
)
OTHER = "Other procurement"

# Live tenders only (the archive stays as import_archive left it). Portal titles are English with Hindi
# transliterations and abbreviations, so most fall through LABELS to OTHER. LIVE_FIRST holds strong, specific
# terms that win before LABELS ("drain" beats a "road" or "school" in the same title); LIVE_AFTER is tried only
# when LABELS gives OTHER. Both are first match wins and tried in order; every pattern is word-bounded.
LIVE_MIN_WORDS = 4  # a shorter title ("Annual maintenance", "Desilting of drain") says too little for a live rule
# A supply or a service inside a building work is the building work: "Construction of canteen block" is not catering.
NOT_A_BUILD = r"(?s)^(?!.*\b(?:construction|constructing|c/o|nirman|building|renovation)\b).*?"
_LEAD = (r"^\W*(?:(?:e-?tender|tender|nit|rfp|request\s+for\s+proposal|re-?tender|(?:1st|2nd|3rd|[0-9]+th)\s+call)\s+for\s+)?"
         r"(?:supply|procurement|purchase)\b")
_WORK = (r"\b(?:work|works|services?|manpower|man\s+power|labou?rs?|staff|hire|hiring|vehicles?|installation(?!,?\s+testing)|installing|"
         r"erection|laying|fixing|spreading|rent|rented|execution|repairs?|repairing|maintenance|construction|development|renovation|civil|plantation|"
         r"painting|restoration|dismantl\w*|operations?|land|property|contract|retrofitting|fabrication|manufacture|replacement|"
         r"application|turnkey|annual|monthly|kar[yi]a?|karye|jal)\b")
SUPPLY = r"(?s)" + _LEAD + r"(?!.*" + _WORK + ")"
LIVE_FIRST = (
    ("Auction and fee collection", r"\b(?:e-?auctions?|allotment\s+of\s+(?:shops?|stalls?|kiosks?)|settlement\s+of\s+sand\s+ghat|"
                                   r"user\s+fee|toll\s+collection|collection\s+of\s+toll|outdoor\s+advertise?ment)\b"),  # never a toll plaza to be built
    # A plain auction, but never the building or repair of an auction platform, shed or hall at a mandi (review of L10.28).
    ("Auction and fee collection", NOT_A_BUILD + r"\bauctions?\b(?!\s+(?:platforms?|sheds?|halls?|yards?|chabutr\w*|buildings?|"
                                   r"cent(?:re|er)s?|blocks?|rooms?|counters?))(?!.*\b(?:repairs?|repairing|maintenance)\b)"),
    ("Goods supply", NOT_A_BUILD + r"\b(?:medicines?|drugs|reagents?|surgical|analy[sz]ers?|x-?ray|consumables|vaccines?|blankets?|uniforms?|"
                     r"stationery|bearings?|spare\s+parts|spares|firewood|fire\s+wood|library\s+books?|book\s+acquisition|"
                     r"(?:sukhi|jalau\w*)\s+lakdi)\b"),
    ("Road works", r"\b(?:nh[- ]?[0-9]+[a-z]?|national\s+highway|carriageway|hard\s+shoulders?|bituminous|pavements?|footpaths?|"
                   r"interlock\w*|paver\s+blocks?|khadanja|kharanja|culverts?|(?<!weigh\s)bridges?(?!\s+cranes?)|flyovers?|"
                   r"(?:s\.?h|m\.?d\.?r|o\.?d\.?r)\.?\s?-?[0-9]+|"
                   # MDR/ODR alone only with a km, a chainage or a road in the title and never MDR-TB (review of L10.28)
                   r"(?:m\.?d\.?r|o\.?d\.?r)(?!\s*-?\s*tb\b)(?=.*\b(?:km|kms|ch|chainage|roads?)\b)|"
                   r"(?:cement\s+concrete|c\.?c\.?)\s+(?:work|karya|road|lane|pavement))\b"),
    ("Road works", r"\b(?:pul|puliya|pulia)\b"),  # a bridge in Hindi; never "pulse", "popular" or "Kallapuliyur"
    # A drain on a titled road stays a road work (LABELS), as in the archive.
    ("Water systems", r"(?s)^(?!.*\broads?\b).*?(?:\b(?:drains?|drainage|nalas?|nalis?|naalis?|naaliyo|naliyo|nallah|nullah|"
                      r"tube\s?wells?|bore\s?wells?|re-?bor\w*|hand\s?pumps?|bandhara|weirs?|canal\s+gates?|canals?|ponds?|talab|pokhar|"
                      r"public\s+wells?|kuwa|wtp|wss|cwss|chlorinators?)\b|\bindia\s+mark[a-z]*|"
                      r"\bh\.\s?p\.\s*(?:no\b|nos?\.?\s*[0-9]|[0-9]|installation|repair|boring|re-?bor))"),
    ("Electrical works", r"\b(?:street\s?lights?|street\s+lighting|lighting\s+arrangement|electricity\s+lines?|bus\s+bar)\b"),
    ("Facility services", NOT_A_BUILD + r"\b(?:security\s+guards?|housekeeping|catering|mess\s+management|canteen|refreshments?|caretaking)\b"),
)
LIVE_AFTER = (
    ("Road works", r"\b(?:roads|highways?)\b"),
    ("Transport services", r"\bhir(?:e|ing)\b[^,;]{0,40}\b(?:cars?|buses|bus|taxi|cab|jeep|tractors?|trucks?)\b"),
    ("Staffing", r"\bhir(?:e|ing)\b[^,;]{0,20}\b(?:labou?rs?|workers|staff)\b"),
    ("Electrical works", r"\b(?:lighting|lights?|electric\w*|kva?|dg\s+sets?|switchgear|cables?|moei|illumination|insulators?|"
                        r"[hl]\.?t\.?\s+(?:lines?|feeders?|poles?)|(?<![-/])(?:11|22|33|66|110|132|220|400)\s?kv|"
                        r"(?:electric|electrical|eb|rs\s+joist|octagonal)\s+poles?)\b"),
    ("Repair and maintenance", r"\b(?:special\s+repairs?|sr\s+to|repairs?|repairing|maintenance|amc|servicing|overhaul\w*|restoration|"
                               r"rewinding|marammat|roof\s+treatment)\b"),
    ("Waste management services", r"\b(?:sanitation|sweeping|resource\s+recovery|"
                                  r"(?:removal|lifting|clearance|disposal)\s+of\s+(?:construction\s+)?debris|debris\s+(?:removal|lifting|clearance)|"
                                  r"carcass(?:es)?|dead\s+(?:animals?|cattle|cows?|dogs?|buffalo(?:es)?))\b"),
    ("Technology", r"\b(?:cctv|server|network|biometric)\b"),
    ("Goods supply", r"\b(?:supply\s+of\s+(?:plants|valves|instruments|machinery)|rate\s+contracts?)\b"),
    ("Building works", r"\b(?:c/o|civil\s+works?|anganwadi|bhavan|bhawan|halls?|community\s+hall|compound\s+wall|brick\s+wall|quarters?|"
                       r"circuit\s+house|rest\s+house|inspection\s+bungalow|barracks?|revamping|temple|fencing|painting|plastering|"
                       r"flooring|nirman)\b"),
    # A title that opens with supply, procurement or purchase and names no work or service is a goods supply. Whole titles only:
    # "Supply of manpower", "supply and installation" and "purchase of land" are not, and a reference alone ("NIT No. 7") never is.
    ("Goods supply", SUPPLY),
)

class Refused(Exception):
    """The export is refused with a short reason: nothing is written, the last good edition stays."""


def categorize(title):
    """The label of a live title: LIVE_FIRST, then the archive LABELS, then LIVE_AFTER, else OTHER."""
    material = title + " "
    for rules in (LIVE_FIRST, LABELS, LIVE_AFTER):
        for label, pattern in rules:
            if re.search(pattern, material, re.I) and (rules is LABELS or len(words(title)) >= LIVE_MIN_WORDS):
                return label
    return OTHER


# L10.31 A title that names nothing is classified by the portal's own detail. Probe, 16 Dec, 24 details from eps, up, mp,
# wb, mah and dl: tenderCategory was always Works, Goods or Services; productCategory is sometimes wrong (a hostel
# renovation as "Civil Works - Bridges"), so only these coarse signals are trusted. First match wins.
OTHER_WORKS = "Other works"
OTHER_SERVICES = "Other services"
CLASSIFIED = (  # (label, tender_category or None for any, test(product, form)); all text is lowercase, "" when not stored
    ("Auction and fee collection", None, lambda product, form: form == "tender cum auction" or product.startswith("sale of")),
    ("Goods supply", "goods", lambda product, form: True),
    ("Electrical works", "works", lambda product, form: "electrical" in product or "solar" in product),
    ("Road works", "works", lambda product, form: product == "civil works - roads"),
    ("Water systems", "works", lambda product, form: "water" in product),
    (OTHER_WORKS, "works", lambda product, form: True),
    ("Repair and maintenance", "services", lambda product, form: product == "support/maintenance service"),
    (OTHER_SERVICES, "services", lambda product, form: True),
)


def classify(detail):
    """A label from the stored detail's tender_category, product_category and contract_form (never the title), or
    None. Used only when categorize(title) gave OTHER; the first CLASSIFIED row that matches wins."""
    category, product, form = (str(detail.get(k) or "").lower() for k in ("tender_category", "product_category", "contract_form"))
    for label, wanted, test in CLASSIFIED:
        if wanted in (None, category) and test(product, form):
            return label
    return None


def _instant(stamp):
    """A store stamp "2026-12-22T03:30:00Z" as an aware UTC datetime, or None."""
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def freshness(store, now):
    """{portal code: newest last_seen, capped at now} for the portals with an entry. Refused when a
    last_seen is no store stamp."""
    fresh = {}
    for code, rows in store.items():
        seen = [_instant(entry.get("last_seen") if isinstance(entry, dict) else None) for entry in rows.values()]
        if None in seen:
            raise Refused("last-seen-invalid")
        if seen:
            fresh[code] = min(max(seen), now)
    return fresh


def merged(entry):
    """The listing's (page) fields over the detail's, as gepnic_store.org_of prefers: the page is
    read again every round, the detail only once."""
    fields = entry["fields"]
    return fields.get("detail", {}) | fields.get("page", {})


# L04.01 Map.

def issuing_state(origin, buyer):
    """(state, note) for a GePNIC row, or (None, None) when neither the portal nor the buyer names one."""
    host = urlsplit(origin).hostname or ""
    state = PORTAL_STATES.get(host)
    if host in PORTAL_BODIES:
        return state, PORTAL_BODY_NOTE.format(state, PORTAL_BODIES[host])
    if state is not None:
        return state, PORTAL_STATE_NOTE.format(state)
    state = ORG_STATES.get(buyer)
    return (state, ORG_STATE_NOTE.format(state, buyer)) if state is not None else (None, None)


def pin_area(f):
    """(pincode, state, district or None, location or None) from the stored detail's fields `f` (never the page's),
    or None when it has no PIN that lies in one state."""
    pin = f.get("pincode")
    area = pin_areas.area(pin) if isinstance(pin, str) else None
    if area is None:
        return None
    place = f.get("location")
    place = " ".join(place.split()) if isinstance(place, str) and place.strip() else None
    return pin, area[0], area[1], place


def names_in(text, table):
    """The set of labels of `table` ({word tuple: label}, as pin_areas.districts gives) any key of which occurs in `text`
    as consecutive whole words, case ignored. A name inside a longer name of another label ("West Delhi" in
    "North West Delhi") does not count for its own label."""
    given, spans = words(text), []
    for spelling, label in table.items():
        size = len(spelling)
        for i in range(len(given) - size + 1) if size else ():
            if given[i:i + size] == spelling:
                spans.append((i, i + size, label))
    return {label for i, j, label in spans
            if not any(a <= i and j <= b and (a, b) != (i, j) and other != label for a, b, other in spans)}


def _has(given, phrase):
    """Whether the word tuple `phrase` occurs in the word tuple `given` as consecutive words."""
    n = len(phrase)
    return any(given[i:i + n] == phrase for i in range(len(given) - n + 1))


def district_of_root(state, root):
    """L10.25: (district, note) when the root organisation `root` is a local body of one district of `state`, else (None, None).
    It needs a local-body marker (or "RDD-CEO-"), then takes LOCAL_BODIES' district for its name words, else the one district
    of the state the name holds; two districts, none, or a state of NO_ROOT_DISTRICT give none."""
    if not isinstance(root, str) or state in NO_ROOT_DISTRICT:
        return None, None
    given = words(root)
    if given[:2] != RDD_CEO and not any(_has(given, m) for m in LOCAL_BODY_MARKERS):
        return None, None
    listed = {label for (s, name), label in LOCAL_BODIES.items() if s == state and _has(given, name)}
    if not listed:
        listed = names_in(root, pin_areas.districts(state))
    if len(listed) == 1:
        (label,) = listed
        return label, DISTRICT_ROOT_NOTE.format(label, root)
    return None, None


def district_of_wb_body(state, text):
    """L10.25: (district, note) when `text` is exactly an urban local body of West Bengal (live/wb_ulbs.py), else (None, None)."""
    if state == "West Bengal" and isinstance(text, str):
        label, _ = wb_ulbs.district_of_body(text)
        if label is not None:
            return label, WB_BODY_NOTE.format(label, text)
    return None, None


def district_named(state, title, office, root=None):
    """L10.18: (district, note) of `state` that the issuing `office` (None when the chain is only the root) names, else
    L10.25 the root organisation's (West Bengal's urban local body in the office, else in the root, then district_of_root),
    else that the `title` names, or (None, None). A text that names two or more districts of the state gives none;
    TITLE_UNSAFE names are not taken from the title."""
    table = pin_areas.districts(state)
    found = names_in(office, table) if office is not None else set()
    if len(found) == 1:
        (label,) = found
        return label, DISTRICT_OFFICE_NOTE.format(label, office)
    for text in (office, root):
        label, note = district_of_wb_body(state, text) if text is office else district_of_root(state, text)
        if label is None and text is root:
            label, note = district_of_wb_body(state, root)
        if label is not None:
            return label, note
    found = names_in(title, table) - TITLE_UNSAFE.get(state, frozenset())
    if len(found) == 1:
        (label,) = found
        return label, DISTRICT_TITLE_NOTE.format(label)
    return None, None


def worksite(lot, state, note, f, title="", office=None, root=None):
    """L10.13: set the lot's state and its note (state, note from issuing_state, or None, None), then the PIN's district.
    A state the portal or buyer names is kept; the work item's PIN gives the state only when none is named,
    and a district only when its state is the lot's. Nothing is added for no PIN, an unknown PIN or a PIN in
    another state. L10.18: with a state and no PIN district, the district the issuing office or the title names;
    L10.25: between them, the root organisation `root` (chain[0]) when it is a local body of one district."""
    found = pin_area(f)
    if state is None and found is not None:
        pin, state, _, place = found
        note = PIN_STATE_NOTE.format(state, pin, f' (location "{place}")' if place else "", state)
    if state is not None:
        lot["state"] = state
        lot["notes"].append(note)
        if found is not None and found[1] == state and found[2] is not None:
            lot["district"] = found[2]
            lot["notes"].append(PIN_DISTRICT_NOTE.format(found[2], found[0]))
        else:
            district, named = district_named(state, title, office, root)
            if district is not None:
                lot["district"] = district
                lot["notes"].append(named)


def values(lot, f):
    """L10.03: from the stored detail's fields `f` (never the page's), the estimate, the EMD and the fees a stored detail carries, as lot fields and notes after
    the existing ones, in the order estimate, fees, exemption. An amount the site would refuse is left
    out. Nothing is added for a row stored without them."""
    from live.eproc2_export import EXEMPT_NOTE, indian  # here: that module imports this one
    if "estimate" in f and _estimate_valid(f["estimate"]):
        lot.update(estimate_fields(f["estimate"], ESTIMATE_NOTE, lot["notes"]))
    if "emd" in f and _estimate_valid(f["emd"]):
        lot["emd"] = f["emd"]
    parts = [f"{label} ₹{indian(f[key])}" for key, label in (("fee", "tender fee"), ("processing", "processing fee"))
             if type(f.get(key)) is int and f[key] >= 0]
    exempt = EXEMPT_NOTE if f.get("emd_exempt") is True else ""
    if parts:
        text = " + ".join(parts)
        lot["notes"].append(FEES_NOTE.format(text[0].upper() + text[1:]) + exempt)
    elif exempt:
        lot["notes"].append(exempt.strip())


def documents(lot, f):
    """L10.23: from the stored detail's fields `f`, the one documents note (last, after the fee notes) listing each stored
    document as "{description} ({name}, {EXT}, {size})", in stored order; names and sizes only, never a link. EXT is the
    upper-case extension of the name (left out when it has none), the size as eproc2_export.size_text words it, from
    KB. A stored detail without documents adds nothing."""
    from live.eproc2_export import size_text  # here: that module imports this one
    docs = f.get("documents")
    if not docs:
        return
    parts = []
    for kind, description, name, size in docs:
        ext = name.rsplit(".", 1)[1].upper() if re.fullmatch(r".*\.[A-Za-z0-9]{1,5}", name) else None
        detail = ", ".join([name] + ([ext] if ext else []) + [size_text(None if size is None else round(size * 1024))])
        parts.append(f"{description} ({detail})" if description else detail)
    lot["notes"].append(GEPNIC_DOCS_NOTE.format("; ".join(parts)) + (DOCS_BLOCKED if f.get("documents_blocked") is True else ""))


TERMS_NOTE = "Terms as published on the portal: {}."  # L10.35
ANY_CLASS = ("others", "other", "general", "all")  # a contractor class that names no restriction


def _plural(n, one, many):
    return f"{n} {one}" if n == 1 else f"{n} {many}"


def terms(lot, f):
    """L10.35: from the stored detail's fields `f`, at most one note of the coded terms the portal printed, in the order
    tender type, covers, payment mode, work period, bid validity, contractor class (not a general one), pre-bid meeting
    (in IST) and corrigenda issued (only one or more). Each part only when stored; no parts, no note."""
    parts = []
    if f.get("tender_type"):
        parts.append(f["tender_type"])
    if f.get("covers"):
        parts.append(_plural(f["covers"], "cover", "covers"))
    if f.get("payment_mode"):
        parts.append(f"{f['payment_mode']} payment of fees")
    if f.get("work_days"):
        parts.append("work period " + _plural(f["work_days"], "day", "days"))
    if f.get("bid_validity_days"):
        parts.append("bid validity " + _plural(f["bid_validity_days"], "day", "days"))
    if f.get("contractor_class") and f["contractor_class"].lower() not in ANY_CLASS:
        parts.append(f"contractor class {f['contractor_class']}")
    if f.get("prebid_meeting"):
        at = _instant(f["prebid_meeting"]).astimezone(IST)
        parts.append(f"pre-bid meeting {at.day} {at:%b %Y}, {at.hour % 12 or 12}:{at:%M} {'AM' if at.hour < 12 else 'PM'} IST")
    if f.get("corrigenda"):
        parts.append(_plural(f["corrigenda"], "corrigendum", "corrigenda") + " issued")
    if parts:
        lot["notes"].append(TERMS_NOTE.format("; ".join(parts)))


def to_tender(code, origin, tender_id, entry):
    """One stored row as a Tender record (lib/catalogue.ts). It never carries a city; the state is the
    issuing state (L10.01), else the state of the detail's PIN code, and the district is the PIN's (L10.13),
    each with a note that names its basis."""
    f = merged(entry)
    title, chain, reference = f["title"], f["org_chain"], f.get("reference") or tender_id
    deadline = _instant(f["closing"]).astimezone(IST).strftime("%Y-%m-%dT%H:%M")
    lot = {"id": "notice", "title": title, "deadline": deadline,
           "timeZone": "IST", "evidence": [], "changes": [], "notes": [NOTE.format(tender_id)],
           "aliases": list(dict.fromkeys((tender_id, reference)))}
    detail = entry["fields"].get("detail", {})
    category = categorize(title)
    if category == OTHER:
        category = classify(detail) or OTHER
    record = {"id": f"gepnic-{code}-{tender_id}", "reference": reference, "title": title, "buyer": chain[0],
              "category": category, "source": origin + "/",
              "checked": _instant(entry["last_seen"]).isoformat(), "lots": [lot]}
    if len(chain) > 1:
        record["division"] = chain[-1]
    worksite(lot, *issuing_state(origin, chain[0]), detail, title, record.get("division"), chain[0])
    values(lot, detail)
    terms(lot, detail)
    documents(lot, detail)
    if f.get("published"):
        record["issued"] = _instant(f["published"]).astimezone(IST).date().isoformat()
    return record


def _buyer(value):
    return (isinstance(value, str) and value != "" and value == value.strip(_JS_SPACE) == value.strip()
            and len(value.encode("utf-16-le")) // 2 <= BUYER_LIMIT and not _CONTROL.search(value))


def _row_refusal(record):
    """A mapped row the site would refuse for its id or buyer is refused alone."""
    return "id-invalid" if not _ID.fullmatch(record["id"]) else None if _buyer(record["buyer"]) else "buyer-invalid"


# L04.02 Select.

def exclusion(entry, origin, now):
    """Why a stored row is not exported at `now`, or None. Precision beats recall."""
    f = merged(entry)
    if entry["not_listed_since"] is not None:
        return "absent"
    if any(_WITHDRAWN.search(f.get(key) or "") for key in ("status", "stage")):
        return "withdrawn"
    if (f.get("status") or "Published").strip().casefold() != "published":
        return "not-published"
    if not (f.get("title") or "").strip():
        return "missing-title"
    if not f.get("org_chain"):
        return "missing-buyer"
    if not f.get("closing"):
        return "missing-closing"
    for key in ("closing", "published"):
        if f.get(key) is not None and _instant(f[key]) is None:
            return key + "-invalid"
    closing, published = _instant(f["closing"]), _instant(f.get("published"))
    if published is not None and closing < published:
        return "closes-before-published"
    if published is not None and published > now:
        return "published-in-future"
    if closing <= now:
        return "closed"
    return "no-origin" if origin is None else None


def select(store, origins, now):
    """(records sorted by (deadline, id), {reason: count}) for the rows open at `now`."""
    records, excluded = [], Counter()
    fresh = freshness(store, now)
    for code in sorted(store):
        old = code in fresh and fresh[code] < now - PORTAL_MAX_AGE
        for tender_id, entry in sorted(store[code].items()):
            reason = "portal-not-recent" if old else exclusion(entry, origins.get(code), now)
            record = None if reason else to_tender(code, origins[code], tender_id, entry)
            reason = reason or _row_refusal(record)
            if reason:
                excluded[reason] += 1
            else:
                records.append(record)
    records.sort(key=lambda r: (r["lots"][0]["deadline"], r["id"]))
    return records, dict(sorted(excluded.items()))


# L04.03 Write.

def _day(value):
    try:
        return bool(_DAY.fullmatch(value)) and value[:4] != "0000" and date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def _url(value):
    """Stricter than WHATWG new URL(): http(s), a plain DNS name whose last label is not a number,
    an optional port of 0-65535, no credentials, and no whitespace or control character anywhere."""
    if not isinstance(value, str) or re.search(r"[\x00-\x20\x7f]", value):
        return False
    try:
        parts = urlsplit(value)
        parts.port  # ValueError for a port that is not 0-65535
    except ValueError:
        return False
    host = parts.netloc.partition(":")[0].lower()
    return (parts.scheme in ("http", "https") and "@" not in parts.netloc and _HOST.fullmatch(host) is not None
            and _NUMBER.fullmatch(host.rpartition(".")[2]) is None)


def _instant_text(value):
    try:
        return datetime.fromisoformat(value).tzinfo is not None
    except (TypeError, ValueError):
        return False


def estimate_fields(value, note, notes):
    """L10.29 {"estimate": value} with `note` appended to `notes`, or {} with PLACEHOLDER_NOTE for a placeholder."""
    if value < ESTIMATE_FLOOR:
        notes.append(PLACEHOLDER_NOTE.format(value))
        return {}
    notes.append(note)
    return {"estimate": value}


def _estimate_valid(value):
    """A whole number of rupees from 0 to 10**12 (lib/search.ts: finite and not negative)."""
    return type(value) is int and 0 <= value <= 10 ** 12


def _district_valid(lot):
    """No district, or a trimmed, non-empty one of at most DISTRICT_LIMIT characters without control characters, with a state."""
    if "district" not in lot:
        return True
    value = lot["district"]
    return (isinstance(value, str) and value != "" and value == value.strip(_JS_SPACE) == value.strip()
            and len(value) <= DISTRICT_LIMIT and not _CONTROL.search(value)
            and isinstance(lot.get("state"), str) and lot["state"] in STATES)


def _lot_valid(lot):
    evidence, changes, deadline = lot.get("evidence"), lot.get("changes"), lot.get("deadline")
    if not (set(lot) <= _LOT_KEYS and isinstance(evidence, list) and isinstance(changes, list)
            and all(isinstance(change, dict) for change in changes)):
        return False
    links = evidence + [change.get("evidence") for change in changes]
    return (isinstance(lot.get("id"), str) and lot["id"] != "" and isinstance(lot.get("title"), str)
            and lot.get("timeZone", "IST") == "IST" and ("state" not in lot or (isinstance(lot["state"], str) and lot["state"] in STATES))
            and _district_valid(lot)
            and _estimate_valid(lot.get("estimate", 0)) and _estimate_valid(lot.get("emd", 0)) and all(isinstance(e, dict) and _url(e.get("url")) for e in links)
            and ("deadline" not in lot or (isinstance(deadline, str) and _day(deadline[:10])
                                           and _LOCAL.fullmatch(deadline) is not None)))


def valid(t):
    """True when a record passes validate() in lib/search.ts and has only the fields we write."""
    if not isinstance(t, dict):
        return False
    lots = t.get("lots")
    return (set(t) <= _TENDER_KEYS and isinstance(t.get("id"), str)
            and _ID.fullmatch(t["id"]) is not None and isinstance(lots, list) and lots != []
            and all(isinstance(t.get(k), str) and t[k] != "" for k in ("title", "reference", "category"))
            and _buyer(t.get("buyer")) and ("issued" not in t or _day(t["issued"])) and _url(t.get("source"))
            and _instant_text(t.get("checked"))
            and ("division" not in t or (isinstance(t["division"], str) and t["division"].strip(_JS_SPACE) != ""))
            and all(isinstance(lot, dict) and _lot_valid(lot) for lot in lots)
            and len({lot["id"] for lot in lots}) == len(lots))


def render(records):
    """The canonical edition bytes ([] when no row is open), or Refused."""
    if len({r["id"] for r in records}) != len(records) or not all(map(valid, records)):
        raise Refused("record-invalid")
    payload = st.canon(records)
    if len(payload) > LIMIT:
        raise Refused("edition-too-large")
    return payload


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_atomic(path, data):
    """A temp file in the same directory, fsynced, then renamed over `path`."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".gepnic-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), 0o644)  # the site may run as another user
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    _sync_dir(path.parent)


def stale_after(now):
    """From this instant the site must stop serving the edition: CAP after the export, whatever the
    deadlines, since the site drops each lot at its own. Raises OverflowError near year 9999."""
    return now.replace(microsecond=0) + CAP


def _kept(root, digest, name, count, generated, until):
    """True when current.json is a manifest the site accepts that names this edition with exactly
    this generated_at and stale_after. Anything else, an older or damaged manifest included, is
    rewritten."""
    try:
        m = json.loads((root / "current.json").read_bytes())
        return (set(m) == _MANIFEST_KEYS and (m["edition"], m["file"], m["count"]) == (digest, name, count)
                and m["generated_at"] == generated.strftime(STAMP) and m["stale_after"] == until.strftime(STAMP))
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _bytes(path):
    try:
        return path.read_bytes()
    except OSError:
        return None


def prune(root, current):
    """Keep the current edition and the newest other regular edition files, KEEP in all, and
    remove temp files older than TMP_AGE. Best effort."""
    try:
        entries = [(p, p.lstat()) for p in root.iterdir()]
        others = sorted(((st_.st_mtime_ns, p.name, p) for p, st_ in entries if stat.S_ISREG(st_.st_mode)
                         and EDITION.fullmatch(p.name) and p.name != current), reverse=True)
        old = [p for p, st_ in entries if stat.S_ISREG(st_.st_mode) and p.name.startswith(".gepnic-")
               and p.name.endswith(".tmp") and st_.st_mtime < time.time() - TMP_AGE]
        for path in [p for *_, p in others[KEEP - 1:]] + old:
            path.unlink(missing_ok=True)
    except OSError:
        pass  # the next write prunes again


def publish(root, payload, records, generated):
    """(sha256, changed). Writes the edition unless it is already in place, then current.json,
    unless the manifest can be kept."""
    digest, count = sha256(payload).hexdigest(), len(records)
    name = f"gepnic-{digest[:16]}.json"
    until = stale_after(generated)  # before any write: it can overflow
    in_place = _bytes(root / name) == payload
    if in_place and _kept(root, digest, name, count, generated, until):
        return digest, False
    if not in_place:
        write_atomic(root / name, payload)
    write_atomic(root / "current.json", st.canon(
        {"count": count, "edition": digest, "file": name, "generated_at": generated.strftime(STAMP),
         "stale_after": until.strftime(STAMP)}))
    prune(root, name)
    return digest, True


def _state(state_dir):
    """The store and the origins, read successfully, or Refused."""
    state = Path(state_dir)
    if not state.is_dir():
        raise Refused("state-dir-missing")
    if not all((state / name).exists() for name in ("store.json", "portals.json")):
        raise Refused("store-missing")
    try:
        store, portals = st.load(state / "store.json", "store"), st.load(state / "portals.json", "portals")
    except st.Corrupt:
        raise Refused("state-corrupt") from None
    return store, portals.get("origins", {})


def export(state_dir, editions_dir, now):
    """Export once. Returns (exit code, summary of counts)."""
    summary = dict(status="refused", exported=0, excluded={}, edition=None, changed=False)
    try:
        root = Path(editions_dir)
        if not root.is_dir():
            raise Refused("editions-dir-missing")
        store, origins = _state(state_dir)
        records, summary["excluded"] = select(store, origins, now)
        generated = max(freshness(store, now).values(), default=now)
        summary["edition"], summary["changed"] = publish(root, render(records), records, generated)
        summary["generated_at"] = generated.strftime(STAMP)
        stale = stale_after(generated) <= now
    except Refused as refused:
        return 2, summary | {"reasons": [refused.args[0]]}
    except OverflowError:  # a date that leaves the calendar once converted
        return 2, summary | {"reasons": ["date-out-of-range"]}
    except OSError:
        return 3, summary | {"status": "io-error"}
    status = "stale" if stale else "written" if summary["changed"] else "unchanged"
    return 0, summary | {"status": status, "exported": len(records)}


# L04.05 Entry.

def _now(value):
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None:
            raise argparse.ArgumentTypeError("give an offset, such as Z or +05:30")
        return instant.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError("not an ISO instant within the calendar") from None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gepnic_export", description="Export open GePNIC tenders as a live edition.")
    ap.add_argument("--state-dir", required=True, help="the L03 state directory (read only)")
    ap.add_argument("--editions-dir", required=True, help="CONTRACT_EDITIONS_DIR of the site")
    ap.add_argument("--now", type=_now, help="the export instant, ISO with an offset (default: now)")
    args = ap.parse_args(argv)
    now = args.now or datetime.now(timezone.utc).replace(microsecond=0)
    code, summary = export(args.state_dir, args.editions_dir, now)
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
