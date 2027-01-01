import { expect, test } from "@playwright/test";
import { openCoreHome, post, runAgent, setPreset, shot, signIn } from "../mailbox";

// AG rows about pictures Posty makes, on the fake model.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test("PC-48 a picture asked for shows in the chat, opens like a document and is kept in Documents", async ({ page, request }) => {
  await setPreset(request, "auto");
  await page.goto("/agent/sessions/new?view=full");
  await runAgent(page, "posty", `use tool make_picture ${JSON.stringify({ prompt: "An orange square on the desk" })}`);
  const made = page.getByTestId("made-picture");
  await expect(made).toBeVisible();
  await expect.poll(() => made.evaluate((image) => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  await shot(page, "PC-48");
  const documents = (await post(request, "/api/queries/documents.list", { query: "orange square" })).documents as { name: string }[];
  expect(documents.map((row) => row.name)).toContain("an-orange-square-on-the-desk.png");
  await page.getByRole("button", { name: "Open the picture" }).click();
  await expect(page.getByRole("dialog")).toContainText("an-orange-square-on-the-desk.png");
  const large = page.getByRole("dialog").locator("img").first();
  await expect.poll(() => large.evaluate((image) => (image as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);
  await page.waitForTimeout(500);
  await shot(page, "PC-48-open");
  await page.keyboard.press("Escape");
  // A follow-up changes the picture made earlier.
  const key = ((await post(request, "/api/queries/documents.list", { query: "orange square" })).documents as { key: string }[])[0]!.key;
  await page.goto("/agent/sessions/new?view=full");
  await runAgent(page, "posty", `use tool make_picture ${JSON.stringify({ prompt: "The same square with a pen", change: key })}`);
  await expect(page.getByTestId("made-picture")).toBeVisible();
});
