"""Classify one parsed live listing or detail item. Prefer review to a false invitation.

A thin live-stage layer over the offline classifiers: taxonomy for the
procurement scope, awards, documents, sector and cancellation wording for
exact issuer labels, the district and state-portal readers as independent
vetoes, detail for submission and category labels, and linking and identity
for parent references. It adds only the cues the live stage needs. It never
fetches, never changes its input and writes only to a register the caller
passes to admit().
"""
from copy import deepcopy
from dataclasses import fields as row_fields, is_dataclass
from html import unescape
import json
import re
import sys
from unicodedata import category, normalize

from awards.reader import _KINDS as AWARD_LABELS
from cancellations.evidence import _classify as order_wording
from detail.values import interpret
from district.notices import classify as district_label
from documents.classify import TITLES as HEADINGS
from identity.model import comparison, encode, key
from lifecycle.window import instant
from linking.evidence import literal
from policy.model import fields, require
from sector.notice import _CLASSES as TRANSACTIONS, _STAGES as STAGES
from state_portals.listings import _category as state_label
from taxonomy.rules import path, read_scope

KINDS = ("invitation", "award", "auction_sale", "eoi", "prequalification_result",
         "corrigendum", "cancellation", "unknown_review")
CATEGORIES = ("works", "goods", "services", "unknown")
SUBMISSIONS = ("online", "sealed", "both", "conflict_review")
OPEN = ("invitation", "eoi")  # The only kinds a purchase register may hold.
_NEGATIVE = frozenset(("award", "auction_sale", "prequalification_result", "corrigendum",
                       "cancellation"))
_TEXT = {"title": 2048, "notice_type": 512, "reference": 256, "issuer": 512,
         "category": 256, "submission": 16384}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Every format (Cf) character: soft hyphens, zero-width joiners and spaces, bidi marks.
_HIDDEN = dict.fromkeys(c for c in range(sys.maxunicode + 1) if category(chr(c)) == "Cf")
_DASHES = re.compile("[\u2010-\u2015\u2212]")


def _unweb(value):
    """Undo web flattening: entities, no-break spaces, format characters and dash variants."""
    text = normalize("NFKC", unescape(value or "")).translate(_HIDDEN)
    return _DASHES.sub("-", text)


def _clean(value):
    return " ".join(_unweb(value).casefold().split())


def _rx(*patterns):
    return re.compile("|".join("(?:%s)" % normalize("NFKC", p) for p in patterns))


