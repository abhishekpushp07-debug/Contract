"""Exercise the archived tender dialog and its public API against local production."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


BASE = "http://127.0.0.1:" + str(int(os.getenv("PORT", "3000")))
API = BASE + "/api/v1/tenders/bsbccl-nit04-2026"
LISTING = "https://eproc2.bihar.gov.in/EPSV2Web/openarea/tenderListingPage.action"
SOURCE = "https://bsbccl.bihar.gov.in/New_V/UploadedImage/PDF/"
HISTORY = [
    ("2026-06-10T15:00", "2026-06-15T15:00", SOURCE + "27052026120705.pdf#page=1"),
    ("2026-06-15T15:00", "2026-06-22T15:00", SOURCE + "13062026115809.pdf#page=1"),
]


def check_api(client):
    response = client.get(API)
    assert response.status == 200
    assert client.get(API, headers={"If-None-Match": response.headers["etag"]}).status == 304
    full = response.json()
    assert full["issued"] == "2026-04-30" and "mode" not in full
    assert all("detail" not in lot for lot in full["lots"])
    first, second = full["lots"]
    assert first["id"] == "01" and first["changes"] == [] and first["deadline"] == HISTORY[0][0]
    assert second["id"] == "02" and second["deadline"] == HISTORY[1][1]
    assert [(c["from"], c["to"], c["evidence"]["url"]) for c in second["changes"]] == HISTORY
    selected = client.get(API + "?lot=02", headers={"If-None-Match": response.headers["etag"]})
    assert selected.status == 200 and selected.json()["mode"] == "archive"
    one, = client.get(API + "?lot=01").json()["lots"]
    two, = selected.json()["lots"]
    assert one.pop("detail")["permalink"].endswith("&lot=01")
    detail = two.pop("detail")
    assert one == first and two == second
    for query, expected in [("?lot=09", 404), ("?lot=", 400), ("?lot=01&lot=02", 400)]:
        assert client.get(API + query).status == expected
    assert detail["boq"]["status"] == "unverified" and detail["boq"]["url"] is None
    assert detail["biddingRoute"] == dict(destination="Bihar eProc2", scope="listing", listingUrl=LISTING,
                                           instructionsUrl=SOURCE + "04052026130035.pdf#page=2", transactionUrl=None)
    assert detail["permalink"] == "/?tender=bsbccl-nit04-2026&lot=02"
    assert detail["documents"][0]["url"] == SOURCE + "04052026130035.pdf#page=1"
    return detail


def check(browser, width):
    ctx = browser.new_context(viewport={"width": width, "height": 850}, service_workers="block",
                              reduced_motion="reduce")
    detail = check_api(ctx.request)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE + "/") else r.abort())
    page.goto(BASE + detail["permalink"], wait_until="networkidle")
    dialog = page.get_by_role("dialog", name="Tender details")
    expect(dialog.locator(".reference")).to_have_text("NIT-04/2026-27")
    expect(dialog.locator(".record-header .card-head")).to_contain_text("Source reference · NIT-04/2026-27")
    for text in ["Canonical ID · bsbccl-nit04-2026", "NIT-04/2026-27", "Bihar State Building",
                 "30 Apr 2026", "Baba Karu Khirhar Museum", "22 Jun 2026 · 15:00 IST",
                 "Source only · 04052026130035.pdf", "BOQ · Unverified", detail["boq"]["reason"]]:
        expect(dialog).to_contain_text(text)
    expect(dialog.locator(".document")).to_have_attribute("href", detail["documents"][0]["url"])
    expect(dialog.locator("[download]")).to_have_count(0)
    expect(dialog.get_by_role("link", name="Bihar eProc2 listing")).to_have_attribute("href", LISTING)
    expect(dialog.get_by_role("link", name="NIT instructions")).to_have_attribute(
        "href", detail["biddingRoute"]["instructionsUrl"])
    expect(dialog.locator(".timeline li")).to_have_count(2)
    for row, (old, new, url) in zip(dialog.locator(".timeline li").all(), HISTORY):
        expect(row.locator("time").first).to_have_attribute("datetime", old)
        expect(row.locator("time").last).to_have_attribute("datetime", new)
        expect(row.locator("a")).to_have_attribute("href", url)
    headings = dialog.get_by_role("heading").all_inner_texts()
    assert len(set(headings)) == len(headings)
    assert headings.index("Deadline history") < headings.index("Bidding route") < headings.index("Official documents")
    for item in dialog.locator(".detail-content, .document, .timeline").all():
        assert item.evaluate("el => el.scrollWidth <= el.clientWidth")
    if target := os.getenv("CAPTURE_DIR"):
        for name, heading in [("changes", "Deadline history"), ("documents", "Official documents")]:
            dialog.get_by_role("heading", name=heading).evaluate("el => el.scrollIntoView({block:'center'})")
            page.screenshot(path=str(Path(target) / f"notice-{name}-{width}.png"))
    dialog.locator('[data-lot-id="01"]').press("Enter")
    expect(dialog.locator(".timeline")).to_have_count(0)
    expect(dialog.locator(".deadline")).to_contain_text("10 Jun 2026")
    expect(dialog.locator(".document")).to_contain_text("work 1")
    assert not errors, errors
    ctx.close()
    print("Passed archived detail and lot API", width, "px")


def mobile_handoff(browser):
    """Inject a synthetic response in memory and intercept the destination before any network I/O."""
    ctx = browser.new_context(viewport={"width": 360, "height": 800}, service_workers="block",
                              user_agent="Mozilla/5.0 (Linux; Android 14) Chrome/130 Mobile",
                              is_mobile=True, has_touch=True, reduced_motion="reduce")
    target = "https://works.example/files/large-plan.zip"
    details = ctx.request.get(API).json()
    reference = "PR/07-" + "अभियंत्रण" * 12
    details.update(id="fixture-plan", source="https://works.example/notices", buyer="Works Council",
                   reference=reference, hasSourceTrace=False, title="Public works", lots=[
                       dict(id="C", title="Ward plan", evidence=[dict(label="Drawing, 120 MiB", url=target)],
                            changes=[], notes=[])])
    touched = []

    def handler(route):
        url = route.request.url
        if url == target:
            touched.append(url)
            route.fulfill(status=200, content_type="text/plain", body="Source handoff intercepted")
        elif url == BASE + "/api/v1/tenders/fixture-plan":
            route.fulfill(json=details)
        elif url.startswith(BASE + "/"):
            route.continue_()
        else:
            route.abort()

    ctx.route("**/*", handler)
    page = ctx.new_page()
    page.goto(BASE + "/?tender=fixture-plan&lot=C", wait_until="networkidle")
    dialog = page.get_by_role("dialog")
    expect(dialog.locator(".reference")).to_have_text(reference)
    header = dialog.locator(".record-header .card-head")
    expect(header).to_contain_text("Source reference · " + reference)
    assert header.evaluate("el => el.scrollWidth <= el.clientWidth")
    link = dialog.locator(".document")
    expect(link).to_contain_text("Source only · large-plan.zip")
    expect(link).to_have_attribute("href", target)
    with page.expect_popup() as opened:
        link.tap()
    expect(opened.value.locator("body")).to_contain_text("Source handoff intercepted")
    assert touched == [target]
    ctx.close()
    print("Passed emulated Android handoff with intercepted source")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"), headless=True)
        for width in (1440, 390, 320):
            check(chromium, width)
        mobile_handoff(chromium)
        chromium.close()
