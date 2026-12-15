"""Use local production data and one intercepted synthetic response. Block external links."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cards import render_budget  # noqa: E402


base = "http://127.0.0.1:" + str(int(os.environ.get("PORT", "3000")))
capture = os.getenv("CAPTURE_DIR")
expect.set_options(timeout=15000)


def local(browser, width=360, **options):
    ctx = browser.new_context(viewport={"width": width, "height": 840}, reduced_motion="reduce",
                              service_workers="block", **options)
    page = ctx.new_page()
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    return page


def measure(browser):
    page = local(browser)
    session = page.context.new_cdp_session(page)
    profile = dict(latency_ms=150, download_bps=1600000, upload_bps=750000)
    session.send("Network.enable")
    session.send("Network.setCacheDisabled", {"cacheDisabled": True})
    session.send("Network.emulateNetworkConditions", {
        "offline": False, "connectionType": "cellular3g", "latency": profile["latency_ms"],
        "downloadThroughput": profile["download_bps"] // 8, "uploadThroughput": profile["upload_bps"] // 8,
    })
    response = page.goto(base + "/", wait_until="domcontentloaded", timeout=90000)
    assert response.status == 200
    first = page.locator(".result").first
    first.scroll_into_view_if_needed()
    expect(first).to_be_in_viewport()
    sample = first.evaluate("""async el => {
      await document.fonts.ready;
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const nav = performance.getEntriesByType("navigation")[0];
      if (!el.querySelector('.last-check time') || !el.querySelector('.card-links a') || !el.checkVisibility())
        throw new Error('Card not ready');
      return {request_ms: Math.floor(nav.requestStart), paint_ms: Math.ceil(performance.now())};
    }""")
    sample.update(profile, budget_ms=1000)
    result = render_budget(sample)
    elapsed = sample["paint_ms"] - sample["request_ms"]
    print(json.dumps(dict(run="measured", sample=sample, decision=result, http=response.status)))
    assert result["elapsed_ms"] == elapsed and result["budget_ms"] == 1000
    assert result["result"] == ("over_budget" if elapsed > 1000 else "within_budget")
    # Exercise both sides of the boundary without making a fast browser fail.
    for duration, expected in [(1000, "within_budget"), (1001, "over_budget")]:
        controlled = dict(sample, paint_ms=sample["request_ms"] + duration)
        control = render_budget(controlled)
        assert control["elapsed_ms"] == duration and control["result"] == expected
        print(json.dumps(dict(run="controlled timing", sample=controlled, decision=control)))
    page.context.close()


def fixture(page):
    # A private synthetic response exercises the production components without
    # writing archive data or adding test URLs to the public application.
    row = dict(id="fixture-44", reference="निविदा/Drainage-" + 9 * "अभियंत्रण" + "-2026/04",
               buyer="WRD", division="Motihari division", category="Works",
               source="https://board.example/notices/44", checked="2026-11-12T06:34:00Z",
               title=("नाली निर्माण · Drainage repairs and resurfacing in Ward 4 " * 3)[:150],
               matchedLotId="B/04", refreshFailed=True, issued="2026-10-10")
    notice = dict(url="https://board.example/notices/44/B.pdf#page=2", label="Original notice")
    unit = dict(id="B/04", title="Ward 4", state="Bihar", district="Darbhanga", estimate=None,
                emdPercent=2, timeZone="IST", submissionStart="2026-10-13", submissionStartEvidence=notice,
                deadline="2026-11-30T11:00", evidence=[notice], changes=[], notes=[])
    for name, old, new in [("C1", 20, 24), ("C2", 24, 30)]:
        unit["changes"].append({"from": f"2026-11-{old}T11:00", "to": f"2026-11-{new}T11:00",
                                "evidence": dict(label=name, url=f"https://board.example/44/{name}.pdf")})
    row["lots"] = [dict(id="A", title="Ward 8", deadline="2026-12-01", notes=[], evidence=[], changes=[]), unit]
    stale = page.viewport_size["width"] == 320
    row["checkPolicy"] = dict(source=row["source"], buyer=row["buyer"], checked=row["checked"],
                              asOf="2026-11-12T07:04:01Z" if stale else "2026-11-12T07:03:59Z", maxAgeMinutes=30)
    path = "/?state=Bihar&district=Darbhanga&category=Works&cursor=12.SavedPage"
    request = page.context.request.get(base + "/api/v1/tenders?state=Bihar").json()
    request.update(items=[row], next=None, total=13)
    page.route(base + "/api/v1/tenders?**", lambda route: route.fulfill(json=request))
    page.goto(base + path, wait_until="networkidle")
    card = page.locator('[data-tender-id="fixture-44"]')
    expect(card).to_be_visible()
    for text in ("नाली निर्माण", "Motihari division", "Lot B/04", "Darbhanga district", "Refresh failed",
                 "30 Nov 2026", "11:00 IST", "12:04 IST", "Latest change · C2", "2% of tender value",
                 "Issued 10 Oct 2026", "Bid submission start 13 Oct 2026"):
        expect(card).to_contain_text(text)
    expect(card).to_contain_text("Refresh failed · " + ("Stale listing" if stale else "Last known record"))
    assert ("Stale listing" in card.inner_text()) == stale
    assert "₹0" not in card.inner_text() and "C1" not in card.inner_text()
    expect(card.locator(".facts > div").nth(1)).to_contain_text("Not published")
    expect(card.locator(".card-links a").first).to_have_attribute("href", notice["url"])
    expect(card.locator(".reference")).to_have_text(row["reference"])
    expect(card.locator(".open-card")).to_have_accessible_name("View " + row["reference"] + " · " + row["title"])
    width = page.viewport_size["width"]
    data = card.evaluate("""el => {
      const ref = el.querySelector('.reference'), title = el.querySelector('.open-card span');
      return {viewport:innerWidth, page:document.documentElement.scrollWidth,
        width:el.clientWidth, scroll:el.scrollWidth, reference:ref.getBoundingClientRect().height,
        title:title.clientHeight, full:title.scrollHeight, text:el.innerText};
    }""")
    assert data["page"] == width and data["width"] == data["scroll"] and data["reference"] > 25
    assert data["full"] > data["title"] > 0
    print(json.dumps(data, ensure_ascii=False))
    if capture:
        card.screenshot(path=str(Path(capture) / f"card-{width}.png"))
    toggle = page.locator(".filter-toggle")
    expect(toggle).to_contain_text("3")
    toggle.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    for field, name in [("State or union territory", "Bihar"), ("Worksite district", "Darbhanga"), ("Category", "Works")]:
        expect(page.get_by_label(field, exact=True)).to_have_value(name)
    page.get_by_role("button", name="Show results").click()
    card.locator(".open-card").press("Enter")
    expect(page.get_by_role("dialog")).to_contain_text("30 Nov 2026")
    page.go_back()
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert page.url == base + path
    expect(card.locator(".open-card")).to_be_focused()
    expect(page.locator(".chips button")).to_have_count(3)
    page.context.close()


def archive(browser):
    page = local(browser, 320)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "/?estimateUnknown=include", wait_until="networkidle")
    cards = page.locator(".result")
    expected = cards.evaluate_all("rows => rows.slice(0,5).map(el => el.dataset.tenderId)")
    page.locator(".layout button").last.focus()
    seen = []
    for _ in range(48):
        page.keyboard.press("Tab")
        item = page.evaluate("document.activeElement.matches('.open-card') && document.activeElement.closest('article').dataset.tenderId")
        if item:
            seen.append(item)
            if len(seen) == 5:
                break
    assert len(expected) == 5 and expected == seen, seen
    print("Keyboard order", seen)
    page.locator(".load-more").click()
    expect(cards).to_have_count(18)
    path = page.url
    assert "cursor" in parse_qs(urlsplit(path).query)
    last = cards.last.get_attribute("data-tender-id")
    cards.last.locator(".open-card").press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    page.go_back()
    expect(page.get_by_role("dialog")).to_have_count(0)
    assert path == page.url
    expect(cards).to_have_count(18)
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(6)
    assert cards.last.get_attribute("data-tender-id") == last
    page.get_by_text("Back to first page").click()
    expect(cards).to_have_count(12)
    expect(cards.filter(has_text="Refresh failed")).to_have_count(1)
    failed = page.locator('[data-tender-id="dumka-classrooms-10"]')
    expect(failed).to_contain_text("Refresh failed · Last known record")
    expect(failed).not_to_contain_text("Stale")
    expect(failed.locator(".last-check time")).to_have_attribute("datetime", "2026-12-11T20:59:51.472683+00:00")
    expect(failed.locator(".last-check time")).to_contain_text("12 Dec 2026, 02:29 IST")
    cards.first.locator('.card-location a[href="/worksites/in-br"]').click()
    expect(page.locator("h1")).to_contain_text("Tenders in Bihar")
    expect(cards).to_have_count(4)
    cards.first.get_by_text("Darbhanga district", exact=True).click()
    expect(cards).to_have_count(1)
    expect(cards.first).to_contain_text("Lot 01")
    assert "/worksites/in-br/district/Darbhanga" in page.url
    page.goto(base + "/worksites/in-br/district/Saharsa", wait_until="networkidle")
    expect(cards.first).to_contain_text("Lot 02")
    expect(cards.first).to_contain_text("13 June 2026 corrigendum")
    expect(cards.first).to_contain_text("22 Jun 2026")
    expect(cards.first.locator(".card-links a").last).to_have_attribute(
        "href", "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/13062026115809.pdf#page=1")
    page.get_by_role("button", name="Remove Saharsa district").click()
    expect(cards).to_have_count(4)
    page.go_back()
    expect(cards).to_have_count(1)
    expect(cards.first).to_contain_text("Lot 02")
    for path in ("/worksites/in-br/city/Darbhanga", "/worksites/in-ka/city/Bangalore", "/worksites/Bihar"):
        response = page.goto(base + path)
        assert response.status == 404 and "noindex" in response.headers["x-robots-tag"]
    assert not errors, errors
    page.context.close()
    page = local(browser, java_script_enabled=False)
    page.goto(base + "/worksites/in-ka/city/Bengaluru")
    expect(page.locator(".result")).to_have_count(2)
    expect(page.locator(".result").first.locator(".card-links a").first).to_be_visible()
    page.context.close()



def saved_navigation(browser):
    page = local(browser)
    context = page.context
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("response", lambda res: errors.append(res.status) if res.status == 400 else None)
    page.goto(base + "/", wait_until="networkidle")
    cards = page.locator(".result")
    page.locator(".load-more").click()
    expect(cards).to_have_count(18)
    ids = cards.evaluate_all("els => els.map(el => el.dataset.tenderId)")
    for save in cards.locator(".save").all():
        save.press("Enter")
    page.locator("nav button").nth(1).click()
    expect(page.locator("h1")).to_have_text("Saved tenders")
    expect(cards).to_have_count(12)
    page.locator(".load-more").click()
    expect(cards).to_have_count(18)
    old_url = page.url
    assert "cursor" in parse_qs(urlsplit(old_url).query)
    cards.last.locator(".open-card").press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    page.go_back()
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(cards).to_have_count(18)
    assert page.url == old_url

    def first(total):
        expect(page.locator(".toolbar h2")).to_have_text(f"{total} tenders")
        expect(cards).to_have_count(12)
        expect(page.get_by_text("Check your filters")).to_have_count(0)
        assert parse_qs(urlsplit(page.url).query) == {"view": ["saved"]}, page.url

    def append(total):
        page.locator(".load-more").click()
        expect(cards).to_have_count(total)
        assert cards.evaluate_all("els => els.map(el => el.dataset.tenderId)") == ids[:total]

    cards.last.locator(".save").press("Enter")
    first(17)
    append(17)
    print("Saved after second-page removal", cards.count())
    sibling = context.new_page()
    sibling.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
    sibling.goto(base + "/", wait_until="networkidle")
    sibling.evaluate("ids => localStorage.setItem('contract.saved.v1', JSON.stringify(ids))", ids[:16])
    first(16)
    append(16)
    print("Saved after storage event", cards.count())
    assert not errors, errors

    # A valid cursor remains useful on reload. Unsave inside detail, then
    # return to an older history entry carrying the previous selection.
    page.reload(wait_until="networkidle")
    expect(cards).to_have_count(4)
    cards.last.locator(".open-card").press("Enter")
    dialog = page.get_by_role("dialog")
    dialog.locator(".save").click()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    first(15)
    append(15)
    print("Saved after Back", cards.count())

    # Old bookmarks can also point to cursors from another edition.
    page.evaluate("url => history.replaceState(history.state, '', url)", old_url)
    page.reload(wait_until="networkidle")
    first(15)
    append(15)
    print("Saved after stale reload", cards.count())
    assert all(event == 400 for event in errors), errors
    sibling.evaluate("localStorage.removeItem('contract.saved.v1')")
    expect(page.get_by_text("No saved tenders yet")).to_be_visible()
    assert "cursor" not in parse_qs(urlsplit(page.url).query)
    page.goto(old_url + "&closingFrom=bad", wait_until="networkidle")
    expect(page.get_by_text("No saved tenders yet")).to_be_visible()
    sibling.evaluate("ids => localStorage.setItem('contract.saved.v1', JSON.stringify(ids))", ids[:15])
    expect(page.get_by_text("Check your filters")).to_be_visible()
    assert "closingFrom=bad" in page.url
    context.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"), headless=True)
        for width in (360, 320):
            fixture(local(chromium, width))
        measure(chromium)
        archive(chromium)
        saved_navigation(chromium)
        print("Passed mobile cards, fixed 3G control, keyboard, archive navigation and landing pages")
        chromium.close()
