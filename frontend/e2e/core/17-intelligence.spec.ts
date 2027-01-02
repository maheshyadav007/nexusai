import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { answers, findRow, openCoreHome, post, settle, shot } from "./mailbox";
import { findIn } from "../find";

// Section 17 of docs/CORE_FEATURES.md: the intelligence layer. The core mailbox runs without a
// model, so rows that need a brief or a judged email are proven by the backend tests
// (backend/tests/test_il_*.py) and stay 🟡 until a check here covers them.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

type Row = { action: string; target: string; new: unknown; refs: Record<string, unknown> };
const feedback = async (request: APIRequestContext): Promise<Row[]> =>
  (await post(request, "/api/queries/feedback.list", {})).rows;

test("IL-14 opening and reading mail makes no feedback row", async ({ page, request }) => {
  const before = await feedback(request);
  await page.goto("/mail/all");
  await settle(page);
  await (await findRow(page, `${answers.filler.subjectPrefix} 3`)).click();
  await expect(page.getByRole("combobox", { name: "Importance" })).toBeVisible();
  await page.waitForTimeout(1000);
  expect(await feedback(request)).toEqual(before);
});

test("IL-26 re-marking an email is exactly one feedback row with its old, new and refs", async ({ page, request }) => {
  const subject = `${answers.filler.subjectPrefix} 4`;
  const before = (await feedback(request)).length;
  await page.goto("/mail/all");
  await settle(page);
  await (await findRow(page, subject)).click();
  const importance = page.getByRole("combobox", { name: "Importance" });
  await importance.click();
  await page.getByRole("option", { name: "High importance" }).click();
  await expect.poll(async () => (await feedback(request)).length).toBe(before + 1);
  const [row] = await feedback(request);
  if (!row) throw new Error("no feedback row");
  expect(row.action).toBe("re-marked");
  expect(row.new).toBe("high");
  expect(row.refs).toMatchObject({ field: "importance", subject });
});

test("IL-19 the Memory page: one table, filtered; an edit is a new version and the next run has it", async ({ page, request }) => {
  const text = `Answer with the date first ${Date.now()}`;
  await post(request, "/api/commands/memory.save", { kind: "instruction", text, agent: "all" });
  await page.goto("/agent/memory");
  await findIn(page, "Search memory", text);
  const row = page.getByRole("table", { name: "Memory" }).getByTestId("memory-row");
  await expect(row).toHaveCount(1);
  // The other filters are behind one Filter button beside the search (2026-12-14).
  await page.getByRole("button", { name: "Filter" }).click();
  await page.getByRole("radiogroup", { name: "Kind" }).getByRole("radio", { name: "Facts" }).click();
  await expect(row).toHaveCount(0);
  await page.getByRole("radiogroup", { name: "Kind" }).getByRole("radio", { name: "Instructions" }).click();
  await page.keyboard.press("Escape");
  await row.getByRole("button", { name: text }).click();
  const detail = page.getByTestId("memory-detail");
  await detail.getByRole("textbox", { name: "Memory" }).first().fill(`${text}, then the answer`);
  await detail.getByRole("button", { name: "Save" }).click();
  await expect(detail.getByText("v1 · ")).toBeVisible();
  await expect(detail.getByText("v2 · ")).toBeVisible();
  await shot(page, "IL-19");
  const sent = await post(request, "/api/queries/agent.preview", { agent: "session", text: "Hi" });
  expect(sent.layers.map((layer: { text: string }) => layer.text).join("")).toContain(`${text}, then the answer`);
});

test("IL-39 Back office › Feedback lists what you did, filters it, and Undo puts the AI's choice back", async ({ page, request }) => {
  const subject = `${answers.filler.subjectPrefix} 5`;
  await page.goto("/mail/all");
  await settle(page);
  await (await findRow(page, subject)).click();
  const importance = page.getByRole("combobox", { name: "Importance" });
  const was = (await importance.textContent()) ?? "";
  await importance.click();
  await page.getByRole("option", { name: "High importance" }).click();
  await expect.poll(async () => (await feedback(request)).filter((row) => row.refs.subject === subject).length).toBe(1);

  await page.goto("/backoffice?section=feedback");
  const row = page.getByTestId("feedback-row").filter({ hasText: subject });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText("Importance");
  // No tabs of zeros: a kind is offered only when it has rows.
  await expect(page.getByRole("tab", { name: /· 0$/ })).toHaveCount(0);
  await page.getByRole("textbox", { name: "Search feedback" }).fill(subject);
  await expect(page.getByTestId("feedback-row")).toHaveCount(1);
  await shot(page, "IL-39");

  await row.hover();
  await row.getByRole("button", { name: "Undo" }).click();
  await expect(row).toContainText("Undone");
  await expect(row.getByRole("button", { name: "Undo" })).toHaveCount(0);
  const actions = (await feedback(request)).map((item) => item.action);
  expect(actions).toContain("undone");
  await page.goto("/mail/all");
  await settle(page);
  await (await findRow(page, subject)).click();
  await expect(page.getByRole("combobox", { name: "Importance" })).toHaveText(was);
});

