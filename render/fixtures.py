"""Independent local archive trials. Only reserved domains and invented rows."""
from copy import deepcopy

ARCHIVE = "https://wharf.example/public/archive"
ENTRY = "https://wharf.example/public/notices/QA_007"
STYLE = "https://wharf.example/public/base.css"
ROW = "<tr><td>Ferry ropes</td></tr>"


def event(kind, at=0, **values):
    return dict(kind=kind, at_ms=at, **values)


def frame(content, at=0, locale="en"):
    return event("document", at, html=f'<main lang="{locale}">{content}</main>')


def table(records=ROW, complete="true", busy="false"):
    return (f'<table aria-busy="{busy}" data-complete="{complete}">'
            f'<tbody>{records}</tbody></table>')


def job(*events, name="trial", source="wharf-east", url=ARCHIVE):
    return dict(id=name, source_key=source, url=url, events=list(events))


def fixture(n):
    rule = dict(source_key="wharf-east", revision="rules-8", url=ARCHIVE,
                listing=True, extract=True, retain=True)
    ready = frame(table(), 30)
    late = frame(table("<tr><td>After boundary</td></tr>"), 90)
    base = job(ready)
    panel = dict(reviews=[rule], jobs=[base])
    if n == 1:
        panel["jobs"].append(job(ready, name="bid", url="https://wharf.example/bid/submit"))
    elif n == 2:
        base["events"] = [event("click", name="view"), event("click", name="submit"), late]
    elif n == 3:
        rule["url"] = base["url"] = "https://wharf.example/public/dashboard"
        year = '<select name="year"><option value="2025" selected="">2025</option></select>'
        base["events"] = [frame(year + table())]
        panel["reviews"].append(dict(rule, source_key="wharf-west"))
        panel["jobs"].append(job(ready, name="second", source="wharf-west", url=rule["url"]))
    elif n == 4:
        base["events"] = [event("permission", name="location"), ready]
    elif n == 5:
        rule["assets"] = [STYLE]
        base["events"] = [event("request", method="GET", url=STYLE),
                          event("request", method="GET", url="https://metrics.example/event"), ready]
    elif n == 6:
        rule.update(assets=[STYLE], limits=dict(requests=2))
        base["events"] = [event("request", at=t, method="GET", url=STYLE) for t in (5, 10)] + [ready]
    elif n == 7:
        rule["limits"] = dict(timeout_ms=50)
        base["events"] = [frame(""), late]
    elif n == 8:
        base["events"] = [frame(table("", complete="false"), 5), ready]
    elif n == 9:
        rule["consent"] = "essential"
        base["events"] = [frame('<dialog open="" data-kind="consent">'
                                '<button type="button" value="essential">Required only</button></dialog>'
                                + table())]
    elif n == 10:
        base["events"] = [frame(table(complete="false")),
                          frame('<dialog open="" data-kind="challenge">Verify</dialog>', 20), late]
    elif n == 11:
        rule["links"] = [ENTRY]
        title = f'<tr><td><a href="{ENTRY}">Ferry ropes</a></td></tr>'
        prompt = '<dialog open="" data-kind="sign-in">Sign in for details</dialog>'
        base["events"] = [frame(table(title)), frame(prompt, 40), late]
    elif n == 12:
        base["controls"] = ["date"]
    elif n == 13:
        base["events"] = [frame(table("<tr><td>Loading</td></tr>", "false", "true"))]
    elif n == 14:
        selector = '<select name="locale"><option value="hi" selected="">हिन्दी</option></select>'
        base.update(controls=["locale"], events=[frame(selector + table("<tr><td>नाव की रस्सी</td></tr>"),
                                                       locale="hi")])
    elif n == 15:
        selector = ('<select name="year"><option value="2023">2023</option>'
                    '<option value="2024" selected="">2024</option></select>')
        base.update(controls=["year"], events=[frame(selector + table())])
    elif n == 16:
        base["events"] = [frame(table('<tr hidden=""><td>Template</td></tr>' + ROW +
                                      '<tr aria-hidden="true"><td>Retired</td></tr>'))]
    elif n == 17:
        rule["links"] = [ENTRY]
        base["events"] = [frame(table(f'<tr><td><a href="{ENTRY}?session=example">Ferry ropes</a></td></tr>'))]
    elif n == 18:
        base["events"] = [event("download", url="https://files.example/extra.zip"), ready]
    elif n == 19:
        base["events"] = [event("focus", name="submit-bid"), event("click", name="submit-bid"), late]
    elif n == 20:
        base["events"] = [event("trace", headers={"Cookie": "<synthetic-session>"}), ready]
    elif n == 21:
        rule["limits"] = dict(memory_bytes=8192)
        base["events"] = [event("memory", bytes=8193), late]
    elif n == 22:
        rule["limits"] = dict(timeout_ms=60)
        base["events"] = [late]
        panel["jobs"].append(job(ready, name="recovery"))
    elif n == 23:
        rule["dismiss_notice"] = True
        base["events"] = [frame('<dialog open="" data-kind="notice">'
                                '<button type="button" value="dismiss">Close</button></dialog>' + table())]
    elif n == 24:
        base["events"] = [frame(table(complete="false"))]
    elif n == 25:
        panel["jobs"] = [job(deepcopy(ready) if i % 5 else frame(""), name=f"read-{i}")
                         for i in range(1, 26)]
    elif n == 26:
        second = frame(table("<tr><td>Life rings</td></tr>"))
        panel["jobs"].append(job(second, name="next"))
        panel["release"] = dict(source_key="wharf-east", revision="rules-8", url=ARCHIVE,
                                feed="https://wharf.example/public/feed", approved=True,
                                samples={"trial": [dict(cells=["Ferry ropes"], href=None)],
                                         "next": [dict(cells=["Life rings"], href=None)]})
    else:
        raise ValueError("Unknown case")
    return panel
