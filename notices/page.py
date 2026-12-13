"""Render an escaped detail fragment. Only previously checked citations are links."""
from html import escape


def _anchor(url, label):
    return f'<a href="{escape(url)}">{escape(label)}</a>'


def _field(name, value):
    return f"<dt>{escape(name)}</dt><dd>{escape(str(value)) if value is not None else 'Unconfirmed'}</dd>"


def _document(file):
    access = file["access"]
    if access == "restricted":
        action = "Restricted · " + escape(file["reason"])
    elif access == "downloadable":
        label = "Download signed original" if file["kind"] == "signed-original" else "Download original"
        action = f'<a href="{escape(file["download"])}" download="{escape(file["filename"])}">{label}</a>'
    else:
        action = _anchor(file["url"], "Open at source" + (" · " + file["filename"] if file["filename"] else ""))
    title = file["role"]
    if "version" in file:
        title += f' · {file["version"]} ({file["status"]})'
    parts = [f'<li><strong>{escape(title)}</strong> · {action}']
    if file["note"]:
        parts.append("<p>" + escape(file["note"]) + "</p>")
    if "sha256" in file:
        parts.append("<p>SHA-256 · <code>" + file["sha256"] + "</code></p>")
    if "locator" in file:
        loc = file["locator"]
        parts.append("<p>" + _anchor(loc["url"], loc["label"] + " · " + loc["location"]) + "</p>")
    if "reply" in file:
        reply = file["reply"]
        parts.append("<p>" + _anchor(file["url"], reply["question"] + " · Official minutes") +
                     " · " + escape(reply["response"]) + "</p>")
    return "".join(parts) + "</li>"


def _lot(unit, retired):
    code = escape(unit["id"])
    title = f'Lot {code} · {escape(unit["title"])}'
    parts = [f'<section><h2>{title}</h2>', f'<p>Status · {escape(unit["status"])}</p>']

    def clock(value):
        if not value or "T" not in value:
            return value
        return value.replace("T", " ") + " " + (unit["time_zone"] or "issuer local")

    close = clock(unit["deadline"])
    if retired or unit["status"] in ("cancelled", "withdrawn"):
        close = "No active deadline"
    parts += ["<dl>", _field("Bid submission start", clock(unit["start"])), _field("Submission deadline", close),
              _field("Estimate (INR)", unit["estimate"])]
    if unit["emd_conflicts"]:
        parts.append("<dt>Bid deposit (EMD)</dt><dd>Unresolved · Check both sources<ul>")
        for claim in unit["emd_conflicts"]:
            parts.append("<li>" + _anchor(claim["url"], f'₹{claim["amount"]}') + "</li>")
        parts.append("</ul></dd>")
    elif unit["emd"] is not None or "emd_percent" not in unit:
        parts.append(_field("Bid deposit (INR)", unit["emd"]))
    if "emd_percent" in unit:
        separate_basis = unit["emd_conflicts"] or unit["emd"] is not None
        parts.append(_field("Reported EMD basis" if separate_basis else "Bid deposit (EMD)",
                            f'{unit["emd_percent"]}% of tender value'))
    parts.append("</dl>")
    if unit["changes"]:
        parts.append(f'<h3>Deadline history · Lot {code}</h3><ol>')
        for change in unit["changes"]:
            source = change["evidence"]
            parts.append('<li>From ' + clock(change["from"]) + ' to ' + clock(change["to"]) +
                         " · " + _anchor(source["url"], source["label"]) + "</li>")
        parts.append("</ol>")
    if route := unit["bidding_route"]:
        parts.append(f'<h3>Bidding route · Lot {code}</h3><p>' +
                     _anchor(route["listing"], route["destination"] + " listing") +
                     " · " + _anchor(route["instructions"], "NIT instructions · page 2") +
                     "</p><p>The transaction link and current bidding status are unverified.</p>")
    parts.append(f'<h3>Documents · Lot {code}</h3>')
    if unit["health"] != "unknown":
        parts.append("<p>Source check · " + escape(unit["health"]) + "</p>")
    if not unit["documents"]:
        parts.append("<p>No linked files confirmed.</p>")
    else:
        parts.append("<ul>" + "".join(_document(f) for f in unit["documents"]) + "</ul>")
    for gap in unit["missing"]:
        parts.append("<p>" + escape(gap["name"]) + " · " + gap["status"] + " · " +
                     _anchor(gap["cited_by"], "See reference") + "</p>")
    parts.extend("<p>" + escape(note) + "</p>" for note in unit["notes"])
    return "".join(parts) + "</section>"


def render(view):
    parts = ['<article style="overflow-wrap:anywhere">', '<h1>' + escape(view["title"]) + '</h1>',
             '<p>Archived · ' + escape(view["issuer"]) + ' · ' + escape(view["reference"]) + '</p>',
             '<p>' + _anchor(view["permalink"], "Permanent link") + ' · ' +
             _anchor(view["source"], "Issuer listing") + '</p>', '<h2>Summary</h2><dl>',
             _field("Canonical ID", view["canonical_id"]), _field("Portal ID", view["portal_id"]),
             _field("Notice issue date", view["issued"])]
    if view["published_ist"]:
        parts.append(_field("Published", view["published_ist"].replace("T", " ") + " IST"))
    if view["revision"]:
        parts.append(_field("Projection revision", view["revision"]))
    parts += [_field("First seen", view["first_seen"]), _field("Last verified", view["checked"]), "</dl>"]
    if view["retired"]:
        parts.append("<p>Retired tender · Archived for reference</p>")
    for name, relation in view["relations"].items():
        parts.append("<p>" + _anchor(relation["url"], name.capitalize() + " · " + relation["id"]) + "</p>")
    parts.extend(_lot(unit, view["retired"]) for unit in view["lots"])
    parts.append("<p>The archive may omit files or later changes. Confirm terms with the issuer.</p></article>")
    return "".join(parts)
