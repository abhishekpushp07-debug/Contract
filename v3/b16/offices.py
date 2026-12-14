"""B16 group 1 controls: Marathi headings, department links, dated codes, corporations and local registers."""
import re
from collections import Counter
from datetime import date, timedelta
from html.parser import HTMLParser

from values.fields import _DIGITS  # reuse the repository's Devanagari digit table
from v3.b16.common import Rejected, fold

INCLUDED_KINDS = ("department", "directorate", "authority", "company")
EXCLUSION_REASONS = {"service": "citizen-service-portal", "social": "social-media-profile"}


class _Headings(HTMLParser):
    """Collect visible h3 text; hidden subtrees are skipped and comments never reach the heading list."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.found, self.text, self.in_h3 = [], [], [], False
        self.hidden_skipped, self.comments_with_heading = 0, 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = (attrs.get("style") or "").replace(" ", "").lower()
        hidden = "hidden" in attrs or "display:none" in style or attrs.get("aria-hidden") == "true"
        self.stack.append((tag, hidden or (self.stack[-1][1] if self.stack else False)))
        if tag == "h3":
            self.in_h3, self.text = True, []

    def handle_endtag(self, tag):
        hidden = False
        while self.stack:
            open_tag, hidden = self.stack.pop()
            if open_tag == tag:
                break
        if tag == "h3" and self.in_h3:
            self.in_h3 = False
            text = " ".join("".join(self.text).split())
            if hidden:
                self.hidden_skipped += 1
            elif text:
                self.found.append(text)

    def handle_data(self, data):
        if self.in_h3:
            self.text.append(data)

    def handle_comment(self, data):
        if "<h3" in data.lower():
            self.comments_with_heading += 1


def read_headings(html, labels):
    """B16.01 Keep each visible department heading's Marathi text with a separate English search label."""
    parser = _Headings()
    parser.feed(html)
    parser.close()
    seen, out = {}, []
    by_fold = {fold(k): v for k, v in labels.items()}
    for pos, text in enumerate(parser.found, 1):
        if fold(text) in seen:
            raise Rejected("duplicate-heading", heading=text, first=seen[fold(text)], again=pos)
        seen[fold(text)] = pos
        out.append({"pos": pos, "mr": text, "en": by_fold.get(fold(text))})
    return {"count": len(out), "headings": out, "unlabelled": [h["mr"] for h in out if h["en"] is None],
            "skipped": {"hidden": parser.hidden_skipped, "comments": parser.comments_with_heading}}


def trace_links(links, heading_texts):
    """B16.02 Store each link under its heading; count distinct trimmed URLs and give every exclusion a reason."""
    known = set(heading_texts)
    sites = {}
    for link in links:
        if link["heading"] not in known:
            raise Rejected("orphan-link", heading=link["heading"], url=link["url"])
        url = link["url"].strip()
        site = sites.setdefault(url, {"kind": link["kind"], "parents": [], "raw": []})
        if site["kind"] != link["kind"]:
            raise Rejected("kind-conflict", url=url, kinds=sorted({site["kind"], link["kind"]}))
        site["parents"].append(link["heading"])
        if link["url"] not in site["raw"]:
            site["raw"].append(link["url"])
    excluded = {}
    for url, site in sorted(sites.items()):
        if site["kind"] not in INCLUDED_KINDS:
            excluded[url] = EXCLUSION_REASONS.get(site["kind"], "unclassified-needs-review")
    return {"links": len(links), "distinct": len(sites),
            "repeats": {u: sorted(s["parents"]) for u, s in sorted(sites.items()) if len(s["parents"]) > 1},
            "included": len(sites) - len(excluded), "excluded": excluded,
            "exclusion_counts": dict(sorted(Counter(excluded.values()).items())),
            "unexplained": sorted(u for u, s in sites.items() if s["kind"] not in INCLUDED_KINDS and u not in excluded),
            "raw_variants": {u: s["raw"] for u, s in sorted(sites.items()) if len(s["raw"]) > 1}}


def _day(text):
    return date.fromisoformat(text)


def check_intervals(rows):
    """B16.03 Successor codes must start the day after their predecessor ends; nothing else is inferred."""
    by_code = {r["code"]: r for r in rows}
    for row in rows:
        parent = row["successor_of"]
        if parent is None:
            continue
        before = by_code.get(parent)
        if before is None or before["to"] is None or _day(before["to"]) + timedelta(days=1) != _day(row["from"]):
            raise Rejected("interval-gap", code=row["code"], predecessor=parent)
    return by_code


def _effective(row, day):
    return (row["from"] is None or row["from"] <= day) and (row["to"] is None or day <= row["to"])


def resolve_codes(notices, rows):
    """B16.03 Match each notice date to the code effective that day; archived labels are carried verbatim."""
    by_code = check_intervals(rows)
    out = {}
    for notice in sorted(notices, key=lambda n: n["id"]):
        live = [r for r in rows if _effective(r, notice["date"])]
        if notice["topic"]:
            cands = sorted(r["code"] for r in live if notice["topic"] in r["topics"])
        else:
            cands = sorted(r["code"] for r in live if fold(r["label"]) == fold(notice["archived_label"]))
            if not cands:
                retired = [r["code"] for r in rows if fold(r["label"]) == fold(notice["archived_label"])]
                cands = sorted(r["code"] for r in live if r["successor_of"] in retired)
        state = "resolved" if len(cands) == 1 else ("needs-review" if cands else "no-code")
        code = cands[0] if state == "resolved" else None
        out[notice["id"]] = {"date": notice["date"], "code": code, "state": state, "candidates": cands,
                             "current_label": by_code[code]["label"] if code else None,
                             "archived_label": notice["archived_label"]}
    return out


