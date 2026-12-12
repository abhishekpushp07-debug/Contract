"""Run against a local production build with Python Playwright. No publisher requests."""
import os
import re
from pathlib import Path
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
    assert not errors, errors
    print("Passed",width,"px")
    ctx.close()


with sync_playwright() as pw:
    chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"),headless=True)
    for width in (1440,390,320):
        check(chromium,width)
    chromium.close()
