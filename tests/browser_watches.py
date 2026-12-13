"""Local production sample only. Exercise real archive checks with a reconstructed earlier baseline."""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

base = "http://127.0.0.1:" + str(int(os.environ.get("PORT", "3000")))
query = "q=museum&state=Bihar&district=Saharsa&category=Building+works&estimateMin=1&estimateUnknown=include&emdUnknown=exclude&sort=value"
storage = "contract.watches.v1"
capture = os.getenv("CAPTURE_DIR")
expect.set_options(timeout=12000)


def check(browser, width, height):
    ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce",
                              service_workers="block")
    page = ctx.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def local(route):
        req = route.request
        if req.url.startswith(base + "/") and req.method == "GET":
            route.continue_()
        else:
            errors.append("External request or unexpected method")
            route.abort()

    page.route("**/*", local)
    button = page.get_by_role("button", name="Watches", exact=True)
    dialog = page.get_by_role("dialog", name="Search watches")
    status = dialog.get_by_role("status")

    def click(label):
        dialog.get_by_role("button", name=label, exact=True).click()

    def fit():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for item in page.locator("dialog[open], dialog[open] .panel-head + div, .toolbar").all():
            assert item.evaluate("el => el.scrollWidth <= el.clientWidth")

    def watches():
        return json.loads(page.evaluate("k => localStorage.getItem(k)", storage))

    page.goto(base + "/?" + query, wait_until="networkidle")
    expect(page.locator(".result")).to_have_count(1)
    page.get_by_role("button", name="Save NIT-04/2026-27").click()
    saved = page.evaluate("localStorage.getItem('contract.saved.v1')")
    assert json.loads(saved) == ["bsbccl-nit04-2026"]
    fit()
    button.press("Enter")
    expect(dialog).to_contain_text("Include unknown estimates")
    expect(dialog).to_contain_text("Exclude unknown EMD")
    click("Watch this search")
    expect(status).to_contain_text("Watch saved")
    initial, = watches()
    assert parse_qs(initial["query"]) == parse_qs(query)
    assert initial["count"] == 1 and len(initial["history"]) == 2 and not initial["alerts"]
    expect(dialog.get_by_role("button", name="Already watching")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(button).to_be_focused()

    # Represent an earlier edition of this same archived lot before both real corrections.
    initial.update(checked="2026-05-01", history=[])
    initial["baseline"][0]["deadline"] = "2026-06-10T15:00"
    page.evaluate("([k,v]) => localStorage.setItem(k, JSON.stringify(v))", [storage, [initial]])
    page.goto(base + "/", wait_until="networkidle")
    button.click()
    click("Check archive")
    expect(status).to_have_text("2 new alerts.")
    dialog.locator("summary").filter(has_text="Alerts").click()
    links = dialog.locator("details[open] a")
    expect(links).to_have_count(2)
    for link in links.all():
        expect(link).to_have_attribute("href", "/?tender=bsbccl-nit04-2026&lot=02")
    expect(dialog.locator("details[open]")).to_contain_text("10 Jun 2026")
    expect(dialog.locator("details[open]")).to_contain_text("22 Jun 2026")
    fit()
    if capture:
        page.screenshot(path=str(Path(capture) / f"watches-{width}.png"))
    click("Check archive")
    expect(status).to_contain_text("No new alerts")
    assert len(watches()[0]["alerts"]) == 2
    click("Pause")
    expect(dialog.get_by_role("button", name="Check archive")).to_have_count(0)
    page.reload(wait_until="networkidle")
    button.click()
    expect(dialog).to_contain_text("Paused")
    click("Resume")
    expect(status).to_contain_text("Resumed")
    expect(dialog).to_contain_text("Alerts · 2")
    dialog.locator("h3 a").click()
    page.wait_for_load_state("networkidle")
    expect(page.locator(".result")).to_have_count(1)
    assert parse_qs(urlsplit(page.url).query) == parse_qs(query)
    expect(page.locator(".result")).to_contain_text("Lot 02")
    button.click()
    click("Delete")
    expect(status).to_have_text("Watch deleted.")
    page.keyboard.press("Escape")
    page.locator("nav button").filter(has_text="Saved").click()
    expect(page.locator(".result")).to_have_count(1)
    expect(page.locator(".cards")).to_have_attribute("aria-busy", "false")
    button.click()
    expect(dialog.get_by_role("button", name="Watch this search")).to_have_count(0)
    dialog.get_by_label("What to watch").select_option("bsbccl-nit04-2026")
    click("Watch this tender")
    expect(status).to_contain_text("Watch saved")
    only, = watches()
    assert only["query"] == "ids=bsbccl-nit04-2026" and len(only["baseline"]) == 2
    assert page.evaluate("localStorage.getItem('contract.saved.v1')") == saved
    fit()
    if width == 1440:
        page.goto(base + "/", wait_until="networkidle")
        button.click()
        click("Watch this search")
        expect(status).to_contain_text("Watch saved")
        assert watches()[0]["count"] == 18  # Second API page is part of the watch.
        page.keyboard.press("Escape")
        page.evaluate("k => localStorage.setItem(k, 'bad-data')", storage)
        button.click()
        expect(status).to_contain_text("Cannot read watches")
        expect(dialog.get_by_role("button", name="Watch this search")).to_be_disabled()
        assert page.evaluate("k => localStorage.getItem(k)", storage) == "bad-data"
    assert not errors, errors
    ctx.close()
    print(f"Passed local watch, two archive corrections, exact query and Saved isolation {width} px")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"), headless=True)
        for viewport in [(1440, 900), (390, 844), (320, 640), (680, 340)]:
            check(chromium, *viewport)
        chromium.close()
