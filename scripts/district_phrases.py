"""Identify possible work districts for private review or veto. Never assign a location."""

import re


WORK = re.compile(
    r"\b(?:construction|reconstruction|renovation|repairs?|installation|upgradation|"
    r"restoration|(?:additional|extra) works?)\b", re.I,
)
NON_SITE = re.compile(
    r"\b(?:offices?|headquarters?|hq|house|buyer|issuer|address|contact|bidders?|"
    r"firms?|agencies|contractors?|eligib\w*|qualif\w*|experience|register\w*|domicile|turnover|"
    r"meetings?|venue|delivery|documents?|available|submission|submit\w*|opening|"
    r"pre[ -]?bid|payment|dispatch|jurisdiction)\b", re.I,
)
DISTRICT = re.compile(r"\b(?:districts?|distt?)\b", re.I)
LOCATIVE = re.compile(r"\b(?:at|in|under)\s+(?:the\s+)?", re.I)
BOUNDARY = re.compile(LOCATIVE.pattern + r"|[,()]\s*", re.I)
END = re.compile(r"\s*(?:$|[.,()|…&]|\band\b|\bunder\b)", re.I)


def candidates(title, directory, day=None):
    """Match a whole district phrase in a work clause, never an arbitrary suffix."""
    if NON_SITE.search(title):
        return
    for clause in re.split(r"[;|…\n]", title):
        work = WORK.search(clause)
        if not work:
            continue
        for marker in DISTRICT.finditer(clause, work.end()):
            left, right = clause[work.end():marker.start()], clause[marker.end():]
            if not LOCATIVE.search(left):
                continue
            # Keep the complete name, e.g. Eastern West Khasi Hills.
            name = BOUNDARY.split(left)[-1].strip()
            if name:  # at (site) Patna District
                if not END.match(right):
                    continue
                snippet = clause[work.end() + left.rfind(name):marker.end()]
            else:  # in District- Patna
                name = END.split(right.lstrip(" .:-"), maxsplit=1)[0].strip()
                snippet = clause[marker.start():marker.end() + right.find(name) + len(name)]
            if not name:
                continue
            rows = directory.search(name, day or directory.snapshot, kind="district")
            if rows:
                yield {
                    "snippet": snippet, "nameCollision": len(rows) > 1,
                    "options": [{k: row[k] for k in ("key", "label", "state_code")} for row in rows],
                }