test("agent page: the role is edited on the Parts tab; the next run has it, and Built-in brings the old one back", async ({ page, request }) => {
  await page.goto("/agent/mail");
  const parts = page.getByTestId("agent-part");
  await expect(parts.first()).toBeVisible();
  await parts.filter({ hasText: "Role" }).click();
  const editor = page.getByTestId("agent-page").getByRole("textbox", { name: "Role" });
  const before = await editor.inputValue();
  const added = `Always say which project an email is about ${Date.now()}.`;
  await editor.fill(`${before}\n\n${added}`);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("agent-part").filter({ hasText: "Role" })).toContainText("Edited");
  await shot(page, "agent-page-parts");
  const sent = async () => JSON.stringify((await post(request, "/api/queries/agent.preview", { agent: "mail" })).layers);
  expect(await sent()).toContain(added);
  await page.getByRole("combobox", { name: "Version" }).click();
  await page.getByRole("option", { name: "Built-in" }).click();
  await expect(editor).not.toHaveValue(new RegExp(added));
  expect(await sent()).not.toContain(added);
});

test("agent page: it opens on the prompt every run gets; an email adds its parts; the outline jumps", async ({ page }) => {
  await page.goto("/agent/mail");
  const sample = page.getByRole("combobox", { name: "Sample email" });
  await expect(sample).toHaveText("Prompt only");
  const prompt = page.getByTestId("agent-prompt");
  await page.getByTestId("agent-part").filter({ hasText: "Know-how" }).click();
  await expect(prompt.locator('[data-part="know-how"]')).toBeInViewport();
  // Prompt only: the fixed parts and nothing from an email.
  await expect(prompt.locator('[data-part="given"]')).toHaveCount(0);
  // Preview renders the prompt's Markdown; Code shows it as written.
  await expect(prompt.locator("pre")).toHaveCount(0);
  await shot(page, "agent-page-preview");
  await page.getByRole("radio", { name: "Code" }).click();
  await expect(prompt.locator("pre").first()).toBeVisible();
  await page.getByRole("radio", { name: "Preview" }).click();
  // An email: its parts join, and what isn't sent folds under one line.
  await sample.click();
  await page.getByRole("option", { name: "Latest email" }).click();
  await expect(prompt.locator('[data-part="given"]')).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "This email" })).toBeVisible();
  await page.getByText(/\d+ off$/).click();
  await expect(page.getByRole("list", { name: "Off" })).toBeVisible();
  await shot(page, "agent-page-email");
  await page.getByRole("tab", { name: "Runs" }).click();
  await shot(page, "agent-page-runs");
});