# Printed cues. Devanagari has no reliable \b, so Hindi cues are plain substrings.
_CUES = (
    ("award", _rx(
        r"\bletters? of (?:acceptance|award|intent|allotment)\b", r"\b(?:loa|loi|aoc)\b",
        r"\bl\.o\.[ai]\b", r"\bnotices? of intent\b", r"\bkary(?:a|aa)?[- ]?a?desh\b",
        r"(?<![\w./])w ?[./] ?o\b", r"\bwork-?orders?\b", r"\bwo\.? ?(?:no|number)\b",
        r"\baward(?:ed)? of (?:the )?(?:contract|work|tender|bid|order)s?\b",
        r"\b(?:contract|work|tender|bid|order)s? (?:is |are |has been |have been |was |were )?awarded\b",
        r"\bawarded to\b", r"\b(?:notification|notice|letter) of award\b",
        r"\baward (?:notice|notification|letter)s?\b", r"\b(?:work|supply|purchase) orders?\b",
        r"\b(?:tender|bid|e-?tender|nit|quotation|financial|price|commercial|final)(?: bid)? results?\b",
        r"\bresults? (?:of|for) (?:the )?(?:e-?)?(?:tender|bid|nit|quotation|financial|price|commercial)",
        r"\b(?:successful|selected|winning) (?:bidder|tenderer|vendor|firm|agency|contractor)s?\b",
        r"\b(?:contract|tender|bid|rate|offer)s? (?:is |are |has been |have been |was |were )?"
        r"(?:finali[sz]ed|concluded|approved|accepted|executed|signed)\b",
        r"\ballot(?:ment|ted) of (?:the )?(?:work|contract|tender)s?\b", r"\bl-?1\b",
        r"\bcomparative statements?\b", r"\bacceptance (?:of (?:the )?(?:tender|bid|offer)s?|letter)\b",
        r"\bcontracts? (?:is |are |has been |have been |was |were )?generated\b",
        r"\b(?:po|orders?) (?:is |are |has been |have been |was |were )?(?:issued|placed)\b",
        r"\b(?:work|contract|tender)s? (?:is |are |has been |have been |was |were )?allott?ed\b",
        r"\ballott?ed to\b", r"\ballotment (?:letter|order)s?\b",
        r"\bagreements? (?:is |are |has been |have been |was |were )?(?:signed|executed)\b",
        r"\b(?:tender|bid|contract|rate)s? finali[sz]ation\b",
        r"\bfinali[sz]ation of (?:the )?(?:tender|bid|contract|rate)s?\b",
        # Wording a few words apart: "rate contract for supply of cement concluded".
        r"\b(?:contract|agreement)s?(?: \S+){1,8}? (?:concluded|finali[sz]ed|executed|signed)\b",
        r"\b(?:tender|bid|purchase|procurement) decisions?\b",
        r"\bdecisions? (?:on|of) (?:the )?(?:tender|bid)s?\b",
        r"\b(?:contract|work|order|tender)s? (?:is |are |has been |have been |was |were )?given to\b",
        r"\b(?:agency|agencies|firms?|vendors?|contractors?|bidders?|consultants?|party|parties) "
        r"(?:is |are |has been |have been |was |were )?(?:selected|finali[sz]ed|appointed|engaged)\b",
        r"\bwinners?\b", r"\blowest (?:bidder|tenderer|bid|offer)s?\b", r"\bdeclared successful\b",
        r"\bresults? (?:is |are |has been |have been )?declared\b", r"\baward(?:s|ed)?\b",
        r"कार्यादेश", r"कार्य आदेश", r"आपूर्ति आदेश", r"क्रय आदेश", r"निविदा परिणाम",
        r"परिणाम घोषित", r"स्वीकृति[- ]?पत्र", r"आशय[- ]?पत्र", r"निविदा स्वीकृत",
        r"(?:निविदा|टेंडर)(?: का)? परिणाम", r"वर्क ?ऑर्डर", r"अवार्ड", r"एवार्ड", r"कार्य सौंपा",
        r"ठेका दिया", r"अनुबंध", r"आवंटन[- ]?पत्र",
        r"सफल (?:निविदादाता|बोलीदाता)", r"(?:कार्य|अनुबंध|ठेका) आवंटित", r"एल-? ?1",
        r"आदेश जारी", r"अनुबंध प्रदान")),
    ("cancellation", _rx(
        r"\bcanc(?:el|le)\w*", r"\bwithdraw(?:n|al)\b", r"\bannul(?:led|ment)\b",
        r"\bterminat(?:ed|ion)\b", r"\breject(?:ed|ion)\b", r"\bvoid\b", r"\brevoked\b",
        r"\bstayed\b", r"\bclosed\b(?! (?:circuit|drains?|conduits?|loop))", r"\bexpired\b",
        r"\bscrapped\b", r"\bdropped\b", r"\binactive\b", r"\barchived\b", r"\babandoned\b",
        r"रद्द", r"(?<![\u0900-\u097f])रद(?![\u0900-\u097f])", r"निरस्त", r"खारिज", r"अस्वीकृत",
        r"निविदा वापस", r"निविदा समाप्त")),
    # Explicit sale or highest-bid wording. "Sale of tender documents" sells nothing.
    ("auction_sale", _rx(
        r"\b(?:e-?)?auction(?:s|ed|ing)?\b", r"\bscrap sale\b",
        r"\b(?:sale|disposal) of (?:[\w.&/-]+ ){0,4}scrap\b",
        r"\bsale of\b(?! (?:the )?(?:e-? ?)?(?:tender|bid|nit)s? (?:documents?|forms?|papers?)\b)",
        r"\b(?:open )?bids? for sale\b", r"\bfor sale\b",
        r"\b(?:highest|h-?1) (?:bidder|bid|offer|tenderer|quote|rate|price|party)s?\b",
        r"\bupset price\b", r"\breserve price\b", r"नीलामी", r"लिलाव", r"कबाड़", r"बिक्री", r"विक्रय",
        r"(?:उच्चतम|अधिकतम) (?:बोली|बोलीदाता)", r"\bsold\b", r"\bscraps? (?:disposal|sale|auction)\b",
        r"(?<!document )(?<!documents )(?<!form )(?<!forms )\bsales?\b"
        r"(?! tax| of (?:the )?(?:e-? ?)?(?:tender|bid|nit)s? (?:documents?|forms?|papers?)\b)")),
    # Leases, licences, settlements and disposals earn revenue. Without explicit
    # sale wording a person decides what they are; they never open a purchase.
    ("revenue", _rx(
        r"\blease of\b", r"\bleas(?:e|ing) out\b", r"\bon lease\b", r"\bletting out\b",
        r"\blicen[cs](?:e|ing) (?:of|for)\b", r"\bsettlement of\b", r"\bdisposal of\b",
        r"\bcollection of (?:the )?(?:tolls?|parking(?: fees?| charges)?|fees?|user (?:fees?|charges)|"
        r"entry fees?|market fees?|rent)\b", r"\b(?:toll|parking|fee) collection\b",
        r"\ballotment of (?:the )?(?:shops?|spaces?|kiosks?|stalls?|plots?|premises|counters?|land)\b",
        r"(?:टोल|पार्किंग|शुल्क) (?:की )?वसूली", r"दुकान(?:ों)? (?:का |की |के )?आवंटन",
        r"पट्टा", r"पट्टे", r"बंदोबस्त", r"बन्दोबस्त", r"निस्तारण", r"निपटान")),
    # Stage results: shortlists, qualified bidders, evaluations and bids already opened.
    ("prequalification_result", _rx(
        r"\bshort-? ?list(?:s|ed|ing)?\b", r"\bpre-? ?qualified\b", r"\bempanell?ment lists?\b",
        r"\b(?:eligible|qualified) (?:bidders|tenderers|applicants|firms|agencies)\b",
        r"\btechnically (?:qualified|responsive|accepted)\b",
        r"\b(?:technical|financial|commercial|bid|tender) evaluation\b",
        r"\bevaluation of (?:the )?(?:eois?|expressions? of interest|bids?|tenders?|responses|"
        r"proposals?|applications?|offers?|quotations?)\b",
        r"\bresults? of (?:the )?(?:technical |financial |bid |tender )?evaluation\b",
        r"\b(?:list|names?|details) of (?:the )?(?:pre-? ?qualified|qualified|technically "
        r"(?:qualified|responsive)|eligible|empanell?ed|selected) (?:bidders|firms|agencies|"
        r"applicants|contractors|vendors|consultants|parties|tenderers)\b",
        r"\b(?:pre-? ?qualified|technically (?:qualified|responsive|accepted)|empanell?ed) "
        r"(?:bidders|firms|agencies|applicants|contractors|vendors|consultants|parties|tenderers)\b",
        r"\b(?:pre-? ?qualification|pq|eoi|technical evaluation|empanelment) (?:results?|outcome)\b",
        r"\bresults? of (?:the )?(?:pre-? ?qualification|pq|eoi|expression of interest|"
        r"technical evaluation|empanelment)\b",
        r"\b(?:financial|price|commercial) (?:bids?|offers?|proposals?) (?:\w+ ){0,4}"
        r"(?:pre-? ?qualified|qualified|short-? ?listed|eligible|empanell?ed)\b",
        # A stage already reached: "technical bid opened" (not "bids will be opened").
        r"\b(?:bids?|tenders?|offers?|covers?|envelopes?|packets?) (?:is |are |has been |have been |"
        r"was |were )?opened\b",
        r"शॉर्टलिस्ट", r"चयनित (?:फर्म|निविदादाता|एजेंसी|आवेदक)", r"योग्य (?:निविदादाता|फर्म|आवेदक)",
        r"पूर्व[- ]?अर्हता परिणाम")),
    ("eoi", _rx(
        r"\bexpressions? of interest\b", r"\beois?\b", r"\be\.o\.i\b",
        r"\brequest for (?:qualification|expressions? of interest|empanelment)\b",
        r"\bpre-? ?qualification (?:of|for|notice|documents?|applications?)\b",
        r"\b(?:invitation|request|call) for pre-? ?qualification\b",
        r"\bpq (?:notice|documents?|applications?)\b", r"\bempanel(?:l)?ment\b",
        r"\b(?:registration|enlistment) of (?:contractors|vendors|suppliers|firms|agencies)\b",
        r"अभिरुचि की अभिव्यक्ति", r"रुचि की अभिव्यक्ति", r"ईओआई", r"पूर्व[- ]?अर्हता")),
    ("corrigendum", _rx(
        r"\bcorrigend(?:um|a)\b", r"\baddend(?:um|a)\b", r"\bamendments?\b", r"\berrat(?:um|a)\b",
        r"\bextension of (?:the )?(?:(?:last|due|closing|submission|bid|tender|opening) )*"
        r"(?:date|time|deadline|period)s?\b",
        r"\b(?:date|deadline|time)s? (?:is |are |has been |have been )?(?:extended|postponed|"
        r"rescheduled|preponed)\b", r"\bpostpone(?:d|ment)\b",
        r"\brevised\b", r"\bre-? ?(?:issued?|published)\b",
        r"\b(?:(?:last|closing|due|submission) )?dates? extension\b",
        r"शुद्धि[- ]?पत्र", r"संशोधन", r"परिशिष्ट", r"तिथि (?:में )?विस्तार", r"स्थगित")),
    # Only a positive invitation counts. A bare "tender", "bid" or "निविदा" opens nothing.
    ("invitation", _rx(
        r"(?<!re-)(?<!re )(?<!re)\b(?:e-? ?)?ni[tb]\b", r"\bifb\b", r"\bnotice inviting\b",
        r"\binvit(?:es?|ing)(?: \S+){0,4}? (?:e-?)?(?:tenders?|bids?|quotations?|offers?|proposals?)\b",
        r"\b(?:e-?)?(?:tenders?|bids?|quotations?|offers?|proposals?) (?:are |is )?(?:hereby )?invited\b",
        r"\binvitation (?:to|for|of) (?:e-?)?(?:tenders?|bids?|quotations?|offers?|proposals?)\b",
        r"\b(?:e-? ?|re-?)?tenders? (?:for|notice|enquiry)\b", r"\brfp\b", r"\brfq\b",
        r"\brequest for (?:proposals?|quotations?|bids?)\b",
        r"निविदा (?:आमंत्रण|आमन्त्रण|सूचना)", r"ई-? ?निविदा",
        r"(?:निविदा|निविदाएं|निविदाएँ|दरपत्र|कोटेशन) आमंत्रित")),
    # Weaker invitation wording. It opens a notice only beside a work-type subject.
    ("invitation_weak", _rx(
        r"\bapplications? (?:are |is )?(?:hereby )?invited\b", r"\bquotations? for\b",
        r"\b(?:e-? ?)?tenders? (?:no|nos|id|ref|reference|number)\b", r"\bre-? ?tenders?\b",
        r"\bre-? ?invited\b", r"\bre-? ?ni[tb]\b",
        r"^(?:e-? ?|re-? ?)?tenders?(?: notice)?(?= ?[-:|])",  # "Tender - Construction of Road"
        r"आमंत्रण निविदा", r"ई-? ?टेंडर",  # "टेंडर सूचना" opens through the टेंडर token.
        r"(?<![\u0900-\u097f])टेंडर(?![\u0900-\u097f])")),
    # Status words in any position. They name no kind, so a person decides. ("निरस्त" and
    # "स्थगित" are already cancellation and corrigendum words.)
    ("status", _rx(
        r"\boutcomes?\b", r"\blowest\b", r"\bfinali[sz]ation\b", r"\bevaluation reports?\b",
        r"\bunder (?:evaluation|process|consideration)\b", r"\bin progress\b", r"\bdone\b",
        r"\bcomplet(?:e|ion)\b(?! (?:period|time)s?\b)", r"\bfinal lists?\b",
        r"\blists? of (?:the )?(?:bidders|tenderers|suppliers)\b", r"\b(?:bidders?|suppliers?) lists?\b",
        r"\bno further action\b", r"\babeyance\b", r"\bw\.? ?e\.? ?f\b", r"\bnull\b",
        # Status nouns that end a title: "Tender for Road final".
        r"\b(?:rate contracts?|agreement|final|status|evaluation|comparative|scrap|close|hold|wo|w\.o|po|"
        r"p\.o)\W{0,3}$",
        r"सम्पन्न", r"संपन्न", r"(?<![\u0900-\u097f])बंद(?![\u0900-\u097f])", r"समाप्त", r"आवंटित",
        r"(?<![\u0900-\u097f])पूर्ण(?![\u0900-\u097f])", r"चयनित", r"अंतिम सूची",
        r"मूल्यांकन")),
)
_INVITING = frozenset(("invitation", "invitation_weak"))
# Work-type subjects. A subject phrase starts with one of these words; Hindi puts
# the noun last ("सड़क निर्माण"), so a Hindi subject may hold it anywhere.
_SUBJECT_WORDS = (r"construction|supply|repairs?|maintenance|providing|procurement|purchase|hiring|"
                  r"installation|renovation|development|works|services|improvement|widening|"
                  r"strengthening|upgradation|laying|painting|cleaning|transportation|consultancy|"
                  r"design|operation")