def join_corporations(directory, links, merges):
    """B16.04 Join links on verified legal name and corporate ID; keep every parent path; merge only on evidence."""
    entries = {e["corp_id"]: {"legal_name": e["legal_name"], "short": e["short"], "holding": e["holding"],
                              "links": [], "parents": [], "subsidiaries": []} for e in directory}
    for cid, entry in entries.items():
        if entry["holding"]:
            entries[entry["holding"]]["subsidiaries"].append(cid)
    shorts = {fold(e["short"]): cid for cid, e in entries.items()}
    hints, unmatched = [], []
    for link in links:
        dest = link["destination"] or {}
        entry = entries.get(dest.get("corp_id"))
        if entry and fold(dest.get("legal_name")) == fold(entry["legal_name"]):
            entry["links"].append({"heading": link["heading"], "url": link["url"].strip()})
            if link["heading"] not in entry["parents"]:
                entry["parents"].append(link["heading"])
        elif fold(link["label"]) in shorts:
            hints.append({"heading": link["heading"], "label": link["label"], "candidate": shorts[fold(link["label"])],
                          "reason": "short-name-only"})
        else:
            unmatched.append({"heading": link["heading"], "label": link["label"]})
    decisions = []
    for proposal in merges:
        ok = bool(proposal.get("evidence"))
        decisions.append({"keep": proposal["keep"], "drop": proposal["drop"],
                          "state": "merged" if ok else "held-no-evidence"})
        if ok:
            entries.pop(proposal["drop"], None)
    for entry in entries.values():
        entry["parents"].sort()
        entry["subsidiaries"].sort()
    return {"count": len(entries), "entries": entries, "hints": hints, "unmatched": unmatched, "merges": decisions,
            "unlinked": sorted(cid for cid, e in entries.items() if not e["links"])}


_STATED = {"districts": r"(\d+)\s*जिल्हे", "rural": r"(\d+)\s*जिल्हा\s*परिषद", "corporations": r"(\d+)\s*महानगरपालिका"}


def compare_registers(registers, overview):
    """B16.05 Count districts, rural councils and corporations from their own dated registers; flag the overview."""
    text = overview["text"].translate(_DIGITS)
    out = {}
    for name in ("districts", "rural", "corporations"):
        register = registers[name]
        if not register.get("as_of"):
            raise Rejected("undated-register", register=name)
        found = re.search(_STATED[name], text)
        stated = int(found.group(1)) if found else None
        count = len(register["rows"])
        out[name] = {"as_of": register["as_of"], "register": count, "stated": stated,
                     "flag": stated is None or stated != count}
    rural_names = {r["name"] for r in registers["rural"]["rows"]}
    no_zp = sorted(r["name"] for r in registers["districts"]["rows"] if r["name"] not in rural_names)
    explained = sorted(r["name"] for r in registers["districts"]["rows"] if r["name"] in no_zp and r["zp"] is False)
    listed = set(overview["rural_names"])
    out["district_without_zp"] = {"explained": explained, "unexplained": sorted(set(no_zp) - set(explained))}
    out["rural_names"] = {"register_only": sorted(rural_names - listed), "overview_only": sorted(listed - rural_names)}
    out["flags"] = sorted(k for k in ("districts", "rural", "corporations") if out[k]["flag"])
    return out


def compare_versions(old, new, rows, labels):
    """B16-1 Diff two dated heading versions; a change is explained only by a dated split in the selector."""
    before = read_headings(old["html"], labels)
    after = read_headings(new["html"], labels)
    old_set = [h["mr"] for h in before["headings"]]
    new_set = [h["mr"] for h in after["headings"]]
    removed = [h for h in old_set if h not in new_set]
    added = [h for h in new_set if h not in old_set]
    by_code = check_intervals(rows)
    label_code = {fold(r["label"]): r["code"] for r in rows}
    explained, unexplained = {}, []
    for text in removed:
        code = label_code.get(fold(text))
        row = by_code.get(code)
        if row and row["to"] and old["day"] <= row["to"] < new["day"]:
            explained[text] = "retired code %d on %s" % (code, row["to"])
        else:
            unexplained.append(text)
    removed_codes = {label_code.get(fold(t)) for t in removed}
    for text in added:
        row = by_code.get(label_code.get(fold(text)))
        if row and row["successor_of"] in removed_codes and old["day"] < row["from"] <= new["day"]:
            explained[text] = "successor %d of code %d from %s" % (row["code"], row["successor_of"], row["from"])
        else:
            unexplained.append(text)
    return {"from": old["day"], "to": new["day"], "counts": [before["count"], after["count"]],
            "removed": removed, "added": added, "unchanged": len([h for h in new_set if h in old_set]),
            "explained": explained, "unexplained": unexplained, "review": "pending-private-review"}
