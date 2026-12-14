"""R29 synthetic fixtures: editions, notices, lots, documents and check logs (nothing here was observed)."""
SYNTHETIC = True
NOW = "2026-12-14T06:00:00Z"  # injected clock for every control


def channel(cid, name, host):
    return {"id": cid, "name": name, "url": f"https://{host}.invalid/", "synthetic": True}


def channels():
    return {c["id"]: c for c in [
        channel("ch-br-eproc", "Synthetic Bihar e-procurement channel", "br-eproc"),
        channel("ch-cppp", "Synthetic central procurement channel", "cppp"),
        channel("ch-up-etender", "Synthetic Uttar Pradesh e-tender channel", "up-etender"),
        channel("ch-shared", "Synthetic shared state portal", "shared-portal"),
        channel("ch-thirdparty", "Synthetic third-party bidding service", "thirdparty-bids"),
    ]}


def authorities():
    return {a["id"]: dict(a, synthetic=True) for a in [
        {"id": "auth-br-bcd", "name": "Building Construction Department, Bihar", "level": "state",
         "office": "Patna, Bihar"},
        {"id": "auth-br-rcd", "name": "Road Construction Department, Bihar", "level": "state",
         "office": "Patna, Bihar"},
        {"id": "auth-up-pwd", "name": "Public Works Department, Uttar Pradesh", "level": "state",
         "office": "Lucknow, Uttar Pradesh"},
        {"id": "auth-rly-dli", "name": "Synthetic Railway Division Engineering Office", "level": "national",
         "office": "New Delhi, Delhi"},
        {"id": "auth-cpwd", "name": "Central Public Works Department", "level": "national",
         "office": "New Delhi, Delhi"},
    ]}


DISTRICTS = {"br-patna": ("Bihar", "Patna"), "br-gaya": ("Bihar", "Gaya"), "br-saharsa": ("Bihar", "Saharsa"),
             "br-darbhanga": ("Bihar", "Darbhanga"), "up-lucknow": ("Uttar Pradesh", "Lucknow")}


def amount(value, locator=None, label=None):
    """R29 One amount with its own evidence (None value means not stated)."""
    evidence = {"label": label or "Synthetic NIT", "locator": locator} if locator else None
    return {"value": value, "currency": "INR", "evidence": evidence}


def closing(value, source, dated, authoritative=True):
    return {"value": value, "source": source, "dated": dated, "authoritative": authoritative}


def lot(lid, district="br-patna", *, title=None, estimate=None, emd=None, closings=None, start=None,
        site_confirmed=True, portal=None, documents=()):
    return {"id": lid, "title": title or f"Synthetic work {lid}", "district": district,
            "site_confirmed": site_confirmed, "estimate": estimate or amount(None), "emd": emd or amount(None),
            "closing": list(closings or [closing("2027-01-12T15:00", "Synthetic NIT", "2026-12-01")]),
            "start": start, "portal": portal, "documents": [dict(d) for d in documents]}


def notice(nid, reference, authority, channel_id, lots, *, title=None, published="2026-12-01",
           tender_id=None, edition="E-CUR-7"):
    return {"id": nid, "synthetic": True, "reference": reference, "authority": authority, "channel": channel_id,
            "title": title or f"Synthetic notice {nid}", "published": published, "edition": edition,
            "source_record": {"tender_id": tender_id or f"SYN-{nid}"},
            "official_url": f"https://official-{nid.lower()}.invalid/notice", "lots": list(lots)}


# ---- Group 1: first view ------------------------------------------------------------------------------

def current_notices():
    return [
        notice("CUR-BR-101", "RCD/NIT-11/2026-27", "auth-br-rcd", "ch-br-eproc",
               [lot("01", "br-patna", title="Patna road strengthening"), lot("02", "br-gaya", title="Gaya road")],
               title="Synthetic Patna road works 2026"),
        notice("CUR-UP-102", "PWD/LKO/44/2026", "auth-up-pwd", "ch-up-etender",
               [lot("01", "up-lucknow", title="Lucknow drain")], title="Synthetic Lucknow drain works"),
        notice("CUR-BR-103", "BCD/NIT-07/2026-27", "auth-br-bcd", "ch-br-eproc",
               [lot("01", "br-patna", title="Patna school block")], title="Synthetic Patna school"),
    ]


