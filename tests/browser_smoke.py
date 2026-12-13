"""Run against a local production build with Python Playwright. No publisher requests."""
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright, expect


base = "http://127.0.0.1:" + str(int(os.environ.get("PORT", "3000")))
capture_dir = os.getenv("CAPTURE_DIR")


def capture(page, label):
    if capture_dir:
        page.screenshot(path=str(Path(capture_dir) / (label + ".png")))


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Page overflow"
    for dialog in page.locator("dialog[open]").all():
        assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth"), "Dialog overflow"


def check_buyers(page, width):
    """Printed buyer filters work on the same labelled invitations in either catalogue."""
    page.goto(base + '/', wait_until="networkidle")
    mobile = width < 700
    label = "National Law School of India University"
    if mobile:
        page.locator(".filter-toggle").click()
    button = page.locator("#filter-form").get_by_role("button", name=re.compile(r"^Department\b"))
    button.click()
    chooser = page.get_by_role("dialog", name="Choose department")
    entry = chooser.get_by_label("Search department names")
    entry.fill("school law")
    choice = chooser.get_by_role("button", name=re.compile(re.escape(label)))
    expect(choice).to_be_visible()
    fits(page)
    capture(page, f"buyer-menu-{width}")
    page.keyboard.press("Escape")
    expect(chooser).to_have_count(0)
    expect(button).to_be_focused()
    button.click()
    entry.fill("school law")
    expect(chooser.get_by_role("status")).to_have_text("1 name")
    entry.press("Enter")
    expect(chooser).to_have_count(0)
    cards = page.locator("[data-tender-id]")
    expect(cards).to_have_count(2)
    expect(chooser).to_have_count(0)
    expect(button).to_be_focused()
    if mobile and page.locator(".filter-toggle").get_attribute("aria-expanded") == "true":
        page.get_by_role("button", name="Show results").click()
    assert parse_qs(urlsplit(page.url).query)["buyer"] == [label]
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(2)
    assert set(cards.evaluate_all("els => els.map(e => e.dataset.tenderId)")) == {
        "nlsiu-academic-2025", "nlsiu-walkway-2023"
    }
    fits(page)
    capture(page, f"buyer-results-{width}")
    target = page.locator('[data-tender-id="nlsiu-academic-2025"]')
    target.get_by_role("button", name=re.compile("^Save ")).click()
    page.get_by_role("button", name=re.compile("^Saved")).first.click()
    expect(cards).to_have_count(1)
    if mobile:
        page.locator(".filter-toggle").click()
    button.click()
    entry.fill("school law")
    choice.click()
    expect(chooser).to_have_count(0)
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(1)
    target.get_by_role("button", name=re.compile("^View ")).click()
    page.get_by_role("button", name="View all tenders from this department").click()
    expect(cards).to_have_count(2)
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert parse_qs(urlsplit(page.url).query) == {"buyer": [label]}
    page.get_by_role("button", name=re.compile("^Remove .*National Law School")).click()
    expect(cards).to_have_count(12)
    assert "buyer=" not in page.url
    fits(page)


def check_portals(page, width):
    page.goto(base + "/?tender=bsbccl-nit04-2026&lot=02", wait_until="networkidle")
    dialog = page.get_by_role("dialog")
    expand = dialog.locator("summary").filter(has_text="Bidding instructions and corrections")
    expand.click()
    instructions = dialog.get_by_role("link", name=re.compile("^Original instructions"))
    expect(instructions).to_have_attribute("href", re.compile(r"#page=2$"))
    expect(dialog.get_by_text(re.compile("Bihar eProc2")).first).to_be_visible()
    corrections = dialog.get_by_role("link", name=re.compile("^Correction issued"))
    expect(corrections).to_have_count(2)
    expect(corrections.first).to_contain_text("26 May 2026")
    expect(corrections.last).to_contain_text("13 Jun 2026")
    expect(dialog.get_by_role("link", name="Issuer’s amendments board")).to_have_attribute(
        "href", re.compile("NewCorrigendumInfo"))
    expand.evaluate("el => el.scrollIntoView({block:'start'})")
    fits(page)
    capture(page, f"trace-lot-02-{width}")
    dialog.locator('[data-lot-id="01"]').click()
    expand.click()
    expect(instructions).to_be_visible()
    expect(corrections).to_have_count(0)
    expect(dialog.get_by_text(re.compile("No correction for this lot"))).to_be_visible()
    expect(dialog.locator(".timeline")).to_have_count(0)
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Portals", exact=True).click()
    expect(page.get_by_role("heading", name="Tender portals", exact=True)).to_be_visible()
    page.wait_for_load_state("networkidle")
    fits(page)
    entries = page.locator("article[data-portal-id]")
    expect(entries).to_have_count(127)
    capture(page, f"portal-directory-{width}")
    page.get_by_label("Area", exact=True).select_option(label="India")
    page.get_by_label("Sector", exact=True).select_option(label="Railways")
    page.get_by_label("Group", exact=True).select_option(label="Sector")
    page.get_by_label("Search portals", exact=True).fill("IREPS")
    expect(entries).to_have_count(1)
    expect(entries.first.get_by_role("link").first).to_have_attribute("href", "https://www.ireps.gov.in/")
    assert parse_qs(urlsplit(page.url).query) == {
        "area": ["India"], "sector": ["Railways"], "group": ["Sector"], "q": ["IREPS"]}
    page.reload(wait_until="networkidle")
    expect(entries).to_have_count(1)
    fits(page)
    capture(page, f"portal-railways-{width}")
    page.get_by_label("Area", exact=True).select_option(label="Bihar")
    expect(entries).to_have_count(0)
    page.get_by_role("button", name="Clear search and filters").click()
    expect(entries).to_have_count(127)
    page.get_by_role("link", name="Saved", exact=True).click()
    expect(page.get_by_role("button", name=re.compile("^Saved")).first).to_have_attribute(
        "aria-current", "page")
    fits(page)