_SUBJECT = _rx(r"\b(?:%s)\b" % _SUBJECT_WORDS, r"निर्माण", r"आपूर्ति", r"मरम्मत", r"रखरखाव")
_SUBJECT_START = _rx(r"^(?:(?:for|the|of) )*(?:%s)\b" % _SUBJECT_WORDS)
_HINDI_SUBJECT = _rx(r"निर्माण", r"आपूर्ति", r"मरम्मत", r"रखरखाव")
_PLACE = _rx(r"^(?:at|near|ward|village|vill|gram|block|tehsil|taluka?|mandal|district|dist|zone|"
             r"division|sub-?division|circle|sector|panchayat|mohalla|colony|town|city)\b",
             r"^(?:ग्राम|गांव|गाँव|वार्ड|जिला|जनपद|प्रखंड|प्रखण्ड|ब्लॉक|तहसील|पंचायत|नगर|मोहल्ला)")
_NUMBER_WORDS = frozenset((
    "no", "nos", "number", "ref", "reference", "id", "dated", "date", "dt", "sl", "s.no", "lot",
    "item", "items", "package", "pkg", "group", "schedule", "part", "phase", "call", "nit", "e-nit",
    "tender", "e-tender", "bid", "fy", "year", "of", "and", "to", "january", "february", "march",
    "april", "may", "june", "july", "august", "september", "october", "november", "december",
    "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    "stage", "batch", "section", "tranche", "last", "closing", "due", "submission", "time", "upto",
    "till", "by", "on", "at", "am", "pm", "hrs", "ist"))
# Words that count as a serial without a digit: "(Second Call)", "(Re-call)", and a
# Roman numeral beside a serial word ("Phase II").
_ORDINALS = frozenset(("first", "second", "third", "fourth", "fifth", "re-call", "recall"))
_ROMAN = re.compile(r"[ivx]{1,5}")
_DEADLINE = re.compile(r"(?:last|closing|due|submission) (?:date|time)(?: (?:and|&) time)?"
                       r"(?: (?:of|for) (?:submission|bids?|tenders?))?")
# A trailing issuer, such as "| Municipal Corporation" or "- Example Division".
_ISSUER_TAIL = _rx(r"^(?:[\w.&'/-]+ ){0,7}(?:municipal corporation|corporation|division|department|"
                   r"circle|zone|board|authority|nigam|office)(?: no\.? ?\d+)?$")
# Status after the invitation without a separator: a past participle ("Tender for
# Road aborted") or a status phrase. Words ending -ed or -en that name the subject stay.
_TOKEN = re.compile(r"[a-z]+(?:-[a-z]+)*")
_SUBJECT_PARTICIPLES = frozenset((
    "abridged", "invited", "sealed", "required", "proposed", "estimated", "detailed", "registered", "printed",
    "damaged", "assorted", "treated", "reinforced", "integrated", "centralised", "centralized",
    "automated", "airconditioned", "prefabricated", "galvanised", "galvanized", "insulated",
    "armoured", "armored", "specified", "dated", "limited", "skilled", "unskilled", "semiskilled",
    "mechanised", "mechanized", "elevated", "metalled", "paved", "outsourced", "computerised",
    "computerized", "furnished", "motorised", "motorized", "concealed",
    # Nouns, numbers and adjectives that merely end -ed or -en.
    "kitchen", "garden", "children", "screen", "linen", "oxygen", "wooden", "golden", "led", "shed",
    "bed", "red", "seed", "feed", "speed", "need", "hundred", "women", "open", "green", "ten",
    "seven", "eleven", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen", "between", "citizen", "warden", "token", "deen", "nitrogen", "hydrogen", "woven",
    "nonwoven"))