test("IL-40 Posty › Agents is a chart: you, Posty, its agents left to right; a click shows its lines and its prompt beside it", async ({ page }) => {
  // Old links to Back office › Agents still land on it; the sidebar has it under Posty.
  await page.goto("/backoffice?section=agents");
  await expect(page).toHaveURL(/\/agents$/);
  await page.goto("/agents?tab=agents");
  await expect(page.getByRole("navigation").getByRole("link", { name: "Agents" })).toHaveAttribute("aria-current", "page");
  const chart = page.getByTestId("agents-chart");
  await expect(chart).toBeVisible();
  await expect(chart.getByRole("button", { name: "Posty" })).toBeVisible();
  await expect(page.getByTestId("chart-dotted")).toHaveCount(0);
  await shot(page, "IL-40");
  // Scrolling over the chart zooms around the pointer; Fit brings the whole team back.
  const widthOf = async () => Number((await chart.getAttribute("viewBox"))?.split(" ")[2]);
  const fitted = await widthOf();
  const area = await chart.boundingBox();
  await page.mouse.move((area?.x ?? 0) + (area?.width ?? 0) / 2, (area?.y ?? 0) + (area?.height ?? 0) / 2);
  await page.mouse.wheel(0, -400);
  await expect.poll(widthOf).toBeLessThan(fitted);
  await page.getByRole("button", { name: "Fit" }).click();
  await expect.poll(widthOf).toBe(fitted);
  await expect(page.getByTestId("chart-live")).toHaveCount(0);
  await expect(page.getByTestId("nav-live")).toHaveCount(0);
  // While an agent works, every link from you to it flows and the sidebar shows a dot.
  await page.route("**/api/queries/agents.cards", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.cards = body.cards.map((card: { id: string }) => (card.id === "mail" ? { ...card, now: { state: "working" } } : card));
    // A routine the person made: it sits beside the Routines agent, which makes routines.
    const routines = body.cards.find((card: { id: string }) => card.id === "routines");
    body.cards.push({ ...routines, id: "schedule-99", name: "Friday status", handle: "friday-status", kind: "yours", may_assign_to: [] });
    body.cards.find((card: { default: boolean }) => card.default).may_assign_to.push("schedule-99");
    // An agent that leads its own team: its members sit in a lane under its name.
    body.cards.push({ ...routines, id: "plugin:jarvis", name: "JARVIS", handle: "jarvis", kind: "installed", may_assign_to: [] });
    body.cards.find((card: { id: string }) => card.id === "computer").may_assign_to = ["plugin:jarvis"];
    await route.fulfill({ response, json: body });
  });
  // An open task is a count inside the agent's box; the task itself shows on hover.
  await page.route("**/api/queries/agents.map", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.edges = [{ task_id: 1, source: "session", target: "mail", state: "working", objective: "Sort the newsletters into Reading", messages: 0, waiting: "", trouble: null }];
    await route.fulfill({ response, json: body });
  });
  await page.reload();
  await expect(page.getByTestId("chart-live")).toHaveCount(2);
  await expect(page.getByTestId("chart-lane")).toHaveText("Computer agent's team · 1");
  const badge = page.getByTestId("chart-task");
  const count = badge.locator("text").first();
  await expect(count).toHaveText("1 task");
  const detail = badge.locator(":scope > g").nth(1);
  await expect(detail).toHaveCSS("opacity", "0");
  await count.hover({ timeout: 10_000 });
  await expect(detail).toHaveCSS("opacity", "1");
  await expect(detail).toContainText("Sort the newsletters");
  await page.unroute("**/api/queries/agents.map");
  await expect(page.getByTestId("nav-live")).toBeVisible();
  await shot(page, "IL-40-running");
  // Routines fold into the Routines agent's box; opening it lays them out beside it.
  await expect(chart.getByRole("button", { name: /Friday status/ })).toHaveCount(0);
  await expect(chart.getByRole("button", { name: /Routines agent/ })).toContainText("1 routine");
  await chart.getByRole("button", { name: /Routines agent/ }).click({ timeout: 10_000 });
  const routine = await chart.getByRole("button", { name: /Friday status/ }).boundingBox();
  const maker = await chart.getByRole("button", { name: /Routines agent/ }).boundingBox();
  expect(routine && maker && routine.x > maker.x + maker.width).toBe(true);
  await page.keyboard.press("Escape");
  await page.unroute("**/api/queries/agents.cards");
  await page.reload();
  await expect(page.getByTestId("chart-live")).toHaveCount(0);
  await chart.getByRole("button", { name: "Mail agent" }).click();
  await expect(page.getByTestId("chart-dotted")).toHaveCount(1);
  const panel = page.getByRole("complementary", { name: "Agent" });
  await expect(panel.getByRole("heading", { name: "Mail agent" })).toBeVisible();
  await expect(panel.getByTestId("agent-part").first()).toBeVisible();
  await expect(panel.getByTestId("prompt-part").first()).toBeVisible();
  await shot(page, "IL-40-open");
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await page.getByRole("tab", { name: "Work" }).click();
  await expect(page.getByTestId("work-list")).toBeAttached();
  await page.getByRole("tab", { name: "How they think" }).click();
  await expect(page.getByRole("heading", { name: /Conversation memory/ })).toBeVisible();
});

const NIGHT = "/agent/schedules/built-in/night-shift";
/** Pause or Resume on the routine's name, as for any routine. */
async function nightShift(page: Page, action: "Pause" | "Resume") {
  await page.getByRole("heading", { level: 1 }).click({ button: "right" });
  await page.getByRole("menuitem", { name: action }).click();
}

test("IL-48 learning overnight is the Night shift routine, turned off and on there", async ({ page, request }) => {
  const on = async () => (await post(request, "/api/queries/schedules.list", {})).night_shift_enabled;
  expect(await on()).toBe(true);
  await page.goto(NIGHT);
  await nightShift(page, "Pause");
  await expect.poll(on).toBe(false);
  await page.reload();
  await expect(page.getByText("Paused", { exact: true }).first()).toBeVisible();
  await shot(page, "IL-48-switch");
  await nightShift(page, "Resume");
  await expect.poll(on).toBe(true);
  // Found by its words in Settings' own search.
  await page.goto("/settings?section=models");
  await page.getByTestId("settings-search").fill("overnight");
  const found = page.getByTestId("settings-search-result");
  await expect(found).toHaveCount(1);
  await found.click();
  await expect(page).toHaveURL(new RegExp(NIGHT));
});

test("IL-49 each part of learning overnight has its own switch, off when the routine is paused", async ({ page, request }) => {
  const parts = async () => (await post(request, "/api/queries/schedules.list", {})).night_parts;
  const all = { corrections: true, habits: true, drafts: true, tidy: true };
  expect(await parts()).toEqual(all);
  await page.goto(NIGHT);
  const labels = ["Changes you make to mail", "Work you ask for again and again", "Changes you make to drafts", "Tidy its notes"];
  for (const name of labels) await expect(page.getByRole("switch", { name })).toBeChecked();
  await shot(page, "IL-49-switches");
  const drafts = page.getByRole("switch", { name: "Changes you make to drafts" });
  await drafts.click();
  await expect.poll(parts).toEqual({ ...all, drafts: false });
  await page.reload();
  await expect(drafts).not.toBeChecked();
  await nightShift(page, "Pause");
  for (const name of labels) await expect(page.getByRole("switch", { name })).toBeDisabled();
  await nightShift(page, "Resume");
  await drafts.click();
  await expect.poll(parts).toEqual(all);
});