def archive_notices():
    return [
        notice("ARC-BR-001", "RCD/NIT-90/2024-25", "auth-br-rcd", "ch-br-eproc",
               [lot("01", "br-patna", title="Patna road repairs")], title="Synthetic Patna road works 2024",
               published="2024-11-02", edition="E-ARC-3"),
        notice("ARC-BR-002", "BCD/NIT-12/2024-25", "auth-br-bcd", "ch-br-eproc",
               [lot("01", "br-saharsa", title="Saharsa hostel")], title="Synthetic Saharsa hostel 2024",
               published="2024-08-20", edition="E-ARC-3"),
    ]


def editions():
    return {
        "E-CUR-7": {"id": "E-CUR-7", "kind": "current", "verified": True, "built_at": "2026-12-14T05:30:00Z",
                    "max_age_minutes": 360, "manifest": ["ch-br-eproc", "ch-cppp", "ch-up-etender"],
                    "checked_districts": ["br-patna", "br-gaya", "up-lucknow"], "notices": current_notices()},
        "E-ARC-3": {"id": "E-ARC-3", "kind": "archive", "verified": True, "complete": True,
                    "built_at": "2025-06-30T00:00:00Z", "max_age_minutes": None,
                    "manifest": ["ch-br-eproc"], "checked_districts": ["br-patna", "br-saharsa"],
                    "notices": archive_notices()},
    }


def pointer():
    return {"current": "E-CUR-7", "archive": "E-ARC-3"}


def department_options():
    return [{"value": a["id"], "label": a["name"]} for a in authorities().values()]


def district_options():
    return [{"value": k, "label": f"{d}, {s}"} for k, (s, d) in DISTRICTS.items()]


# ---- Group 2: tender card -----------------------------------------------------------------------------

NIT_LOCATOR = "page 1, row 01"


def card_notices():
    return [
        notice("BCD-201", "NIT-04/2026-27", "auth-br-bcd", "ch-br-eproc", [
            lot("01", "br-darbhanga", title="Synthetic madrasa building",
                estimate=amount(23192994, "page 1, row 01, cost column"),
                emd=amount(464000, "page 1, row 01, EMD column")),
            lot("02", "br-saharsa", title="Synthetic museum building",
                estimate=amount(136162606, "page 1, row 02, cost column"),
                emd=amount(2361700, "page 1, row 02, EMD column")),
        ], title="Synthetic two public buildings"),
        notice("RCD-202", "RCD/NIT-19/2026-27", "auth-br-rcd", "ch-br-eproc", [
            lot("01", "br-gaya", title="Synthetic district road",
                estimate=amount(15693329, "page 2, item 3"), emd=amount(0, "page 2, item 5", "Synthetic NIT")),
        ], title="Synthetic road strengthening"),
    ]


def railway_notice():
    """R29.07 Delhi railway office, Bihar worksite, third-party bidding portal (synthetic)."""
    return notice("RLY-203", "RLY/DLI/ENGG/77/2026", "auth-rly-dli", "ch-cppp", [
        lot("01", "br-patna", title="Synthetic platform shelter, Patna", portal="ch-thirdparty"),
        lot("02", "br-gaya", title="Synthetic foot overbridge, Gaya", site_confirmed=False),
    ], title="Synthetic railway station works")


def check_log():
    """R29.10 Successful and failed checks by source and check type (synthetic)."""
    return [
        {"source": "ch-br-eproc", "type": "invitation", "at": "2026-12-13T04:00:00Z", "ok": True},
        {"source": "ch-br-eproc", "type": "attachment", "at": "2026-12-12T22:00:00Z", "ok": True},
        {"source": "ch-br-eproc", "type": "amendment", "at": "2026-12-11T09:30:00Z", "ok": True},
        {"source": "ch-br-eproc", "type": "attachment", "at": "2026-12-13T05:00:00Z", "ok": False},
        {"source": "ch-up-etender", "type": "invitation", "at": "2026-12-13T03:00:00Z", "ok": True},
        {"source": "ch-up-etender", "type": "attachment", "at": "2026-12-13T03:10:00Z", "ok": True},
    ]


# ---- Group 3: detail view -----------------------------------------------------------------------------