_SUBJECT_PHRASES = re.compile(r"\b(?:selected (?=items?\b)|closed (?=(?:circuit|drains?|conduits?|loop)\b))")
_OPENING_CUES = ("invitation", "invitation_weak", "eoi")
_RETENDER = _rx(r"\bre-? ?tender(?:s|ed|ing)?\b", r"\bre-? ?invited\b", r"\bre-? ?ni[tb]\b")
# Objects and parties that name a subject on their own: "NIT 45/2026 Road".
_NOUNS = frozenset((
    "road", "building", "bridge", "culvert", "drain", "drainage", "school", "hospital", "hall",
    "pipeline", "pipe", "canal", "well", "tank", "toilet", "wall", "park", "bhawan", "bhavan",
    "furniture", "cement", "stationery", "medicine", "uniform", "vehicle", "equipment", "computer",
    "laptop", "pump", "light", "footpath", "hostel", "college", "anganwadi", "godown", "pond",
    "architect", "consultant", "agency", "bus", "firm", "contractor", "vendor", "supplier",
    "transporter", "सड़क", "भवन", "नाली", "पुल", "पुलिया", "नहर", "विद्यालय", "शौचालय", "तालाब",
    "कार्य"))
_INTRODUCER = re.compile(r"\b(?:for|of|regarding)\b (?P<en>\S+)|(?<!\S)(?P<hi>\S+) (?:हेतु|के लिए)")
_FILLER = frozenset(("for", "of", "the", "a", "an", "and", "&", "at", "in", "to", "on", "हेतु", "के",
                     "की", "का", "लिए", "में"))
# "Not (to be) proceeded" needs no phrase: "proceeded" is a participle anywhere.
_STATUS_PHRASE = _rx(r"\bno longer\b", r"\bon hold\b", r"\bwon by\b")
# Title separators: " - ", ":", "|" and up to four trailing "(...)" or "[...]".
_SPLIT = re.compile(r" - |\s*[:|]\s*")
_LEADING = re.compile(r"(?:e-? ?|re-? ?)?tenders?(?: notice)?")  # A title that opens "Tender - ..."
_TRAILING = re.compile(r" ?[(\[]([^()\[\]]*)[)\]] ?$")
# Plain procurement words. They never open anything, but a label listing them
# beside another kind ("Tender/Auction") is still a label of two kinds.
_PROCUREMENT = _rx(r"\b(?:e-? ?|re-?)?(?:tenders?|bids?|quotations?|nit)\b", r"निविदा", r"दरपत्र",
                   r"कोटेशन")
_RESULTS = frozenset(("award", "auction_sale", "prequalification_result"))
# A person decides these. Reverse auctions and auctioneers procure; scheduled
# openings, pre-bid replies and clarifications follow an invitation without opening one.
_AMBIGUOUS = _rx(
    r"\b(?:e-?)?reverse[- ]?auctions?\b", r"\bauctioneers?\b",
    r"\bauction (?:agency|agencies|house|services?|platform|service providers?)\b",
    r"\b(?:bid|tender)s? opening\b",
    r"\bopening of (?:the )?(?:technical |financial |price |commercial )?(?:bids?|tenders?)\b",
    r"\bpre-?bid\b", r"\bclarifications?\b", r"\bminutes of\b", r"\bblacklist\w*",
    r"\bdebar\w*", r"\bshow[- ]cause\b", r"\b(?:refund|release) of (?:the )?(?:emd|earnest money|"
    r"security deposit|performance (?:security|guarantee))\b", r"\bprocurement plan\b",
    r"खोलने", r"खुलने")
_ORDERS = {"cancelled": ("cancellation",), "withdrawn": ("cancellation",)}
_ALTERNATIVE = _rx(r"[/|,;+&]", r"\b(?:or|and)\b", r"(?<!\S)(?:या|अथवा|एवं|और)(?!\S)")


def _labels():
    """Exact issuer labels already defined by the awards, documents and sector readers."""
    table = {}
    for label, kind in AWARD_LABELS.items():
        table.setdefault(_clean(label), set()).update(
            {"invitation": ("invitation",), "pending": ("review",),
             "award_cancellation": ("award", "cancellation")}.get(kind, ("award",)))
    for label, role in HEADINGS.items():
        table.setdefault(_clean(label), set()).add(
            {"nit": "invitation", "short_notice": "invitation", "detailed_notice": "invitation",
             "corrigendum": "corrigendum", "letter_of_award": "award"}.get(role, "review"))
    for label, stage in STAGES.items():
        table.setdefault(_clean(label), set()).add(
            {"award": "award", "cancelled": "cancellation"}.get(stage, "review"))
    for label, transaction in TRANSACTIONS.items():
        if transaction == "auction":
            table.setdefault(_clean(label), set()).add("auction_sale")
    # Whole-field labels too short to be a cue inside a sentence.
    for label in ("award", "awards", "awarded", "result", "results", "परिणाम"):
        table.setdefault(label, set()).add("award")
    for label in ("sale", "sales", "sale notice", "बिक्री"):
        table.setdefault(label, set()).add("auction_sale")
    return table


_LABELS = _labels()
_CUE = dict(_CUES)


def _signals(raw):
    """Map one printed field to {kind: matched text}. 'review' marks a cue for a person."""
    text = _clean(raw)
    found = {}
    if not text:
        return found
    for kind in sorted(_LABELS.get(text, ())):
        found[kind] = text
    try:
        action = order_wording(" ".join(_unweb(raw).split()))[0]
    except ValueError:
        action = None
    for kind in _ORDERS.get(action, ("review",) if action else ()):
        found.setdefault(kind, text)
    match = _AMBIGUOUS.search(text)
    if match:
        found.setdefault("review", match[0])
    rest = _AMBIGUOUS.sub(" ", text)
    for kind, pattern in _CUES:
        match = pattern.search(rest)
        if match:
            found.setdefault(kind, match[0])
    return found


# "Hiring of vehicles" hires a thing, not a person.
_HIRED = _rx(r"\bhiring(?= of (?:[\w-]+ ){0,3}?(?:vehicles?|machinery|machines?|equipments?|taxis?|"
             r"cabs?|bus|buses|cars?|jeeps?|trucks?|tractors?|tippers?|jcbs?|cranes?|generators?|"
             r"boats?|tankers?|ambulances?)\b)")


def _vetoes(texts):
    """The district and state-portal readers may object to an opening. Never overrule them."""
    texts = [t for t in texts if t]
    found = set()
    label = district_label([dict(raw=t, column=n) for n, t in enumerate(texts)], [])["kind"]
    hired = [_HIRED.sub("hire", t) for t in texts]
    if label == "recruitment" and hired != texts:  # Read again without "hiring of vehicles".
        label = district_label([dict(raw=t, column=n) for n, t in enumerate(hired)], [])["kind"]
    if label in ("recruitment", "result", "disposal", "revision"):
        found.add("veto_district_" + label)
    for text in texts:
        label = state_label(text)
        if label in ("lifecycle", "outside_scope"):
            found.add("veto_state_" + label)
    return found


