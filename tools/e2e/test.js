// End-to-end tests for the lead form against mock_server.py (http://localhost:8765).
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = "http://localhost:8765";
const EP = BASE + "/mock/submit";
const OUT = path.join(__dirname, "out");
fs.mkdirSync(OUT, { recursive: true });
const AXE = fs.readFileSync(path.join(__dirname, "node_modules/axe-core/axe.min.js"), "utf8");
const results = [];
function check(name, cond, detail) {
  results.push({ name, pass: !!cond, detail: detail || "" });
  console.log((cond ? "PASS " : "FAIL ") + name + (detail ? "  [" + detail + "]" : ""));
}

const LEAD = {
  "#f-name": "TEST LEAD - QA (please ignore)",
  "#f-email": "qa-test-lead@example.com",
  "#f-org": "IronHamlet QA",
  "#f-msg": "Automated test submission from the lead-form test suite. Not a real inquiry.",
};

async function open(page, endpoint) {
  await page.goto(BASE + "/contact/");
  await page.evaluate((ep) => document.getElementById("lead-form").setAttribute("data-endpoint", ep), endpoint);
}
async function fillValid(page) {
  for (const [sel, v] of Object.entries(LEAD)) await page.fill(sel, v);
  await page.selectOption("#f-interest", "Pilot");
  await page.selectOption("#f-size", "1 to 5");
  await page.selectOption("#f-contact", "Email");
  await page.check("#f-consent");
}
const statusText = (page) => page.locator("#form-status").innerText();
const posts = (page) => { const n = { count: 0 }; page.on("request", (r) => { if (r.method() === "POST") n.count++; }); return n; };