def detail_notices():
    return [
        notice("BCD-301", "NIT-21/2026-27", "auth-br-bcd", "ch-shared", [
            lot("01", "br-patna", title="Synthetic hostel block A", start="2026-12-05T10:00"),
            lot("02", "br-gaya", title="Synthetic hostel block B", start="2026-12-05T10:00"),
            lot("03", "br-gaya", title="Synthetic hostel block C", start="2026-12-05T10:00"),
        ], title="Synthetic hostel blocks", tender_id="2026_BCD_301_1"),
        notice("UPP-302", "PWD/LKO/91/2026", "auth-up-pwd", "ch-up-etender", [
            lot("01", "up-lucknow", title="Synthetic Lucknow culvert", start="2026-12-06T09:00"),
        ], title="Synthetic culvert", tender_id="2026_PWD_302_1"),
    ]


def estimate_evidence():
    """R29.14 Evidence values by field and lot (synthetic)."""
    return [
        {"field": "estimate", "lot": "01", "value": 4500000, "currency": "INR", "source": "Synthetic NIT p.1"},
        {"field": "estimate", "lot": "02", "value": 7200000, "currency": "INR", "source": "Synthetic NIT p.1"},
        {"field": "emd", "lot": "01", "value": 90000, "currency": "INR", "source": "Synthetic NIT p.1"},
    ]


def result_pages():
    """R29.15 Two result pages of cards (page two's last card is the one opened)."""
    return {"": ["N-01", "N-02", "N-03", "N-04"], "c2": ["N-05", "N-06", "N-07", "N-08"]}


# ---- Group 4: issuer handoff --------------------------------------------------------------------------

def documents():
    return [
        {"id": "DRG-01-A", "lot": "01", "revision": 2, "kind": "drawing", "access": "public",
         "url": "https://br-eproc.invalid/tender/2026_BCD_401_1/att/DRG-01-A?rev=2"},
        {"id": "DRG-02-A", "lot": "02", "revision": 1, "kind": "drawing", "access": "public",
         "url": "https://br-eproc.invalid/tender/2026_BCD_401_1/att/DRG-02-A?rev=1"},
        {"id": "BOQ-01", "lot": "01", "revision": 1, "kind": "bill of quantities", "access": "public",
         "url": "https://br-eproc.invalid/tender/2026_BCD_401_1/att/BOQ-01?rev=1"},
    ]


def permitted():
    """R29.16 Owner-permitted official attachment URLs keyed by attachment ID and revision (synthetic)."""
    return {(d["id"], d["revision"]): d["url"] for d in documents()}


def handoff_notice():
    return notice("BCD-401", "NIT-33/2026-27", "auth-br-bcd", "ch-br-eproc", [
        lot("01", "br-patna", title="Synthetic stadium stand", documents=[d for d in documents() if d["lot"] == "01"]),
        lot("02", "br-gaya", title="Synthetic stadium wall", documents=[d for d in documents() if d["lot"] == "02"]),
    ], title="Synthetic stadium works", tender_id="2026_BCD_401_1")


# ---- Group 5: trust and recovery ----------------------------------------------------------------------

def evidence_register():
    """R29.25 Permitted official evidence rows keyed by reference, issuer and lot (synthetic)."""
    return [
        {"evidence": "EV-501-01", "reference": "NIT-55/2026-27", "issuer": "auth-br-bcd", "lot": "01",
         "url": "https://official-bcd-501.invalid/notice#lot-01"},
        {"evidence": "EV-501-02", "reference": "NIT-55/2026-27", "issuer": "auth-br-bcd", "lot": "02",
         "url": "https://official-bcd-501.invalid/notice#lot-02"},
        {"evidence": "EV-502-01", "reference": "PWD/LKO/12/2026", "issuer": "auth-up-pwd", "lot": "01",
         "url": "https://official-upp-502.invalid/notice#lot-01"},
    ]


def sampled_cards():
    return [
        {"notice": "BCD-501", "reference": "NIT-55/2026-27", "issuer": "auth-br-bcd", "lot": "02",
         "evidence": "EV-501-02"},
        {"notice": "UPP-502", "reference": "PWD/LKO/12/2026", "issuer": "auth-up-pwd", "lot": "01",
         "evidence": "EV-502-01"},
    ]