# Category: taxonomy first, then a short fallback vocabulary, then the
# publisher's declared label. Any disagreement leaves the category unknown.
_REFERENCE = re.compile(r"\b(?:no|nos|number)\b\.?\s*:?\s*[\w./()-]*\d[\w./()-]*")
_PARTS = re.compile(r" (?:for|of|regarding|towards) |: | - ")
_ROOTS = (
    ("works", _rx(r"\bconstruction of\b", r"\b(?:civil|electrical|road|building|drainage|plumbing|"
                  r"sanitary|construction|repair) works?\b", r"\bworks? of\b",
                  r"\b(?:repairs?|renovation|strengthening|widening|resurfacing) (?:of|to)\b",
                  r"निर्माण", r"मरम्मत")),
    ("goods", _rx(r"\b(?:supply|purchase|procurement) of\b", r"आपूर्ति", r"क्रय")),
    ("services", _rx(r"\bservices?\b", r"\b(?:hiring|outsourcing|engagement) of\b",
                     r"\b(?:manpower|housekeeping|security guards?|catering|sanitation)\b", r"सेवा")),
)
_DECLARED = {"work": "works", "service": "services"}


def _scope(title):
    """Return the procurement roots a title supports."""
    subject = " ".join(_REFERENCE.sub(" ", _clean(title)).split())
    found, warning = read_scope(subject, "T3") if subject else ([], None)
    if warning == "uncertain_scope":
        return set()
    if not found:
        for part in list(_PARTS.finditer(subject))[:4]:
            found, _ = read_scope(subject[part.end():], "T3")
            if found:
                break
    roots = {path(code, "T3")[0] for code, _, _ in found}
    return roots or {root for root, pattern in _ROOTS if pattern.search(subject)}


def _category(roots, declared):
    stated = None
    if _clean(declared):
        stated = (interpret("category", _unweb(declared))[0].get("code")
                  or _DECLARED.get(_clean(declared)))
    if stated:
        return stated if roots <= {stated} else "unknown"
    return next(iter(roots)) if len(roots) == 1 else "unknown"


# Submission: a physical cue is a delivery direction by itself. An online cue
# counts only next to a submission verb, so publishing or downloading a notice
# on the web never turns a sealed-envelope instruction into an online one.
_SENTENCES = re.compile(r"[;\u0964\u0965]|(?<=[.!?])\s+(?=[A-Z\u0900-\u097f(\u2022\u25aa\u25cf*-])"
                        r"|\n\s*(?=[\u2022\u25aa\u25cf*-]|\(?[0-9ivx]{1,4}[.)]\s)")
_CLAUSES = _rx(r"(?<![0-9]),|,(?![0-9])",
               r"\b(?:and|but|while|whereas|however|failing which|otherwise|unless|or else)\b",
               r"(?<!\S)(?:और|तथा|परंतु|परन्तु|किंतु|लेकिन|अन्यथा)(?!\S)")
_PHYSICAL = _rx(r"\bsealed\b", r"\bhard[- ]?cop(?:y|ies)\b", r"\bphysically\b",
                r"\bphysical (?:bids?|tenders?|offers?|submission|cop(?:y|ies)|form|mode)\b",
                r"\boffline\b", r"\bmanual (?:bids?|tenders?|submission|offers?)\b",
                r"\bby (?:hand|post|courier)\b", r"\b(?:registered|speed) post\b", r"\bcourier\b",
                r"\b(?:tender|bid) box\b", r"मुहरबंद", r"मोहरबंद", r"सील ?बंद", r"बंद लिफाफ",
                r"हार्ड कॉपी", r"डाक (?:द्वारा|से)", r"पंजीकृत डाक", r"स्पीड पोस्ट",
                r"निविदा (?:पेटी|बॉक्स)", r"ऑफलाइन")
_ONLINE = _rx(r"\bonline\b", r"\belectronic(?:ally| mode| form)\b", r"\be-?procurement\b",
              r"\be-?tender(?:ing)? (?:portal|system|site|website)\b", r"\bcppp\b", r"\bgem portal\b",
              r"\b(?:through|on|via|at) (?:the )?(?:[\w.-]+ ){0,2}portal\b", r"\be-?submission\b",
              r"\bupload\w*", r"\bdigitally signed\b", r"ऑनलाइन", r"अपलोड", r"ई-?प्रोक्योरमेंट",
              r"पोर्टल")
_INHERENT = _rx(r"\bupload\w*", r"\be-?submission\b", r"\bdigitally signed\b",
                r"\bonline (?:bids?|bidding|submission|tenders?|offers?|quotations?|mode)\b", r"अपलोड")
_VERB = _rx(r"\b(?:submit|upload|deposit|deliver|reach|receiv|lodg|furnish|accept|entertain|"
            r"consider|quot)\w*", r"\b(?:sen[dt]|place[ds]?|filed)\b", r"प्रस्तुत", r"जमा", r"भेज",
            r"प्राप्त", r"स्वीकार")
_NEGATION = _rx(r"\b(?:not|never|nor|without|cannot|neither)\b", r"\bno\b(?!\.?\s*[\w/-]*\d)",
                r"n't\b", r"नहीं", r"न ही", r"बिना")
# A refusal names the channel it rules out: "physical bids will not be accepted".
_REFUSAL = _rx(r"\b(?:will|shall|would|should|must|may|can)(?: not|n't)(?: be)? (?:accepted|"
               r"entertained|considered|allowed|permitted|received|acceptable|sent|submitted|"
               r"delivered|posted|uploaded)\b",
               r"\bnot (?:be )?(?:accepted|entertained|allowed|permitted|required|necessary|needed|"
               r"acceptable|mandatory|compulsory)\b", r"\b(?:need|do|does) not\b",
               r"\b(?:will|shall|would|may) be (?:summarily )?(?:rejected|disqualified|ignored)\b",
               r"\bliable (?:to be rejected|for rejection)\b",
               r"\b(?:no|without (?:any )?)(?:physical|offline|manual|hard[- ]?cop(?:y|ies)|online|"
               r"sealed|postal)\b",
               r"स्वीकार(?:्य)? नहीं", r"मान्य नहीं", r"अमान्य", r"आवश्यक नहीं", r"अस्वीकार")
_ONLY = _rx(r"\b(?:only|exclusively|solely)\b", r"केवल", r"सिर्फ", r"मात्र")
_ANCILLARY = (r"\bemd\b|\bearnest money\b|\bbid security\b|\b(?:tender|document|processing|bid) "
              r"(?:document )?(?:fees?|cost)\b|\bcost of (?:the )?tender(?: documents?)?\b|"
              r"\bdemand drafts?\b|\bdd\b|\bbank guarantees?\b|\bbg\b|\baffidavits?\b|"
              r"\boriginal (?:documents?|certificates?|copies)\b|\bsamples?\b|\bpower of attorney\b|"
              r"\b(?:msme|nsic|udyam) (?:certificates?|registration)\b|ईएमडी|धरोहर राशि|अमानत राशि|"
              r"निविदा शुल्क|डिमांड ड्राफ्ट|बैंक गारंटी|शपथ ?पत्र")
_OBJECTS = _rx(r"(?P<ancillary>%s)" % _ANCILLARY,
               r"(?P<bid>\b(?:e-?)?(?:bids?|tenders?|offers?|quotations?|proposals?|applications?)\b"
               r"(?! (?:box|fees?|documents?|cost|notice|forms?|security|opening))"
               r"|निविदा|बिड|दरपत्र|कोटेशन)")
_TYPE_ONLINE = _rx(r"\be-? ?tender(?:s|ing)?\b", r"\be-? ?ni[tb]\b",
                   r"\bonline (?:tenders?|bids?)\b", r"ई-?निविदा")
