"""Run on the local production sample with Python Playwright. Never open publisher sites."""
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

base = "http://127.0.0.1:" + str(int(os.environ.get("PORT", "3000")))
capture_dir = os.getenv("CAPTURE_DIR")


def inspect(page, label, width):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for element in page.locator("dialog[open], .advanced-body, .buyer-list").all():
        assert element.evaluate("el => el.scrollWidth <= el.clientWidth")
    if capture_dir:
        page.screenshot(path=str(Path(capture_dir) / f"{label}-{width}.png"))


def check(browser, width, height):
    mobile = width <= 700
    ctx = browser.new_context(viewport={"width": width, "height": height},
                              reduced_motion="reduce" if mobile else "no-preference")
    page = ctx.new_page()
    errors = []
    page.set_default_timeout(5000)
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + "/", wait_until="networkidle")
    cards = page.locator("[data-tender-id]")
    toggle = page.locator(".filter-toggle")
    more = page.get_by_role("button", name="More filters", exact=True)
    national = page.get_by_role("radio", name="National", exact=True)
    state = page.get_by_label("State or union territory", exact=True)
    department = page.get_by_role("button", name="Department", exact=True)
    dialog = page.get_by_role("dialog")
    apply = dialog.get_by_role("button", name="Apply filters")

    def expand():
        if mobile and toggle.get_attribute("aria-expanded") == "false":
            toggle.click()

    def collapse():
        if mobile:
            page.get_by_role("button", name="Show results").click()

    expand()
    page.get_by_role("radio", name="All", exact=True).press("ArrowRight")
    expect(national).to_be_checked()
    expect(cards).to_have_count(4)
    assert national.bounding_box()["y"] < state.bounding_box()["y"]
    state.select_option("Meghalaya")
    expect(cards).to_have_count(0)
    expect(national).to_be_checked()
    page.go_back()
    expect(cards).to_have_count(4)
    expand()
    expect(state).to_have_value("")
    for term, link in [("CPWD", "https://etender.cpwd.gov.in/"), ("Indian Railways", "https://www.ireps.gov.in/")]:
        department.click()
        entry = dialog.get_by_label("Search department names")
        entry.fill(term)
        option = dialog.get_by_role("button", name=re.compile(term))
        expect(option).to_contain_text("0")
        entry.press("ArrowDown")
        expect(option).to_be_focused()
        option.press("Enter")
        expect(department).to_be_focused()
        collapse()
        expect(cards).to_have_count(0)
        expect(page.locator(".portal-link")).to_have_attribute("href", link)
        inspect(page, "empty-" + term.split()[0], width)
        page.reload(wait_until="networkidle")
        expect(page.locator(".portal-link")).to_have_attribute("href", link)
        expand()
    page.locator(".filters").get_by_role("button", name="Reset", exact=True).click()
    expect(cards).to_have_count(12)

    more.click()
    amounts = dialog.get_by_role("tab", name="Amounts")
    dates = dialog.get_by_role("tab", name="Dates")
    evidence = dialog.get_by_role("tab", name="Evidence")
    minimum = dialog.get_by_label("Minimum estimate", exact=True)
    maximum = dialog.get_by_label("Maximum estimate", exact=True)
    closing = dialog.get_by_label("Closing to", exact=True)
    amounts.press("Tab")
    expect(minimum).to_be_focused()
    minimum.fill("₹13,61,62,606")
    maximum.fill("10")
    inspect(page, "amounts", width)
    amounts.press("End")
    expect(evidence).to_be_focused()
    apply.click()
    expect(maximum).to_be_focused()
    expect(dialog.get_by_role("alert")).to_contain_text("minimum")
    maximum.fill("136162606")
    dialog.get_by_label("Minimum EMD").fill("2361700")
    amounts.press("ArrowRight")
    expect(dates).to_be_focused()
    expect(dialog.get_by_label("Submission start from")).to_be_disabled()
    dialog.get_by_label("Closing from", exact=True).fill("2026-06-22")
    closing.fill("2026-06-10")
    dates.press("ArrowRight")
    apply.click()
    expect(closing).to_be_focused()
    closing.fill("2026-06-22")
    dialog.get_by_label("Issued from", exact=True).fill("2026-04-30")
    inspect(page, "dates", width)
    dates.press("ArrowRight")
    dialog.get_by_label("Official documents").select_option("linked")
    dialog.get_by_label("Lots per tender").select_option("multiple")
    inspect(page, "evidence", width)
    if mobile:
        assert dialog.locator(".rail").evaluate("el => getComputedStyle(el, '::before').transitionDuration") == "0s"
    apply.click()
    expect(more).to_be_focused()
    collapse()
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("22 Jun 2026")
    expect(cards).to_contain_text("Lot 02")
    expect(page.locator(".chips")).to_contain_text("Issued from 30 Apr 2026")
    assert parse_qs(urlsplit(page.url).query)["estimateMin"] == ["136162606"]
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(1)
    inspect(page, "filtered", width)
    cards.get_by_role("button", name=re.compile("^Save ")).click()
    cards.get_by_role("button", name=re.compile("^View ")).click()
    expect(dialog.locator(".deadline")).to_contain_text("22 Jun 2026")
    expect(dialog).to_contain_text("Bid submission start · Unconfirmed")
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    page.get_by_role("button", name=re.compile("^Saved")).first.click()
    expand()
    more.click()
    maximum.fill("0")
    apply.click()
    collapse()
    expect(cards).to_have_count(0)
    expect(page.get_by_text("No matches in this saved list")).to_be_visible()
    page.go_back()
    expect(cards).to_have_count(1)
    page.go_back()
    expect(cards).to_contain_text("Lot 02")
    expand()
    more.click()
    dialog.get_by_role("button", name="Reset more filters").click()
    expect(minimum).to_have_value("")
    apply.click()
    expect(cards).to_have_count(12)
    page.goto(base + "/?closingFrom=2026-02-29")
    expect(page.get_by_text("Check your filters")).to_be_visible()
    expect(cards).to_have_count(0)
    assert not errors, errors
    print("Passed discovery", width, height)
    ctx.close()


