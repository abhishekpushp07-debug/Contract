"""B18 group 1 controls: bilingual department headings, child links, Kannada reconciliation, aliases and blanks."""
import re
from collections import Counter, OrderedDict
from html.parser import HTMLParser

from v3.b18.common import Rejected, destination, digits, fold

ISSUER_WORDS = ("directorate", "board", "society", "institute", "corporation", "limited", "authority", "university",
                "commission", "council", "centre", "mission", "department", "agency")
SERVICE_FUNCTIONS = (("payment", "payment"), ("grievance", "grievance"), ("records", "records"),
                     ("certificate", "certificate"), ("registration", "registration"), ("login", "staff-login"),
                     ("booking", "booking"), ("guarantee", "service-guarantee"), ("information", "information"),
                     ("service", "citizen-service"), ("online", "citizen-service"))


class _Menu(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items, self._in_menu, self._href, self._text, self._template = [], 0, None, [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "template":
            self._template += 1
        if tag == "ul" and "dept-menu" in (a.get("class") or "").split():
            self._in_menu += 1
        if tag == "a" and self._in_menu and not self._template:
            self._href, self._text = a.get("href", ""), []

    def handle_endtag(self, tag):
        if tag == "template":
            self._template -= 1
        if tag == "ul" and self._in_menu:
            self._in_menu -= 1
        if tag == "a" and self._href is not None:
            self.items.append((self._href, " ".join("".join(self._text).split())))
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)


def read_menu(html):
    """B18.01 One menu's numbered items as tab fragment, printed number, display index and label."""
    parser = _Menu()
    parser.feed(html)
    rows, seen = [], {}
    for shown, (href, text) in enumerate(parser.items, 1):
        if not href.startswith("#"):
            raise Rejected("not-a-tab-fragment", href=href)
        found = re.fullmatch(r"(\d+)\.\s*(.+)", digits(text))
        number, label = (int(found.group(1)), text.split(".", 1)[1].strip()) if found else (shown, text)
        target = href[1:]
        if target in seen:
            raise Rejected("duplicate-tab", tab=target, first=seen[target], again=number)
        seen[target] = number
        rows.append({"tab": target, "pos": number, "shown": shown, "label": label})
    return rows


def register_headings(en_html, kn_html):
    """B18.01 Pair English and Kannada labels on the shared tab fragment; keep each display order separately."""
    en, kn = read_menu(en_html), read_menu(kn_html)
    kn_by_tab = {r["tab"]: r for r in kn}
    en_tabs = {r["tab"] for r in en}
    headings = [{"tab": r["tab"], "en": r["label"], "kn": kn_by_tab[r["tab"]]["label"], "en_pos": r["pos"],
                 "kn_pos": kn_by_tab[r["tab"]]["pos"]} for r in en if r["tab"] in kn_by_tab]
    return {"count": len(headings), "menus": {"en": len(en), "kn": len(kn)}, "headings": headings,
            "unpaired": {"en": [{"tab": r["tab"], "pos": r["pos"], "label": r["label"]}
                                for r in en if r["tab"] not in kn_by_tab],
                         "kn": [{"tab": r["tab"], "pos": r["pos"], "label": r["label"]}
                                for r in kn if r["tab"] not in en_tabs]},
            "order": {"en": [r["tab"] for r in en], "kn": [r["tab"] for r in kn]}}


def role(label, url):
    """B18.02 Tag a child link as blank, malformed, service (with function) or potential issuer by its words."""
    kind, _ = destination(url)
    if kind != "url":
        return kind, None
    words = fold(label)
    if re.search(r"\b(services?|online|portal|login|gateway|redressal|verification|guarantee)\b", words):
        for word, function in SERVICE_FUNCTIONS:
            if word in words:
                return "service", function
        return "service", "citizen-service"
    if any(re.search(r"\b%s\b" % w, words) for w in ISSUER_WORDS):
        return "issuer", None
    return "review", None


def classify_children(links, tabs, expected):
    """B18.02 Count every occurrence under its parent tab first, then group URLs and separate services."""
    known = set(tabs)
    by_tab = OrderedDict((t, {"count": 0, "issuer": 0, "service": 0, "blank": 0, "malformed": 0, "review": 0})
                         for t in tabs)
    services, urls = [], {}
    for link in links:
        if link["tab"] not in known:
            raise Rejected("orphan-link", tab=link["tab"], slot=link["slot"])
        kind, function = role(link["label"], link["url"])
        by_tab[link["tab"]]["count"] += 1
        by_tab[link["tab"]][kind] += 1
        if kind == "service":
            services.append({"tab": link["tab"], "slot": link["slot"], "label": link["label"], "function": function})
        if kind in ("issuer", "service", "review"):
            urls.setdefault(destination(link["url"])[1], []).append("%s/%d" % (link["tab"], link["slot"]))
    differences = [{"tab": t, "expected": expected.get(t), "observed": row["count"]}
                   for t, row in by_tab.items() if expected.get(t) != row["count"]]
    return {"total": sum(r["count"] for r in by_tab.values()), "by_tab": dict(by_tab), "distinct_urls": len(urls),
            "repeats": {u: where for u, where in sorted(urls.items()) if len(where) > 1},
            "services": services, "issuers": sum(r["issuer"] for r in by_tab.values()),
            "differences": differences}


def reconcile(en_links, kn_links, glossary):
    """B18.03 Match within each tab by destination, check translated labels, keep blanks and unmatched by language."""
    tabs = OrderedDict()
    for link in en_links + kn_links:
        row = tabs.setdefault(link["tab"], {"en": [], "kn": []})
        row[link["lang"]].append(link)
    out = OrderedDict()
    for t, row in tabs.items():
        side = {}
        for lang in ("en", "kn"):
            dests, blank, malformed = OrderedDict(), [], []
            for link in row[lang]:
                kind, dest = destination(link["url"])
                if kind == "blank":
                    blank.append(link["slot"])
                elif kind == "malformed":
                    malformed.append(link["slot"])
                else:
                    dests.setdefault(dest, []).append(link)
            side[lang] = {"dests": dests, "blank": blank, "malformed": malformed, "occ": len(row[lang])}
        en, kn = side["en"], side["kn"]
        matched = [d for d in en["dests"] if d in kn["dests"]]
        label_differs = [d for d in matched
                         if glossary.get(en["dests"][d][0]["label"]) not in (None, kn["dests"][d][0]["label"])]
        repeats = {lang: sum(len(v) - 1 for v in side[lang]["dests"].values()) for lang in ("en", "kn")}
        en_only = [{"slot": en["dests"][d][0]["slot"], "label": en["dests"][d][0]["label"], "url": d}
                   for d in en["dests"] if d not in kn["dests"]]
        kn_only = [{"slot": kn["dests"][d][0]["slot"], "label": kn["dests"][d][0]["label"], "url": d}
                   for d in kn["dests"] if d not in en["dests"]]
        explained = all(side[lang]["occ"] == len(matched) + len(only) + repeats[lang] + len(side[lang]["blank"])
                        + len(side[lang]["malformed"]) for lang, only in (("en", en_only), ("kn", kn_only)))
        out[t] = {"en": en["occ"], "kn": kn["occ"], "matched": len(matched), "repeats": repeats,
                  "en_only": en_only, "kn_only": kn_only, "blank": {"en": en["blank"], "kn": kn["blank"]},
                  "malformed": {"en": en["malformed"], "kn": kn["malformed"]}, "label_differs": label_differs,
                  "explained": explained}
    return {"tabs": dict(out), "totals": {"en": len(en_links), "kn": len(kn_links)},
            "unmatched": {"en": sum(len(r["en_only"]) for r in out.values()),
                          "kn": sum(len(r["kn_only"]) for r in out.values())},
            "unexplained": [t for t, r in out.items() if not r["explained"]]}


def resolve_aliases(offices, aliases, orders, as_of):
    """B18.04 Aliases carry order, period and mandate; offices merge only on a cited, effective transfer of duties."""
    ids = {o["id"] for o in offices}
    names = {o["id"]: o["name"] for o in offices}
    table = {o["id"]: {"name": o["name"], "aliases": [], "merged_into": None} for o in offices}
    for a in aliases:
        if a["office"] not in ids:
            raise Rejected("alias-unknown-office", alias=a["alias"])
        if not a.get("order") or not a.get("from"):
            raise Rejected("alias-without-order", alias=a["alias"])
        live = a["from"] <= as_of and (a["to"] is None or as_of <= a["to"])
        table[a["office"]]["aliases"].append({"alias": a["alias"], "order": a["order"], "from": a["from"],
                                              "to": a["to"], "mandate": a["mandate"], "live": live})
    signals = {}
    by_contact = {}
    for o in offices:
        by_contact.setdefault(fold(o["contact"]), []).append(o["id"])
    for group in by_contact.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                signals.setdefault(tuple(sorted((a, b))), []).append("shared-contact")
    cited = {}
    for order in orders:
        pair = tuple(sorted((order["from_office"], order["to_office"])))
        signals.setdefault(pair, []).append("order:" + order["order"])
        cited[pair] = order
    candidates = []
    for pair in sorted(signals):
        order = cited.get(pair)
        if order is None or order["kind"] != "transfer":
            state = "held-no-transfer-order"
        elif not order["duties"] or not order["effective"]:
            state = "held-mandate-unclear"
        elif order["effective"] > as_of:
            state = "held-not-yet-effective"
        else:
            state = "merged"
            table[order["from_office"]]["merged_into"] = order["to_office"]
        candidates.append({"pair": list(pair), "names": [names[p] for p in pair], "signals": signals[pair],
                           "state": state, "order": order["order"] if order else None})
    return {"offices": table, "candidates": candidates,
            "distinct": sorted(i for i, row in table.items() if row["merged_into"] is None)}


def review_placeholders(links, candidates, issuers, prior=None):
    """B18.05 Track blank/malformed links by language, tab and position; accept a replacement only for its issuer."""
    tracked = {k: dict(v) for k, v in ((prior or {}).get("tracked") or {}).items()}
    for link in links:
        key = "%s:%s:%d" % (link["lang"], link["tab"], link["slot"])
        kind, dest = destination(link["url"])
        if kind in ("blank", "malformed"):
            tracked.setdefault(key, {"lang": link["lang"], "label": link["label"], "kind": kind})
            proposal = candidates.get(key)
        elif key in tracked:
            proposal = link["url"]
        else:
            continue
        row = tracked[key]
        row.update({"state": "open-gap", "reason": "no-verified-replacement", "replacement": None})
        if proposal:
            seen = issuers.get(proposal)
            if seen and fold(link["label"]) in fold(seen):
                row.update({"state": "verified-replacement", "reason": None, "replacement": proposal})
            else:
                row.update({"reason": "replacement-issuer-mismatch", "rejected": proposal})
    counts = Counter((v["lang"], v["state"]) for v in tracked.values())
    return {"tracked": dict(sorted(tracked.items())),
            "counts": {"%s:%s" % k: n for k, n in sorted(counts.items())},
            "english_tracked": sum(1 for v in tracked.values() if v["lang"] == "en")}


def bilingual_check(en_html, kn_html, en_links, kn_links, glossary_, expected, candidates, issuers):
    """B18-1 Reconcile children under the shared tab IDs; blank links stay isolated from every match."""
    heads = register_headings(en_html, kn_html)
    tabs = [h["tab"] for h in heads["headings"]]
    kids = classify_children(en_links, tabs, expected)
    rec = reconcile(en_links, kn_links, glossary_)
    blanks = review_placeholders(en_links + kn_links, candidates, issuers)
    blank_keys = {k for k, v in blanks["tracked"].items() if v["kind"] == "blank"}
    in_matches = sum(1 for t, r in rec["tabs"].items() for lang in ("en", "kn")
                     for s in r["blank"][lang] if "%s:%s:%d" % (lang, t, s) not in blank_keys)
    diff = {t: {"en_only": [x["url"] for x in r["en_only"]], "kn_only": [x["url"] for x in r["kn_only"]],
                "repeats": r["repeats"]["en"]}
            for t, r in rec["tabs"].items() if r["en_only"] or r["kn_only"] or r["repeats"]["en"]}
    return {"paired_tabs": heads["count"], "unpaired": heads["unpaired"], "en_total": kids["total"],
            "kn_total": rec["totals"]["kn"], "unexplained": rec["unexplained"] + [d["tab"] for d in kids["differences"]],
            "blank": {"en": sum(len(r["blank"]["en"]) for r in rec["tabs"].values()),
                      "kn": sum(len(r["blank"]["kn"]) for r in rec["tabs"].values()),
                      "untracked": in_matches},
            "diff": diff, "record": {"visibility": "private", "review": "pending-v3-reviewer"}}