_TYPE_SEALED = _rx(r"\bsealed (?:tenders?|quotations?|bids?|offers?)\b", r"मुहरबंद निविदा")
# A whole statement naming only a mode, after any "mode of submission:" label.
_MODE_LABEL = _rx(r"^(?:(?:bid |tender )?(?:mode|method|manner) of (?:bid |tender )?submission|"
                  r"(?:bid |tender )?submission(?: mode| type)?|mode)\s*[:-]?\s*")
_BARE = dict.fromkeys(("physical", "manual", "offline", "hard copy", "hardcopy", "sealed",
                       "sealed cover", "by post", "ऑफलाइन", "भौतिक", "मुहरबंद"), "sealed")
_BARE.update(dict.fromkeys(("online", "electronic", "e-submission", "e-procurement", "ऑनलाइन"),
                           "online"))


def _objects(text):
    """'ancillary' only when every object named is a deposit, fee or supporting item."""
    names = {m.lastgroup for m in _OBJECTS.finditer(text)}
    return ("ancillary" if names == {"ancillary"} else "bid") if names else None


def _directions(text, found, only):
    # Objects named in channel-free clauses apply to the next channel clause. A
    # channel clause naming nothing ("..., in sealed envelope") keeps the last objects.
    pending, last = set(), set()
    for part in (p.strip() for p in _CLAUSES.split(text)):
        objects = _objects(part)
        physical = bool(_PHYSICAL.search(part))
        online = bool(_INHERENT.search(part) or (_ONLINE.search(part) and _VERB.search(part)))
        if not (physical or online):
            if objects:
                pending.add(objects)
                last = {objects}
            continue
        names = pending | ({objects} if objects else set()) or last
        scope = "ancillary" if names == {"ancillary"} else "bid"
        pending, last = set(), names
        channels = [name for name, present in (("online", online), ("sealed", physical)) if present]
        refusal = _REFUSAL.search(part)
        rest = part[:refusal.start()] + " " + part[refusal.end():] if refusal else part
        negated = bool(_NEGATION.search(rest))
        if refusal or negated:
            if not refusal or len(channels) > 1:
                found["unclear"].add(scope)  # A negation whose target is unclear needs a person.
                continue
            # A doubly negated refusal ("bids not in sealed cover will be rejected") is a
            # requirement. A plain refusal ("physical bids will not be accepted") rules its
            # channel out and directs the same objects to the other one.
            if not negated:
                channels = ["sealed" if online else "online"]
        exclusive = (refusal and not negated) or _ONLY.search(part)
        for channel in channels:
            found[channel].add(scope)
            if exclusive:
                only[channel].add(scope)


def _modes(raw):
    """Channels of a bare mode statement ("Physical", "Mode of submission: Online/Manual")."""
    text = _MODE_LABEL.sub("", _clean(raw))
    parts = [part.strip() for part in _ALTERNATIVE.split(text)]
    channels = {_BARE.get(part) for part in parts}
    return None if None in channels else channels


def _submission(item):
    found = {"online": set(), "sealed": set(), "unclear": set()}
    only = {"online": set(), "sealed": set()}
    raw = _unweb(item.get("submission"))
    if raw.strip():
        # An explicit statement decides alone: a title cue never outweighs it.
        label = interpret("submission_mode", raw)[0].get("code")
        channels = {"sealed" if label == "physical" else "online"} if label else _modes(raw)
        for channel in channels or ():
            found[channel].add("bid")
        if not channels:
            for sentence in _SENTENCES.split(raw):
                _directions(" ".join(sentence.casefold().split()), found, only)
        if not any(found.values()):
            return "conflict_review", ["submission_unrecognised"], []
    else:
        for name in ("title", "notice_type"):
            text = _clean(item.get(name))
            if _TYPE_ONLINE.search(text):
                found["online"].add("bid")
            if _TYPE_SEALED.search(text):
                found["sealed"].add("bid")
    online, sealed = found["online"], found["sealed"]
    evidence = sorted(f"submission:{c}:{s}" for c in found for s in found[c])
    evidence += sorted(f"submission:only_{c}:{s}" for c in only for s in only[c])
    if (found["unclear"] or ("bid" in online and "bid" in sealed)
            or only["online"] & sealed or only["sealed"] & online):
        return "conflict_review", ["submission_conflict"], evidence
    if online and sealed:
        return "both", [], evidence
    if online or sealed:
        return "online" if online else "sealed", [], evidence
    return "conflict_review", ["submission_unstated"], evidence


def _reference(raw):
    value = comparison(_unweb(raw))
    try:
        return literal(value) if value else None
    except ValueError:
        return None


# Parent references compare on a folded key: case, spaces and the separators
# - / _ . : never matter. A separator between two digit groups stays a boundary,
# so "NIT-1/2026-27" never meets "NIT-12/026-27"; "NIT-1" never meets "NIT-10".
_DIGIT_BREAK = re.compile(r"(?<=[0-9])[\s\-/_.:]+(?=[0-9])")
_SEPARATORS = re.compile(r"[\s\-/_.:]+")


def _fold(raw):
    """Return the folded reference key, or None for a blank or placeholder reference."""
    if _reference(raw) is None:
        return None
    folded = _SEPARATORS.sub("", _DIGIT_BREAK.sub("|", _unweb(raw).casefold()))
    return folded or None


def _parent(item):
    """Resolve only when exactly one candidate shares the folded reference and the issuer.

    Titles and deadlines never break a tie. Two candidates on one folded key, or
    an issuer missing on either side, leave the correction pending.
    """
    reference, issuer = _fold(item.get("reference")), _clean(item.get("issuer"))
    parents = item.get("parents", [])
    matches = sorted(p["id"] for p in parents if reference and _fold(p["reference"]) == reference)
    pending = dict(status="pending", candidates=matches)
    if len(matches) != 1:
        return pending, ["parent_ambiguous" if matches else "parent_unmatched"]
    owner, = [_clean(p.get("issuer")) for p in parents if p["id"] == matches[0]]
    if not (issuer and owner):
        return pending, ["parent_issuer_unknown"]
    if owner != issuer:
        return pending, ["parent_issuer_mismatch"]
    return dict(status="resolved", parent=matches[0]), []


# Wording that names the closing time a correction changes, and opening-time
# wording that must never be read as one.
_CLOSING = _rx(r"\b(?:last|closing|due|end) (?:date|time)s?\b", r"\bclosing\b", r"\bdeadline\b",
               r"\b(?:bid |tender )?submission (?:end |closing |last )?(?:date|time)s?\b",
               r"\b(?:date|time)s? (?:and time )?(?:of|for) (?:the )?(?:bid |tender )?submission\b",
               r"अंतिम (?:तिथि|तारीख|दिनांक)", r"जमा करने की (?:तिथि|तारीख|अंतिम)")
_OPENING = _rx(r"\b(?:bid |tender |technical |financial |price )?opening (?:date|time)s?\b",
               r"\b(?:date|time)s? (?:and time )?(?:of|for) (?:the )?(?:bid |tender |technical |"
               r"financial )?opening\b", r"खोलने की (?:तिथि|तारीख)", r"खुलने की (?:तिथि|तारीख)")
