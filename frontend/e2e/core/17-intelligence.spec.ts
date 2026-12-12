import { expect, test, type APIRequestContext } from "@playwright/test";
import { answers, findRow, openCoreHome, post, settle } from "./mailbox";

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