def api_and_fallback(browser):
    ctx = browser.new_context(java_script_enabled=False)
    page = ctx.new_page()
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + "/")
    expect(page.locator(".result")).to_have_count(12)
    expect(page.locator("noscript p")).to_contain_text("Search opens the JSON archive")
    url = base + "/api/v1/tenders?"
    for params in ["estimateMin=-1", "closingFrom=2025-02-29", "lotStatus=open", "startTo=bad", "emdMin=0&emdMin=1"]:
        assert ctx.request.get(url + params).status == 400
    department = ctx.request.get(base + "/api/v1/buyers?scope=national&q=ISRO").json()
    assert department["items"] == [{"name": "Indian Space Research Organisation", "count": 0}]
    result = ctx.request.get(url + "scope=national&buyer=Indian+Space+Research+Organisation").json()
    assert result["total"] == 0
    assert result["departmentPortal"]["url"] == "https://www.isro.gov.in/ISRO_EN/Tenders.html"
    cursor = ctx.request.get(url).json()["next"]
    assert ctx.request.get(url + "documents=linked&cursor=" + cursor).status == 400
    result = ctx.request.get(url + "scope=national&estimateMax=250000&emdUnknown=only")
    assert result.json()["total"] == 1
    assert result.json()["items"][0]["id"] == "iitk-dec-49"
    assert result.json()["hasSubmissionStarts"] is False
    assert ctx.request.get(url + "startFrom=2020-01-01").json()["total"] == 0
    ctx.close()


with sync_playwright() as pw:
    chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"), headless=True)
    api_and_fallback(chromium)
    for viewport in [(1440, 900), (390, 844), (320, 640), (680, 340), (810, 920)]:
        check(chromium, *viewport)
    chromium.close()