_PARENT_REASONS = frozenset(("parent_ambiguous", "parent_unmatched", "parent_issuer_unknown",
                             "parent_issuer_mismatch"))


def _lead(kinds):
    """The kind one label asserts: a negative kind outranks the invitation it refers to."""
    negatives = set(kinds) & _NEGATIVE
    if "review" in kinds or len(negatives) > 1:
        return "review"
    return negatives.pop() if negatives else "open" if set(kinds) & (_INVITING | {"eoi"}) else None


def _alternatives(notice_type):
    """A label that lists alternatives of different kinds ("Tender/Auction") is ambiguous."""
    leads = {_lead(_signals(part)) or ("open" if _PROCUREMENT.search(part) else None)
             for part in _ALTERNATIVE.split(_clean(notice_type))}
    return len(leads - {None}) > 1


def _segments(title):
    """Split a title on " - ", ":", "|" and trailing "(...)" or "[...]" groups."""
    text, tail = _clean(title), []
    for _ in range(4):
        match = _TRAILING.search(text)
        if not match:
            break
        tail.insert(0, match[1])
        text = text[:match.start()]
    return _SPLIT.split(text) + tail


def _neutral(segment):
    """A date, number or reference, a place, a lot, a work-type subject, or an invitation."""
    text = segment.strip(" .,;#*()[]")
    words = [word.strip(".,;#:()[]") for word in text.split()]
    serial = any(word in _NUMBER_WORDS for word in words)
    counted = {w for w in words if any(c.isdigit() for c in w) or w in _ORDINALS
               or (serial and _ROMAN.fullmatch(w))}
    if not text or (counted and all(w in counted or w in _NUMBER_WORDS for w in words)):
        return True
    if _DEADLINE.fullmatch(text) or _ISSUER_TAIL.match(text):
        return True
    if _PLACE.match(text) or _SUBJECT_START.match(text) or _HINDI_SUBJECT.search(text):
        return True
    cues = _CUE["invitation"].search(text) or _CUE["eoi"].search(text)
    return bool(cues or (_CUE["invitation_weak"].search(text) and _SUBJECT.search(text)))


def _participle(title):
    """True when a word anywhere outside the invitation cues reports a status.

    Any English word ending -ed or -en counts ("Suspended - Tender for Road", "Tender
    for Road aborted"), unless it names the subject ("sealed", "galvanised", "kitchen",
    "selected items"). A re-tender after the first cue reports one too.
    """
    text = _clean(title)
    if _STATUS_PHRASE.search(text):
        return True
    starts = [match.start() for match in (_CUE[kind].search(text) for kind in _OPENING_CUES) if match]
    if starts and any(match.start() > min(starts) for match in _RETENDER.finditer(text)):
        return True  # "Tender for Road re-tender"; a leading "Re-tender for ..." opens.
    rest = _SUBJECT_PHRASES.sub(" ", _uncued(text))
    return any(token.endswith(("ed", "en")) and token.replace("-", "") not in _SUBJECT_PARTICIPLES
               for token in _TOKEN.findall(rest))


def _uncued(text):
    for kind in _OPENING_CUES:
        text = _CUE[kind].sub(" ", text)
    return text


def _bare(title):
    """True when the words beside the cues name no subject: "NIT 5 बंद", "NIT 5 lowest".

    "Tender for <noun>" names one. Otherwise numbers, references and joining words
    do not count, and at most two other words, any of them not a known subject or
    object, leave the notice without a subject.
    """
    text = _clean(title)
    if any(_counts(match["en"] or match["hi"]) for match in _INTRODUCER.finditer(text)):
        return False
    words = [word for word in _uncued(text).split() if _counts(word)]
    return len(words) <= 2 and not (words and all(map(_known, map(_bare_word, words))))


def _bare_word(word):
    return word.strip(".,;:()[]|#*/-")


def _counts(word):
    """A word that may name a subject: not a number, reference or joining word."""
    word = _bare_word(word)
    return bool(word) and word not in _FILLER and word not in _NUMBER_WORDS and not any(
        c.isdigit() for c in word)


def _known(word):
    singular = {word, word.removesuffix("s"), word.removesuffix("es")}
    if word.endswith("ies"):
        singular.add(word[:-3] + "y")
    return bool(_SUBJECT.fullmatch(word) or singular & _NOUNS)  # _SUBJECT holds the Hindi words too.


def _suffix(title):
    """True when a segment after the first invitation or EOI segment is not neutral.

    "Tender for Road - Workorder" reports a status; "Tender - Construction of Road"
    names a subject. A title split into more than 16 parts is not trusted at all.
    """
    segments = _segments(title)
    opening = [n for n, segment in enumerate(segments)
               if any(_CUE[kind].search(segment) for kind in ("invitation", "invitation_weak", "eoi"))
               or (n == 0 and _LEADING.fullmatch(segment))]
    if not opening:
        return False
    return len(segments) > 16 or not all(map(_neutral, segments[opening[0] + 1:]))


def _decide(by_field, vetoes, purchase, ambiguous_type, truncated, suffix=False, subject=False,
            participle=False, bare=False):
    kinds = set().union(*by_field.values())
    negatives = kinds & _NEGATIVE
    if truncated:
        return "unknown_review", ["title_truncated"]  # The missing words could say anything.
    if "review" in kinds:
        return "unknown_review", ["ambiguous_cue"]
    if ambiguous_type:
        return "unknown_review", ["ambiguous_notice_type"]
    if len(negatives) > 1:
        return "unknown_review", ["conflicting_kinds"]
    if kinds & _INVITING and negatives & _RESULTS:
        return "unknown_review", ["cue_conflict"]  # Never exclude it silently: a person decides.
    if negatives == {"auction_sale"} and purchase:
        return "unknown_review", ["sale_with_purchase_scope"]
    if negatives:
        return next(iter(negatives)), []
    if "revenue" in kinds:
        return "unknown_review", ["revenue_contract"]
    if vetoes:
        return "unknown_review", sorted(vetoes)
    if suffix and kinds & (_INVITING | {"eoi"}):
        return "unknown_review", ["status_suffix"]  # "Tender for Road - Workorder".
    if participle and kinds & (_INVITING | {"eoi"}):
        return "unknown_review", ["status_participle"]  # "Tender for Road aborted".
    if "status" in kinds:
        return "unknown_review", ["status_word"]  # "Tender for Road under evaluation".
    if bare and kinds & (_INVITING | {"eoi"}):
        return "unknown_review", ["no_subject"]  # "NIT 5 lowest".
    for kind in OPEN[::-1]:
        if kind in kinds:
            return kind, []
    if "invitation_weak" in kinds:
        return ("invitation", []) if subject else ("unknown_review", ["no_subject"])
    return "unknown_review", ["no_invitation_cue"]


def _string(value, limit, name):
    require(isinstance(value, str) and len(value) <= limit and not _CONTROL.search(value),
            "Invalid " + name)


