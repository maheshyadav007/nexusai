// Draws the "Wake-ups" group onto the real Routines page (sample wake-ups; nothing is saved).
const { chromium } = require("/Users/maheshyadav/Projects/nexusai/frontend/node_modules/@playwright/test");
const out = "/Users/maheshyadav/Projects/nexusai/output/wakeups-routines-mockup/";
const rows = [
  { p: "Check the build finished and share the result", w: "Mon, 21 Dec, 6:00 PM", c: "Release build", missed: true },
  { p: "Check whether Arun replied, and draft a nudge if not", w: "Today, 4:00 PM", c: "Vendor review follow-up" },
  { p: "Look again for the revised schedule", w: "Tomorrow, 9:30 AM", c: "Q1 plan" },
  { p: "Summarise what changed in the test report", w: "Fri, 25 Dec, 2:30 PM", c: "Test report questions" },
];
(async () => {
  const b = await chromium.launch();
  for (const scheme of ["light", "dark"]) {
    const page = await b.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2, colorScheme: scheme });
    await page.goto("http://127.0.0.1:4000/agent/schedules");
    await page.locator("[data-testid=routine]").first().waitFor();
    await page.waitForTimeout(1500);
    await page.evaluate(({ rows, scheme }) => {
      for (const a of ["data-theme", "data-mode", "data-color-mode"]) if (document.documentElement.hasAttribute(a) && /light|dark/.test(document.documentElement.getAttribute(a))) document.documentElement.setAttribute(a, document.documentElement.getAttribute(a).replace(/light|dark/, scheme));
      const yours = document.querySelector("section[aria-label=Yours]");
      const group = yours.cloneNode(true);
      group.setAttribute("aria-label", "Wake-ups");
      group.querySelector("h2").textContent = "Wake-ups";
      const list = group.querySelector("ul");
      const model = list.querySelector("li").cloneNode(true);
      list.replaceChildren(...rows.map((r) => {
        const li = model.cloneNode(true);
        li.dataset.testid = "wake";
        const [title, meta] = li.querySelectorAll("button > span > span");
        title.textContent = r.p;
        meta.textContent = "";
        if (r.missed) { const m = document.createElement("span"); m.className = "font-medium text-status-warning"; m.textContent = "Missed"; meta.append(m, " · "); }
        meta.append(`${r.w} · ${r.c}`);
        li.lastElementChild.replaceChildren();
        const act = document.createElement("button");
        act.className = BTN(r.missed);
        act.textContent = r.missed ? "Run now" : "Cancel";
        if (!r.missed) act.dataset.hover = "1";
        li.lastElementChild.append(act);
        return li;
      }));
      yours.before(group);
      const s = document.createElement("style");
      s.textContent = "[data-hover]{opacity:0}[data-testid=wake]:hover [data-hover]{opacity:1}";
      document.head.append(s);
      function BTN(solid) { return `inline-flex items-center justify-center h-control px-3 rounded-md text-md font-medium ${solid ? "border border-line-subtle bg-surface-raised text-ink-primary" : "text-ink-secondary"}`; }
    }, { rows, scheme });
    await page.locator("[data-testid=wake]").nth(1).hover();
    await page.waitForTimeout(400);
    await page.screenshot({ path: `${out}v1${scheme === "dark" ? "-dark" : ""}.png` });
    await page.close();
  }
  await b.close();
})();
