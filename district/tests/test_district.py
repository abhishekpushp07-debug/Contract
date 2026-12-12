from base64 import b64decode, b64encode
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from district import inspect
from district.fixtures import fixture, page
from district.proofs import Mismatch, prove, verify
from sources.onboarding import evaluate


HOME = "https://district.example/east/"
NOTICES = HOME + "notices/"
TENDER = HOME + "tenders/"
PAST = HOME + "past/"
MENU = '<ul><li><a>Notices</a><ul><li><a href="tenders/">Tenders</a></li></ul></li></ul>'
HISTORY = '<a href="/east/past/">Archive</a>'
TABLE = ('<table><tr><th>Title</th><th>End Date</th></tr>'
         '<tr><td>Hall painting</td><td>2026-01-01</td></tr></table>')


def board(*pages):
    return inspect(dict(pages=list(pages)))


def history(table=TABLE, current=HISTORY):
    return board(page(HOME, MENU), page(TENDER, current), page(PAST, table))


def codes(result):
    return {warning["code"] for warning in result["warnings"]}


class Navigation(unittest.TestCase):
    def test_three_omissions_and_repeatability(self):
        for n, target in enumerate(("notices", "tender", "archive.items"), 1):
            with self.subTest(n=n):
                report = prove(n)
                self.assertEqual(report, prove(n))
                self.assertEqual(report["fixture"], fixture(n))
                self.assertEqual(report["decision"], inspect(report["fixture"]))
                self.assertEqual(report["mutation_detected"], "Removed " + target)
                damaged = deepcopy(report["decision"])
                if n == 3:
                    damaged["archive"]["items"].pop()
                else:
                    del damaged[target]
                with self.assertRaises(Mismatch):
                    verify(n, damaged)

    def test_scope_keys_and_exact_citations(self):
        home = page(HOME, '<a href="notices/">Notices</a>', NOTICES)
        for key in ("buyer", "tenant", "source_id", "selector", "url"):
            altered = deepcopy(home)
            altered["identity"]["links"][1][key] += "other"
            self.assertIsNone(board(altered)["notices"])
        home["identity"]["links"][1]["evidence"]["kind"] = "third_party"
        self.assertIn("uncited_target", codes(board(home)))
        home["identity"]["links"][0]["evidence"]["kind"] = "third_party"
        with self.assertRaises(ValueError):
            board(home)

    def test_no_cross_scope_join_or_duplicate(self):
        for key in ("buyer", "tenant", "source_id", "selector"):
            target = page(TENDER, HISTORY)
            for item in (target["identity"]["candidates"][0], target["identity"]["links"][0],
                         target["request"]):
                item[key] += "-other"
            target["capture"]["source_key"] = evaluate(target["identity"])["profiles"][0]["source_key"]
            with self.assertRaises(ValueError):
                board(page(HOME, MENU), target)
        with self.assertRaises(ValueError):
            board(page(HOME, MENU), page("https://other.example/east/tenders/", HISTORY))
        with self.assertRaises(ValueError):
            board(page(HOME, MENU), page(HOME, MENU))

    def test_public_access_and_adapter_limits(self):
        for key, value in (("access", "private"), ("access", None), ("max_bytes", 1)):
            home = dict(page(HOME, MENU, TENDER), **{key: value})
            result = board(home)
            self.assertEqual(result["status"], "held")
            self.assertNotIn("Tenders", json.dumps(result))
        private = dict(page(TENDER, HISTORY), access="private")
        blocked = board(page(HOME, MENU, TENDER), private)
        self.assertIsNone(blocked["tender"])
        self.assertEqual(blocked["status"], "partial")
        for key, value in (("observed_at", None), ("mime", "text/csv")):
            home = page(HOME, MENU, TENDER)
            home["capture"][key] = value
            self.assertIsNone(board(home)["tender"])
        home = page(HOME, MENU, TENDER)
        home["capture"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            board(home)
        with self.assertRaises(ValueError):
            board(*([home] * 17))

    def test_hidden_ancestors_and_inert_markup(self):
        for tag in ('title', 'head', 'div hidden', 'div inert', 'div class="hidden" class="active"',
                    'div aria-hidden="TRUE"', 'div style="display: None !important"',
                    'div style="visibility: hidden;"', 'template', 'noscript', 'script', 'textarea'):
            with self.subTest(tag=tag):
                html = f'<{tag}>{MENU}</{tag.split()[0]}><a href="about/">About</a>'
                seen = board(page(HOME, html, TENDER))
                self.assertIsNone(seen["notices"])
                self.assertNotIn("Tenders", json.dumps(seen))
        result = history(current='<a class="btn" class="past" href="/east/past/">Archive</a>')
        self.assertEqual(result["archive"]["url"], PAST)

    def test_failed_markup_and_login_cannot_supply_routes(self):
        for fragment in ('<h1>Log<span>in</span></h1>', '<title>Login</title>', '<div>Access denied</div>',
                         '<input type="password">', '<a href="/left" href="/right">Notices</a>',
                         '<base href="https://district.example/">', '<p hidden>', '<a href="/">',
                         '<div data-tenant="wrong">A</div>'):
            with self.subTest(fragment=fragment):
                self.assertIsNone(board(page(HOME, fragment + MENU, TENDER))["tender"])
        home = '<a href="/login/">Login</a><p>See the login guide.</p>' + MENU
        self.assertEqual(board(page(HOME, home, TENDER))["tender"]["url"], TENDER)

    def test_dangerous_references_never_published(self):
        for href in ("../east/notices/", "./notices/", "bad/../notices/", "/east//notices/",
                     "https://elsewhere.example/east/notices/", "//district.example/east/notices/",
                     "/east/notices/?auth=secret", "/east/notices/#secret", "javascript:secret",
                     "/east/%2e/notices/", "https://secret@district.example/east/notices/",
                     "notices/&#10;", r"\east\notices", "http://district.example/east/notices/"):
            with self.subTest(href=href):
                seen = board(page(HOME, f'<a href="{href}">Notices</a>',
                                  NOTICES, "https://elsewhere.example/east/notices/"))
                self.assertIsNone(seen["notices"])
                self.assertNotIn("secret", json.dumps(seen))

    def test_ambiguous_destinations_with_repeated_labels(self):
        one = '<a href="notices/">Notices</a>'
        two = '<a href="/east/public/">Notices</a>'
        self.assertEqual(board(page(HOME, one * 2, NOTICES))["notices"]["url"], NOTICES)
        conflict = board(page(HOME, one + two, NOTICES, HOME+"public/"))
        self.assertIsNone(conflict["notices"])
        self.assertIn("ambiguous_notices", codes(conflict))
        both = MENU.replace("</ul>", '<li><a href="two/">Tenders</a></li></ul>', 1)
        self.assertIsNone(board(page(HOME, both, TENDER, HOME+"two/"))["tender"])

    def test_menu_controls_are_not_destinations(self):
        for caption in ("Notices", "सूचनाएँ", "सूचना / Notices"):
            home = page(HOME, MENU.replace("Notices", caption).replace("Tenders", " निविदा "), TENDER)
            result = board(home)
            self.assertEqual(result["notices"]["label"], caption)
            self.assertIsNone(result["notices"]["url"])
            self.assertEqual(result["tender"]["label"], " निविदा ")
            self.assertEqual(result["tender"]["parent"], result["notices"]["ordinal"])
        self.assertIsNone(board(page(HOME, '<a href="#">Notices</a>'))["notices"])
        self.assertIsNone(board(page(HOME, MENU.replace("Tenders", "Tender recruitment"), TENDER))["tender"])

    def test_foreign_branches_do_not_supply_categories_or_archives(self):
        jobs = '<nav><ul><li><a href="/jobs/">Recruitment</a><ul><li>{}</li></ul></li></ul></nav>'
        related = '<ul><li><a href="#">Tenders</a><ul><li>{}</li></ul></li></ul>'
        for fragment in (HISTORY, related.format(HISTORY)):
            result = history(current=jobs.format(fragment) + "<h1>Current tenders</h1>")
            self.assertIsNone(result["archive"])
            self.assertIn("unrelated_branch", codes(result))
            self.assertNotIn("Hall painting", json.dumps(result))
        category = jobs.format('<a href="/east/tenders/">Tenders</a>')
        result = board(page(HOME, '<a href="notices/">Notices</a>'), page(NOTICES, category, TENDER))
        self.assertIsNone(result["tender"])
        self.assertEqual(history(current=related.format(HISTORY))["archive"]["url"], PAST)

    def test_recruitment_archive_landmark_is_not_a_tender_archive(self):
        jobs_url = "https://district.example/past-notices/recruitment/"
        jobs = ('<nav aria-label="Recruitment"><h2>Recruitment</h2>'
                '<a href="/past-notices/recruitment/">Archive</a></nav>')
        foreign = page(jobs_url, TABLE.replace("Hall painting", "Interview shortlist"))
        captured = [page(HOME, MENU), page(TENDER, jobs), foreign]
        result = board(*captured)
        self.assertIsNone(result["archive"])
        self.assertIn("unrelated_branch", codes(result))
        self.assertNotIn("Interview shortlist", json.dumps(result))
        # The valid sibling must survive even when both destinations are cited.
        nearby = jobs + '<nav aria-label="Tenders"><h2>Tenders</h2>' + HISTORY + '</nav>'
        result = board(page(HOME, MENU), page(TENDER, nearby), foreign, page(PAST, TABLE))
        self.assertEqual(result["archive"]["url"], PAST)
        self.assertEqual(result["archive"]["items"][0]["title"], "Hall painting")
        self.assertNotIn("Interview shortlist", json.dumps(result))

    def test_branch_cues_apply_independently(self):
        for fragment in ('<nav aria-label="Recruitment">{}</nav>',
                         '<section aria-label="Jobs"><nav aria-label="Tenders">{}</nav></section>',
                         '<section><h2>Recruit<span>ment</span></h2><div>{}</div></section>',
                         '<h2>Recruitment</h2><h3>Tenders</h3>{}',
                         '<aside><header><h2>भर्ती</h2></header>{}</aside>',
                         '<nav aria-label="भर्ती">{}</nav>',
                         '<nav aria-label="भरती">{}</nav>',
                         '<nav><h2 aria-label="भरती"></h2>{}</nav>',
                         '<div role="navigation" aria-label="Employment opportunities">{}</div>',
                         '<div><div role="heading">Recruitment</div>{}</div>',
                         '<ul class="jobs-menu"><li>{}</li></ul>',
                         '<span id="group">Vacancies</span><nav aria-labelledby="group">{}</nav>'):
            with self.subTest(fragment=fragment):
                result = history(current=fragment.format(HISTORY))
                self.assertIsNone(result["archive"])
                self.assertNotIn("Hall painting", json.dumps(result))
                self.assertIn("unrelated_branch", codes(result))
        unrelated = '<a href="/east/past-notices/recruitment/">Archive</a>'
        self.assertIsNone(board(page(HOME, MENU),
                                page(TENDER, unrelated, HOME + "past-notices/recruitment/"))["archive"])
        self.assertFalse((history("<h1>Recruitment</h1>" + TABLE)["archive"] or {}).get("items"))
        wrong = '<nav aria-label="Recruitment"><a href="/east/tenders/">Tenders</a></nav>'
        result = board(page(HOME, '<a href="notices/">Notices</a>'), page(NOTICES, wrong, TENDER))
        self.assertIsNone(result["tender"])

    def test_tender_section_can_follow_an_unrelated_branch(self):
        for fragment in ('<h2>Recruitment</h2><h2>Tenders</h2>{}',
                         '<nav><h2>Recruitment</h2></nav><div>{}</div>',
                         '<h2 hidden>Recruitment</h2><div>{}</div>',
                         '<nav aria-labelledby="active"><h2 id="active">Tenders</h2>{}</nav>'):
            with self.subTest(fragment=fragment):
                self.assertEqual(history(current=fragment.format(HISTORY))["archive"]["url"], PAST)

    def test_invalid_hidden_and_unconnected_archive(self):
        past = page(PAST, TABLE)
        result = board(page(HOME, MENU), past, page(TENDER, '<a href="/">Contact</a>'))
        self.assertIsNone(result["archive"])
        self.assertNotIn("Hall painting", json.dumps(result))
        for html in (TABLE.replace("<tr><td>", "<tr hidden><td>"),
                     TABLE.replace("</td>", "", 1), TABLE + TABLE):
            result = history(html)
            self.assertFalse((result["archive"] or {}).get("items"))
        with patch("socket.getaddrinfo", side_effect=AssertionError("network access")):
            result = board(page(HOME, MENU), past, page(TENDER, HISTORY))
        self.assertEqual(result["archive"]["items"][0]["page"], 2)

    def test_unknown_dates_and_status(self):
        for date in ("", "2026-02-30", "03/05/2026", "2027-01-01"):
            result = history(TABLE.replace("2026-01-01", date))
            self.assertIsNone(result["archive"]["items"][0]["expired"])
            self.assertTrue(result["warnings"])
        extra = TABLE.replace("</th></tr>", "</th><th>Status</th><th>Other</th></tr>")
        extra = extra.replace("</td></tr>", "</td><td>Open</td><td>任意</td></tr>")
        result = history(extra)
        self.assertIn("status_unresolved", codes(result))
        self.assertIn("unknown_column", codes(result))
        self.assertEqual(result["archive"]["items"][0]["fields"][-1]["raw"], "任意")
        self.assertIsNone(result["archive"]["items"][0]["expired"])

    def test_archive_only_uses_selected_capture(self):
        panel = fixture(3)
        archived = panel["pages"][-1]["capture"]
        html = b64decode(archived["body_b64"]).decode()
        archived["body_b64"] = b64encode(html.replace("Public hall", "Market").encode()).decode()
        result = inspect(panel)
        self.assertEqual(result["archive"]["items"][1]["title"], "Market lighting")
        self.assertFalse(result["fetch_allowed"])
        self.assertFalse(result["publish_allowed"])
        self.assertIsNone(result["coverage"])