def _validated(item):
    fields(item, "title",
           "notice_type reference issuer dates submission category parents title_truncated")
    raw = encode(item).encode()
    require(len(raw) <= 262144, "Item too large")
    item = json.loads(raw)
    for name, limit in _TEXT.items():
        if name in item:
            _string(item[name], limit, name)
    require(item["title"].strip(), "Missing title")
    require(isinstance(item.get("title_truncated", False), bool), "Invalid title_truncated")
    dates = item.get("dates", {})
    fields(dates, "", "published closing opening")
    for name, value in dates.items():
        _string(value, 64, name)
    parents = item.get("parents", [])
    require(isinstance(parents, list) and len(parents) <= 16, "Expected up to 16 candidate parents")
    for parent in parents:
        fields(parent, "id reference", "issuer title deadline")
        for name, value in parent.items():
            _string(value, _TEXT.get(name, 128 if name == "id" else 64), "parent " + name)
        require(parent["id"].strip(), "Missing parent id")
    require(len({p["id"] for p in parents}) == len(parents), "Repeated parent id")
    return item


def _classify(item):
    by_field = {name: _signals(item.get(name)) for name in ("title", "notice_type")}
    roots = _scope(item["title"])
    purchase = bool(roots) or TRANSACTIONS.get(_clean(item.get("notice_type"))) == "procurement"
    vetoes = _vetoes([_clean(item.get(name)) for name in ("title", "notice_type")])
    kind, reasons = _decide(by_field, vetoes, purchase, _alternatives(item.get("notice_type")),
                            item.get("title_truncated", False), _suffix(item["title"]),
                            bool(_SUBJECT.search(_clean(item["title"]))), _participle(item["title"]),
                            _bare(item["title"]))
    submission, notes, cues = _submission(item)
    parent = None
    if kind == "corrigendum":
        parent, more = _parent(item)
        notes = notes + more
    evidence = sorted(f"{name}:{kind}:{match}" for name, found in by_field.items()
                      for kind, match in found.items())
    return dict(kind=kind, category=_category(roots, item.get("category")), submission=submission,
                parent=parent, reasons=sorted(set(reasons + notes)),
                evidence=evidence + sorted(vetoes) + cues)


def _run(item):
    try:
        checked = _validated(item)
        return checked, _classify(checked)
    except (TypeError, KeyError, AttributeError, RecursionError, OverflowError) as error:
        raise ValueError("Invalid live item") from error


def classify(item):
    """Return one detached decision. Invalid input raises ValueError and changes nothing."""
    return _run(item)[1]


def from_listing_row(row, issuer=None, notice_type=None):
    """Map one B02-3 ListingRow, or a mapping of its fields, to a live item.

    The portal's tender_id and detail link identify the row but say nothing about
    its kind, so they are checked and left out. A truncated title is carried, so
    classify() sends the item to review. Invalid input raises ValueError.
    """
    if is_dataclass(row) and not isinstance(row, type):
        row = {field.name: getattr(row, field.name) for field in row_fields(row)}
    fields(row, "title", "tender_id reference_number detail title_truncated")
    for name in ("tender_id", "reference_number"):
        require(row.get(name) is None or isinstance(row[name], str), "Invalid " + name)
    require(row.get("detail") is None or isinstance(row["detail"], dict), "Invalid detail")
    require(isinstance(row.get("title_truncated", False), bool), "Invalid title_truncated")
    item = dict(title=row["title"])
    for name, value in (("reference", row.get("reference_number")), ("issuer", issuer),
                        ("notice_type", notice_type)):
        if value is not None:
            item[name] = value
    if row.get("title_truncated"):
        item["title_truncated"] = True
    _run(item)  # Refuse here, not later, if the row cannot become an item.
    return item


def admit(register, item, observed_at):
    """Write an open invitation or EOI once into the caller's purchase register.

    observed_at is when the item was seen, on the issuer's local clock, in the same
    form as dates.closing ("2026-06-01T10:00"). Return dict(status, reasons):
    "added"; "duplicate" for the same key with identical attributes, also once its
    deadline has passed or when it arrives without dates; "excluded" for
    every other kind; or "held" when a person must decide first. An item is held
    when it has no closing time strictly later than observed_at (no_open_deadline),
    when its submission directions conflict or cannot be read, or when the same key
    has changed attributes. The entry is keyed on the folded issuer, reference and
    title only. A malformed observed_at, or a malformed closing time on an open
    item, is refused and changes nothing.
    """
    require(isinstance(register, dict), "Expected a register mapping")
    observed = instant(observed_at, "issuer_local")
    checked, decision = _run(item)
    if decision["kind"] not in OPEN:
        return dict(status="excluded", reasons=["not_open"])
    closing = checked.get("dates", {}).get("closing")
    live = bool(closing) and instant(closing, "issuer_local") > observed
    notice = dict(issuer=_clean(checked.get("issuer")), reference=_fold(checked.get("reference")),
                  title=_clean(checked["title"]))
    entry = dict(notice, kind=decision["kind"], category=decision["category"],
                 submission=decision["submission"])
    name = key("purchase", notice)
    if register.get(name) == entry:
        return dict(status="duplicate", reasons=[])  # Already written, live or not.
    reasons = set(decision["reasons"]) & {"submission_conflict", "submission_unrecognised"}
    if not live:
        reasons.add("no_open_deadline")  # Without a live deadline nothing is open to bid.
    if name in register:
        reasons.add("changed_attributes")
    if reasons:
        return dict(status="held", reasons=sorted(reasons))
    register[name] = entry
    return dict(status="added", reasons=[])


def _later(closing, current):
    """True or False when the new closing time is not earlier; None when it cannot be compared."""
    try:
        return instant(closing, "issuer_local") >= instant(current, "issuer_local")
    except (TypeError, ValueError):
        return None


def route_correction(item):
    """Return the status and detached candidate parents of one correction.

    Only a closing or bid-submission-end time that the correction's own wording
    names moves a deadline, and only on a resolved parent: "applied". An opening
    date never moves it. An earlier closing time, or one that cannot be compared,
    is "held" for a person. Otherwise the candidates come back unchanged.
    """
    checked, decision = _run(item)
    parents = deepcopy(item.get("parents", []))  # Keep the caller's own field order.
    closing = checked.get("dates", {}).get("closing")
    wording = " ".join(_clean(checked.get(name)) for name in ("title", "notice_type"))
    if decision["kind"] != "corrigendum":
        return dict(status="unchanged", reasons=["not_a_corrigendum"], parents=parents)
    if decision["parent"]["status"] != "resolved":
        return dict(status="pending", reasons=sorted(set(decision["reasons"]) & _PARENT_REASONS),
                    parents=parents)
    if not _CLOSING.search(_OPENING.sub(" ", wording)):
        return dict(status="unchanged", reasons=["no_closing_change"], parents=parents)
    if not closing:
        return dict(status="held", reasons=["closing_missing"], parents=parents)
    instant(closing, "issuer_local")  # A malformed time is refused, not routed.
    target, = [p for p in parents if p["id"] == decision["parent"]["parent"]]
    later = _later(closing, target.get("deadline"))
    if later is None:
        return dict(status="held", reasons=["parent_deadline_unknown"], parents=parents)
    if not later:
        return dict(status="held", reasons=["closing_earlier_than_current"], parents=parents)
    target["deadline"] = closing
    return dict(status="applied", reasons=[], parents=parents)


__all__ = ["CATEGORIES", "KINDS", "OPEN", "SUBMISSIONS", "admit", "classify", "from_listing_row",
           "route_correction"]
