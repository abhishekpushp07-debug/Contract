"""Synthetic district pages for deterministic, offline exercises."""
from base64 import b64encode

from sources.onboarding import evaluate


def page(url, html, *targets, municipal=False):
    """Build one test page. Extra URLs represent independent directory citations."""
    scope = dict(buyer="valley-office", source_id="district-board", tenant="north", selector="public")
    if municipal:
        scope.update(buyer="valley-corporation", source_id="municipal-board")
    links = [dict(scope, url=address, evidence=dict(kind="official",
                  source="Sample district directory", page=i, observed_at="2026-05-01T09:00:00Z"))
             for i, address in enumerate((url, *targets), 1)]
    identity = dict(candidates=[dict(scope, url=url, display_name="North Valley")], links=links)
    key = evaluate(identity)["profiles"][0]["source_key"]
    capture = dict(url=url, source_key=key, mime="text/html",
                   body_b64=b64encode(html.encode()).decode(),
                   observed_at="2026-05-03T08:00:00Z", fetched_at="2026-05-03T08:00:01Z",
                   processed_at="2026-05-03T08:01:00Z")
    return dict(access="public", identity=identity, request=dict(scope, operation="listing"),
                capture=capture)


def fixture(n):
    home = "https://valley.example/north/"
    notices = home + "notices/"
    tenders = notices + "works/"
    archive = home + "past-notices/works/"
    landing = '<nav><a href="/north/about/">About</a><a href="notices/">Notices</a></nav>'
    if n == 1:
        return dict(pages=[page(home, landing, notices)])
    if n == 2:
        categories = """<main><h1>Notices</h1><ul>
          <li><a href="jobs/">Recruitment</a></li>
          <li><a href="works/"><span>Tenders</span></a></li>
          <li><a href="results/">Recruitment results</a></li>
        </ul></main>"""
        return dict(pages=[page(home, landing), page(notices, categories, tenders)])
    if n == 3:
        menu = """<nav><ul><li><a href="#">सूचनाएं</a><ul>
          <li><a href="vacancies/">भर्ती</a></li>
          <li><a href="notices/works/">निविदाएं</a></li>
        </ul></li></ul></nav>"""
        current = '<main><h1>Tenders</h1><a href="/north/past-notices/works/">Archive</a></main>'
        past = """<main><h1>Past Notices</h1><table>
          <thead><tr><th>Title</th><th>Description</th><th>Start Date</th>
          <th>End Date</th><th>File</th></tr></thead><tbody>
          <tr><td>पुस्तकालय की मरम्मत</td><td>उत्तर खंड</td><td>04/03/2026</td>
          <td>22/03/2026</td><td><a href="library.pdf">देखें</a></td></tr>
          <tr><td>Public hall lighting</td><td>Supply &amp; fitting</td><td>2026-03-09</td>
          <td>2026-04-17</td><td>Office copy</td></tr>
        </tbody></table></main>"""
        return dict(pages=[page(home, menu), page(tenders, current), page(archive, past)])
    from .examples import table_fixture
    return table_fixture(n)
