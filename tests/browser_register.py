"""Local production browser checks for the public source register. Block external traffic."""
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

base = "http://127.0.0.1:" + str(int(os.environ.get("PORT", "3000")))
capture_dir = os.getenv("CAPTURE_DIR")


def check_layout(page, label, width):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Page overflow"
    filters = page.get_by_role("complementary", name="Coverage filters").bounding_box()
    results = page.get_by_role("region", name="Source checks").bounding_box()
    assert (filters["x"] + filters["width"] <= results["x"] or
            filters["y"] + filters["height"] <= results["y"]), "Filters overlap results"
    if capture_dir:
        page.screenshot(path=str(Path(capture_dir) / f"{label}-{width}.png"), full_page=label != "register")


def check(browser, width):
    ctx = browser.new_context(viewport={"width": width, "height": 850}, reduced_motion="reduce")
    page = ctx.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    page.goto(base + "/", wait_until="networkidle")
    page.locator(".about-link").click()
    page.get_by_role("link", name="View source coverage").click()
    page.wait_for_load_state("networkidle")
    expect(page.get_by_role("link", name="Coverage", exact=True)).to_have_attribute("aria-current", "page")
    cards = page.locator("article[data-source-id]")
    expect(cards).to_have_count(10)
    expect(page.get_by_role("status")).to_contain_text("8 sources")
    check_layout(page, "register", width)
    state = page.get_by_label("State or union territory")
    buyer = page.get_by_label("Department or office")
    state.select_option(label="Jharkhand")
    expect(cards).to_have_count(1)
    dumka = cards.first
    expect(dumka).to_contain_text("Refresh failed · HTTP 503")
    expect(dumka).to_contain_text("7 earlier invitations retained across offices")
    expect(dumka).to_contain_text("This sample shows 1 for this department")
    expect(dumka.get_by_role("link", name=re.compile("Issuer page"))).to_have_attribute(
        "href", "https://dumka.nic.in/notice_category/tenders/")
    summary = dumka.locator("summary")
    expect(summary).to_contain_text("21:04:10 UTC")
    expect(summary).to_contain_text("20:59:51 UTC")
    summary.focus()
    page.keyboard.press("Enter")
    expect(dumka.get_by_text("Recall unmeasured", exact=False)).to_be_visible()
    check_layout(page, "dumka", width)
    buyer.select_option("dumka-education")
    expect(page).to_have_url(re.compile("buyer=dumka-education"))
    with page.expect_download() as pending:
        page.get_by_role("link", name="Download JSON for these filters").click()
    exported = json.loads(pending.value.path().read_text())
    assert exported["recordCount"] == 1 and exported["rows"][0]["retainedCount"] == 7
    assert parse_qs(urlsplit(pending.value.url).query) == {
        "state": ["Jharkhand"], "buyer": ["dumka-education"], "revision": [exported["revision"]]}
    dumka.get_by_role("link", name="10/civil/2026").click()
    expect(page.get_by_role("dialog")).to_contain_text("10/civil/2026")
    page.go_back(wait_until="networkidle")
    expect(state).to_have_value("Jharkhand")
    expect(buyer).to_have_value("dumka-education")
    buyer.select_option("meghalaya-pwd")
    expect(cards).to_have_count(0)
    expect(page.get_by_role("heading", name="No matching sources")).to_be_visible()
    page.go_back()
    expect(cards).to_have_count(1)
    expect(buyer).to_have_value("dumka-education")
    page.get_by_role("link", name="Clear filters").click()
    expect(cards).to_have_count(10)
    expect(state).to_be_focused()
    state.select_option(label="Ladakh")
    expect(page.get_by_role("heading", name="No sources listed for Ladakh")).to_be_visible()
    check_layout(page, "empty", width)
    state.select_option(label="Meghalaya")
    expect(cards).to_have_count(3)
    expect(page.get_by_role("status")).to_contain_text("1 source")
    buyer.select_option("meghalaya-pwd")
    expect(cards).to_have_count(1)
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(1)
    expect(cards).to_contain_text("Central Road Branch")
    page.locator(".about-link").click()
    expect(page.get_by_role("dialog")).to_contain_text("Unmeasured")
    page.keyboard.press("Escape")
    page.get_by_role("link", name="Portals", exact=True).click()
    page.get_by_role("link", name="Coverage", exact=True).click()
    expect(cards).to_have_count(10)
    for param in ["state=Bihar&state=private", "revision=private", "buyer=private"]:
        page.goto(base + "/coverage?" + param, wait_until="networkidle")
        expect(cards).to_have_count(0)
        expect(page.locator("main")).not_to_contain_text("private")
        expect(page.get_by_role("link", name="Open the published register")).to_have_attribute("href", "/coverage")
    assert not errors, errors
    ctx.close()
    print("Passed register", width, "px")


with sync_playwright() as pw:
    chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"), headless=True)
    for width in (1440, 390, 320):
        check(chromium, width)
    chromium.close()
