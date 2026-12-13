import { expect, test, type APIRequestContext } from "@playwright/test";
import { answers, findRow, openCoreHome, post, settle, shot } from "./mailbox";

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
  await page.getByRole("textbox", { name: "Search memory" }).fill(text);
  const row = page.getByRole("table", { name: "Memory" }).getByTestId("memory-row");
  await expect(row).toHaveCount(1);
  await page.getByRole("radiogroup", { name: "Kind" }).getByRole("radio", { name: "Facts" }).click();
  await expect(row).toHaveCount(0);
  await page.getByRole("radiogroup", { name: "Kind" }).getByRole("radio", { name: "Instructions" }).click();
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
  // Brief holds no corrections, so the row isn't there.
  await page.getByRole("tab", { name: /^Brief/ }).click();
  await expect(page.getByTestId("feedback-row").filter({ hasText: subject })).toHaveCount(0);
  await page.getByRole("tab", { name: /^Corrections/ }).click();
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