(async () => {
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, bypassCSP: true });  // test-only: lets axe be injected; the site keeps its strict CSP
  // Never reach the real Formspree form from this mock suite.
  let formspreeHits = 0;
  await ctx.route("https://formspree.io/**", (r) => { formspreeHits++; return r.abort(); });
  let page = await ctx.newPage();

  // Content and metadata
  await page.goto(BASE + "/contact/");
  check("contact title", (await page.title()) === "Request an IronHamlet demo | IronHamlet", await page.title());
  check("no price shown on contact", !/\$\s?\d|USD\s?\d/.test(await page.innerText("main")));
  const opts = await page.$$eval("#f-interest option", (o) => o.map((x) => x.value).filter(Boolean));
  check("interest options", JSON.stringify(opts) === JSON.stringify(["Demonstration", "Pilot", "Partnership", "Early access", "Enterprise licensing", "Consultancy licensing", "Training provider", "Research collaboration", "Individual access", "Support", "General inquiry"]), opts.join(", "));
  check("Formspree endpoint configured", (await page.getAttribute("#lead-form", "data-endpoint")) === "https://formspree.io/f/mrpqaqvn");
  check("mailto fallback link", (await page.locator('a[href^="mailto:spencer@ironhamlet.com"]').count()) >= 1);
  check("no-JS fallback action is mailto", (await page.getAttribute("#lead-form", "action")) === "mailto:spencer@ironhamlet.com");
  check("honeypot not focusable", (await page.getAttribute("#f-website", "tabindex")) === "-1");
  await page.goto(BASE + "/");
  check("home: no video weight", (await page.locator("video").count()) === 0);
  const home = await page.content();
  check("home: no prices shown (none approved)", !/\$\s?\d|USD\s?\d/.test(await page.innerText("body")));
  for (const [k, v] of [["demo", "Demonstration"], ["pilot", "Pilot"], ["partner", "Partnership"], ["early-access", "Early access"]]) {
    await page.goto(BASE + `/contact/?interest=${k}#lead-form`);
    check(`contact: ?interest=${k} preselects ${v}`, (await page.inputValue("#f-interest")) === v, await page.inputValue("#f-interest"));
  }
  await page.goto(BASE + "/contact/?interest=%3Cscript%3E");
  check("contact: unknown interest ignored", (await page.inputValue("#f-interest")) === "");

  // Accessibility (axe, WCAG 2.1 A/AA) on contact page, idle and with errors shown
  page = await ctx.newPage();
  await page.goto(BASE + "/contact/");
  await page.addScriptTag({ content: AXE });
  const axe1 = await page.evaluate(async () => (await axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.flatMap((v) => v.nodes.map((n) => v.id + " " + n.target.join(" "))));
  check("axe: no WCAG A/AA violations (idle)", axe1.length === 0, axe1.join(" "));
  await page.click("button[type=submit]");
  const axe2 = await page.evaluate(async () => (await axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.flatMap((v) => v.nodes.map((n) => v.id + " " + n.target.join(" "))));
  check("axe: no WCAG A/AA violations (errors shown)", axe2.length === 0, axe2.join(" "));

  // 404.html uses absolute https://ironhamlet.com/ asset URLs; serve those from the local tree.
  await page.route("https://ironhamlet.com/assets/**", async (r) => r.fulfill({ response: await page.request.fetch(r.request().url().replace("https://ironhamlet.com", BASE)) }));
  // Below-the-fold content fades in on scroll (.reveal.pending = opacity 0 until seen); measure the final colours.
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const u of ["/", "/platform/", "/solutions/", "/solutions/industrial-organisations/", "/partners/", "/pilot/", "/privacy/", "/404.html"]) {
    await page.goto(BASE + u);
    await page.waitForLoadState("networkidle");      // /pilot/ redirects to /contact/: test the page it lands on
    await page.addScriptTag({ content: AXE });
    const v = await page.evaluate(async () => (await axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] })).violations.flatMap((v) => v.nodes.map((n) => v.id + " " + n.target.join(" "))));
    check(`axe: no WCAG A/AA violations on ${u}`, v.length === 0, v.join(" | ").slice(0, 300));
  }

  // Client-side validation
  page = await ctx.newPage(); let n = posts(page);
  await open(page, EP);
  await page.click("button[type=submit]");
  const invalid = await page.$$eval("[aria-invalid=true]", (e) => e.map((x) => x.id));
  check("empty submit flags 4 required fields", JSON.stringify(invalid) === JSON.stringify(["f-name", "f-email", "f-interest", "f-consent"]), invalid.join(","));
  check("focus moves to first invalid field", (await page.evaluate(() => document.activeElement.id)) === "f-name");
  check("errors announced via aria-describedby", (await page.locator("#f-email-err").innerText()).length > 0);
  await page.screenshot({ path: path.join(OUT, "desktop-errors.png"), fullPage: true });
  await page.fill("#f-email", "not-an-email");
  await page.click("button[type=submit]");
  check("invalid email message", (await page.locator("#f-email-err").innerText()).includes("valid email"));
  check("no request sent while invalid", n.count === 0);

  // Too-fast submission (bot-like timing) is not sent and not reported as success
  page = await ctx.newPage(); n = posts(page);
  await open(page, EP);
  await fillValid(page);
  await page.click("button[type=submit]");
  check("too-fast submit blocked, not shown as success", n.count === 0 && (await statusText(page)).includes("very fast"));

  // Honeypot: silently discarded on the client; nothing reaches the backend
  page = await ctx.newPage(); n = posts(page);
  await open(page, EP);
  await fillValid(page);
  await page.evaluate(() => (document.getElementById("f-website").value = "http://spam.example"));
  await page.waitForTimeout(3100);
  await page.click("button[type=submit]");
  check("honeypot: no request sent", n.count === 0);

  // Server-side validation: bypass the browser checks and post junk directly
  const direct = await page.evaluate(async (ep) => {
    const d = new FormData(); d.set("name", "x"); d.set("email", "bad"); d.set("interest", "Free stuff");
    const r = await fetch(ep, { method: "POST", body: d, headers: { Accept: "application/json" } });
    return { status: r.status, body: await r.json() };
  }, EP + "?client=direct");
  check("server rejects invalid payload (422, Formspree errors[] shape)", direct.status === 422 && Array.isArray(direct.body.errors) && direct.body.errors.length === 4, direct.body.errors.map((x) => x.field + ":" + x.code).join(" "));
  const directHp = await page.evaluate(async (ep) => {
    const d = new FormData(); d.set("name", "Bot"); d.set("email", "bot@example.com"); d.set("interest", "Pilot"); d.set("consent", "yes"); d.set("_gotcha", "x");
    return (await fetch(ep, { method: "POST", body: d })).status;
  }, EP + "?client=direct-hp");
  check("server drops honeypot submission without logging", directHp === 200);

  // Successful submission: success shown only after backend confirms {ok:true}
  page = await ctx.newPage();
  await open(page, EP + "?client=success");
  await fillValid(page);
  await page.waitForTimeout(3100);
  const [resp] = await Promise.all([page.waitForResponse((r) => r.url().startsWith(EP)), page.click("button[type=submit]")]);
  await page.waitForFunction(() => document.getElementById("form-status").classList.contains("ok"));
  check("valid lead accepted by backend", resp.status() === 200);
  check("success message shown", (await statusText(page)).includes("has been received"));
  check("form reset after success", (await page.inputValue("#f-name")) === "" && !(await page.isChecked("#f-consent")));
  const reqBody = resp.request().postData() || "";
  check("subject labels pilot inquiry", reqBody.includes("IronHamlet Pilot inquiry - IronHamlet QA"));
  await page.screenshot({ path: path.join(OUT, "desktop-success.png"), fullPage: true });

  // Failure modes: each must show an error (never success) with the mailto fallback
  for (const [mode, expect] of [["500", "could not be sent"], ["html", "could not be sent"], ["nonext", "could not be sent"], ["notfound", "temporarily unavailable"], ["fielderr", "correct the highlighted"], ["hang", "timed out"]]) {
    page = await ctx.newPage();
    await open(page, EP + "?mode=" + mode);
    await fillValid(page);
    await page.waitForTimeout(3100);
    await page.click("button[type=submit]");
    check(`${mode}: button disabled while sending`, await page.isDisabled("button[type=submit]"));
    await page.waitForFunction(() => document.getElementById("form-status").classList.contains("err"), null, { timeout: 25000 });
    const t = await statusText(page);
    check(`${mode}: error shown, not success`, t.includes(expect), t.slice(0, 80));
    check(`${mode}: mailto fallback offered`, (await page.locator("#form-status a[href^='mailto:spencer@ironhamlet.com']").count()) === 1);
    check(`${mode}: input preserved, button re-enabled`, (await page.inputValue("#f-name")) === LEAD["#f-name"] && !(await page.isDisabled("button[type=submit]")));
    if (mode === "fielderr") check("fielderr: server field error shown inline and focused", (await page.getAttribute("#f-email", "aria-invalid")) === "true" && (await page.evaluate(() => document.activeElement.id)) === "f-email");
    if (mode === "500") await page.screenshot({ path: path.join(OUT, "desktop-failure.png"), fullPage: true });
  }

  // Rate limiting: 6th request within a minute gets 429 and a clear message
  page = await ctx.newPage();
  await open(page, EP + "?client=ratelimit");
  await page.evaluate(async (ep) => {
    for (let i = 0; i < 5; i++) { const d = new FormData(); d.set("name", "TEST LEAD rate " + i); d.set("email", "qa-test-lead@example.com"); d.set("interest", "General Inquiry"); d.set("consent", "yes"); d.set("_gotcha", "x"); await fetch(ep, { method: "POST", body: d }); }
  }, EP + "?client=ratelimit");
  await fillValid(page);
  await page.waitForTimeout(3100);
  await page.click("button[type=submit]");
  await page.waitForFunction(() => document.getElementById("form-status").classList.contains("err"));
  check("rate limited: clear message", (await statusText(page)).includes("Too many requests"));

  // No endpoint configured (current production state): opens mail app, not a false 'received'
  page = await ctx.newPage();
  await page.goto(BASE + "/contact/");
  await page.evaluate(() => document.getElementById("lead-form").setAttribute("data-endpoint", ""));
  await fillValid(page);
  await page.waitForTimeout(3100);
  await page.click("button[type=submit]").catch(() => {});
  await page.waitForTimeout(300);
  const t0 = await statusText(page).catch(() => "");
  check("no endpoint: mailto path, honest status", t0.includes("email application") && !t0.includes("received"), t0.slice(0, 60));

  // Keyboard: tab order covers all visible controls, consent and submit reachable
  page = await ctx.newPage();
  await page.goto(BASE + "/contact/");
  await page.focus("#f-name");
  const order = ["f-name"];
  for (let i = 0; i < 9; i++) { await page.keyboard.press("Tab"); order.push(await page.evaluate(() => document.activeElement.id || document.activeElement.tagName + ":" + (document.activeElement.textContent || "").trim().slice(0, 20))); }
  check("keyboard tab order", order.slice(0, 9).join(">") === "f-name>f-email>f-org>f-interest>f-size>f-contact>f-msg>f-consent>A:privacy notice", order.join(">"));
  check("submit reachable by keyboard", order[9] === "BUTTON:Send request", order[9]);

  // Responsive: no horizontal overflow at phone, tablet, desktop widths
  for (const w of [320, 375, 768, 1280]) {
    const p = await (await browser.newContext({ viewport: { width: w, height: 800 }, deviceScaleFactor: 1 })).newPage();
    await p.goto(BASE + "/contact/");
    const ov = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    const cols = await p.evaluate(() => getComputedStyle(document.getElementById("lead-form")).gridTemplateColumns.split(" ").length);
    check(`responsive ${w}px: no horizontal scroll`, ov <= 0, `overflow=${ov}px, form columns=${cols}`);
    if (w === 375) { await p.click("button[type=submit]"); await p.screenshot({ path: path.join(OUT, "mobile-375-errors.png"), fullPage: true }); }
  }

  check("mock suite never contacted the real Formspree form", formspreeHits === 0, `hits=${formspreeHits}`);
  await browser.close();
  fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify(results, null, 2));
  const failed = results.filter((r) => !r.pass).length;
  console.log(`\n${results.length - failed}/${results.length} passed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
