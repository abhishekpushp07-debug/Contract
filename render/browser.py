"""Optional local Chromium reader. No caller HTML, JavaScript or network."""
from contextlib import contextmanager
import os
from xml.etree import ElementTree as ET

from policy.model import require

_LOCAL = "https://render.invalid/"
_SHELL = """<!doctype html><meta charset=utf-8><title>Public listing trial</title>"""
_CSP = ("default-src 'none'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'; object-src 'none'")

# Build a DOM exclusively from the validated tag/attribute grammar. Never set
# href. A link carries only a local index. No submission, even on dialog close.
_RENDER = """
([tree, choice]) => {
  function build([tag, attrs, text, children]) {
    const el = document.createElement(tag)
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value)
    el.textContent = text
    for (const child of children) el.append(build(child))
    return el
  }
  const main = build(tree)
  document.body.replaceChildren(main)
  if (choice) {
    const dialog = [...main.querySelectorAll('dialog[open]')].find(
      el => !el.closest('[aria-hidden=true],[inert],[hidden]'))
    const button = [...dialog.querySelectorAll('button[type=button]')].find(
      el => el.value === choice && el.checkVisibility() && !el.closest('[aria-hidden=true],[inert],[hidden]'))
    button.addEventListener('click', () => dialog.close(), {once: true})
    button.click()
    if (dialog.open) throw Error('Still blocked')
  }
  for (const el of main.querySelectorAll('table,tbody,tr,td,a,select')) {
    if (!el.checkVisibility()) el.hidden = true
  }
  for (const el of main.querySelectorAll('option')) el.toggleAttribute('selected', el.selected)
  return main.outerHTML
}
"""


class Browser:
    def __init__(self, tab, cdp):
        self.tab = tab
        self.cdp = cdp

    def render(self, main, choice, memory):
        links = []

        def encode(node):
            attrs = dict(node.attrib)
            if "href" in attrs:
                links.append(attrs.pop("href"))
                attrs["data-entry"] = str(len(links) - 1)
            return node.tag, attrs, node.text or "", [encode(c) for c in node]

        outer = self.tab.evaluate(_RENDER, [encode(main), choice])
        heap = self.cdp.send("Runtime.getHeapUsage")
        if heap["usedSize"] + heap.get("backingStorageSize", 0) > memory:
            raise MemoryError
        rendered = ET.fromstring(outer)
        for link in rendered.iter("a"):
            if "data-entry" in link.attrib:
                link.set("href", links[int(link.attrib.pop("data-entry"))])
        return rendered


@contextmanager
def local_browser(timeout_ms):
    from playwright.sync_api import sync_playwright

    def intercept(route):
        request = route.request
        if request.url == _LOCAL and request.method == "GET" and request.resource_type == "document":
            route.fulfill(status=200, body=_SHELL, content_type="text/html",
                          headers={"Content-Security-Policy": _CSP,
                                   "Permissions-Policy": "geolocation=(), camera=(), microphone=()"})
        else:
            route.abort()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=os.getenv("CHROMIUM_BIN"), headless=True, timeout=10_000,
            args=["--disable-background-networking", "--disable-sync", "--no-first-run",
                  "--host-resolver-rules=MAP * ~NOTFOUND", "--js-flags=--max-old-space-size=64"])
        try:
            context = browser.new_context(offline=True, accept_downloads=False,
                                          permissions=[], service_workers="block")
            context.route("**/*", intercept)
            context.set_default_timeout(timeout_ms)
            tab = context.new_page()
            tab.on("dialog", lambda dialog: dialog.dismiss())
            tab.on("download", lambda download: download.cancel())
            tab.goto(_LOCAL)
            require(tab.evaluate("() => !localStorage.length && !sessionStorage.length"),
                    "Unexpected storage")
            tab.evaluate("() => sessionStorage.setItem('trial', 'started')")
            yield Browser(tab, context.new_cdp_session(tab))
            context.close()
        finally:
            browser.close()