def check(browser, width):
    mobile = width < 700
    ctx = browser.new_context(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page = ctx.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + '/', wait_until='networkidle')
    cards = page.locator("[data-tender-id]")
    expect(cards).to_have_count(12)
    fits(page)
    capture(page, f"discover-{width}")
    page.get_by_text("Load more tenders", exact=True).click()
    expect(cards.nth(12)).to_be_visible()
    assert len(set(cards.evaluate_all("els => els.map(e => e.dataset.tenderId)"))) == cards.count()
    page.get_by_label("Search tenders").fill("सहरसा संग्रहालय")
    card = page.locator('[data-tender-id="bsbccl-nit04-2026"]')
    expect(card).to_contain_text("22 Jun 2026")
    expect(card).to_contain_text("23,61,700")
    fits(page)
    card.get_by_role("button", name="Save NIT-04/2026-27").click()
    card.get_by_role("button", name="View NIT-04/2026-27").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.locator(".timeline li")).to_have_count(2)
    expect(dialog.locator('.deadline')).to_contain_text('22 Jun 2026')
    expect(dialog.get_by_text('Official source')).to_have_attribute('href',re.compile('^https://bsbccl[.]bihar[.]gov[.]in/'))
    fits(page)
    if capture_dir:
        page.wait_for_timeout(2400)
    capture(page, f"detail-{width}")
    dialog.locator('[data-lot-id="01"]').click()
    expect(dialog.locator('.deadline')).to_contain_text('10 Jun 2026')
    expect(dialog.locator(".timeline li")).to_have_count(0)
    assert "lot=01" in page.url
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    page.get_by_role('button', name=re.compile('^Saved')).first.click()
    expect(cards).to_have_count(1)
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(1)
    page.get_by_role("button", name="Unsave NIT-04/2026-27").click()
    expect(cards).to_have_count(0)
    page.get_by_role("button", name="Discover", exact=True).click()
    expect(cards).to_have_count(12)
    page.get_by_role("button",name="Compact view").click()
    expect(page.get_by_role("button",name="Compact view")).to_have_attribute("aria-pressed","true")
    if mobile:
        page.locator(".filter-toggle").click()
    state = page.get_by_label("State or union territory", exact=True)
    state.select_option("Bihar")
    expect(page.locator('article.result').first).to_contain_text('Bihar')
    expect(page.locator('.result').filter(has_text='National Law School')).to_have_count(0)
    district = page.get_by_label("Worksite district", exact=True)
    district.select_option(label="Saharsa")
    expect(card).to_contain_text("22 Jun 2026")
    expect(card).not_to_contain_text("Darbhanga district")
    assert "district=Saharsa" in page.url
    fits(page)
    capture(page, f"district-{width}")
    if mobile:
        page.get_by_role("button",name="Show results").click()
    page.reload(wait_until="networkidle")
    expect(card).to_contain_text("22 Jun 2026")
    if mobile:
        page.locator(".filter-toggle").click()
    district.select_option(label="Darbhanga")
    expect(card).to_contain_text("10 Jun 2026")
    state.select_option("Karnataka")
    expect(district).to_have_value("")
    expect(card).to_have_count(0)
    assert "district=" not in page.url
    if mobile:
        page.get_by_role("button",name="Show results").click()
    page.get_by_label("Search tenders").fill("Zz-987654321-nomatch")
    expect(cards).to_have_count(0)
    page.get_by_text("Clear search and filters", exact=True).click()
    expect(cards).to_have_count(12)
    page.locator(".about-link").click()
    page.locator("details.coverage summary").click()
    expect(page.locator("details.coverage tbody tr")).to_have_count(36)
    fits(page)
    capture(page, f"coverage-{width}")
    page.keyboard.press("Escape")
    page.goto(base + "/?tender=bsbccl-nit04-2026&lot=09")
    expect(page.get_by_text("This lot is unavailable.",exact=False)).to_be_visible()
    expect(dialog.locator('.deadline')).to_have_count(0)
    page.goto(base + "/?district=Saharsa&tender=bsbccl-nit04-2026")
    expect(dialog.locator('.deadline')).to_contain_text('22 Jun 2026')
    expect(dialog.locator('.timeline li')).to_have_count(2)
    page.goto(base + "/?district=Patna&tender=bsbccl-nit04-2026")
    expect(dialog.get_by_text("This tender is unavailable", exact=True)).to_be_visible()
    expect(dialog.locator('.deadline')).to_have_count(0)
    check_buyers(page, width)
    check_portals(page, width)
    assert not errors, errors
    print("Passed",width,"px")
    ctx.close()


with sync_playwright() as pw:
    chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"),headless=True)
    for width in (1440,390,320):
        check(chromium,width)
    chromium.close()
