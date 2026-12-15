// R28 observation: filter behaviour of the local archive API and page. Local origin only; prints JSON.
const { chromium } = require("playwright");

const base = process.argv[2];
const origin = new URL(base).origin;

async function api(page, path, params) {
  const url = base + path + "?" + new URLSearchParams(params).toString();
  const res = await page.request.get(url);
  let body = {};
  try { body = await res.json(); } catch { body = {}; }
  return { status: res.status(), ids: (body.items || []).map(i => i.id || i.name),
           lots: (body.items || []).map(i => i.matchedLotId), total: body.total,
           portal: !!body.departmentPortal, categories: body.categories, districts: body.districts,
           detail: body.detail || body.title };
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(20000);
  await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));

  const out = { api: {}, page: {} };
  const q = (name, path, params) => api(page, path, params).then(v => { out.api[name] = v; });
  await q("national_bihar", "/api/v1/tenders", [["scope", "national"], ["state", "Bihar"]]);
  await q("national_up", "/api/v1/tenders", [["scope", "national"], ["state", "Uttar Pradesh"]]);
  await q("bihar", "/api/v1/tenders", [["state", "Bihar"]]);
  await q("two_districts", "/api/v1/tenders", [["state", "Bihar"], ["district", "Patna"], ["district", "Saharsa"]]);
  await q("buyers_cpwd", "/api/v1/buyers", [["scope", "national"], ["q", "CPWD"]]);
  await q("buyers_railways", "/api/v1/buyers", [["scope", "national"], ["q", "Indian Railways"]]);
  await q("buyers_ireps", "/api/v1/buyers", [["scope", "national"], ["q", "IREPS"]]);
  await q("cpwd_portal", "/api/v1/tenders", [["scope", "national"], ["buyer", "Central Public Works Department (CPWD)"]]);
  await q("same_lot", "/api/v1/tenders", [["state", "Bihar"], ["estimateMin", "136162606"], ["estimateMax", "136162606"],
                                          ["emdMin", "2361700"], ["emdMax", "2361700"]]);
  await q("cross_lot", "/api/v1/tenders", [["state", "Bihar"], ["estimateMin", "23192994"], ["estimateMax", "23192994"],
                                           ["emdMin", "2361700"], ["emdMax", "2361700"]]);
  await q("emd_rupee_over", "/api/v1/tenders", [["state", "Bihar"], ["estimateMin", "136162606"],
                                                ["estimateMax", "136162606"], ["emdMax", "2361699"]]);
  await q("closing_day", "/api/v1/tenders", [["state", "Bihar"], ["closingFrom", "2026-06-22"], ["closingTo", "2026-06-22"]]);
  await q("amended_since", "/api/v1/tenders", [["amendedSince", "2026-06-01"]]);
  await q("lot_cancelled", "/api/v1/tenders", [["lotStatus", "cancelled"]]);
  await q("lot_status_active", "/api/v1/tenders", [["lotStatus", "active"]]);
  // Facets: does the category list carry counts, and does it follow the district (and vice versa)?
  await q("facet_bihar", "/api/v1/tenders", [["state", "Bihar"]]);
  await q("facet_saharsa", "/api/v1/tenders", [["state", "Bihar"], ["district", "Saharsa"]]);
  await q("facet_transport", "/api/v1/tenders", [["state", "Bihar"], ["category", "Transport infrastructure"]]);

  // Phone width: authority control, Department picker and reload preservation.
  const link = "/?scope=national&state=Uttar+Pradesh&estimateMin=500000&estimateMax=700000&closingFrom=2026-11-01" +
    "&closingTo=2026-12-31&sort=deadline";
  await page.goto(base + link, { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  const before = await page.evaluate(() => location.search);
  const scopeLabels = await page.locator("fieldset.scope label span").allInnerTexts();
  const ids = async () => page.locator("[data-tender-id]").evaluateAll(n => n.map(e => e.dataset.tenderId));
  const firstIds = await ids();
  await page.reload({ waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  out.page.reload = { before, after: await page.evaluate(() => location.search), scopeLabels,
    firstIds, reloadIds: await ids(),
    stateValue: await page.getByLabel("State or union territory").first().inputValue(),
    nationalChecked: await page.locator("fieldset.scope input[value=national]").isChecked() };

  await page.goto(base + "/?scope=national&buyer=Indian+Railways", { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  const trigger = page.locator("button.buyer-trigger");
  const hiddenBefore = !(await trigger.isVisible());
  if (hiddenBefore) await page.locator("button.filter-toggle").click();
  out.page.picker = { hiddenUntilFiltersOpened: hiddenBefore, visible: await trigger.isVisible(),
                      name: await page.getByRole("button", { name: "Department", exact: true }).count(),
                      value: await page.locator("#buyer-value").innerText(), title: await trigger.getAttribute("title") };

  await page.goto(base + "/?state=Bihar&district=Patna&estimateMin=1000000&estimateMax=50000000", { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  await page.getByRole("button", { name: "Remove Patna district" }).click();
  await page.waitForTimeout(600);
  out.page.clearDistrict = await page.evaluate(() => location.search);

  await page.goto(base + "/?state=Bihar&district=Saharsa&district=Darbhanga", { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  out.page.sharedTwoDistricts = { url: await page.evaluate(() => location.search),
    districtValue: await page.getByLabel("Worksite district").first().inputValue(), ids: await ids() };
  out.page.closingSoonPreset = await page.getByText(/closing soon|closes today|closing today/i).count();

  await browser.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
