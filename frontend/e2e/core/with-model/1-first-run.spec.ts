import { expect, test } from "@playwright/test";
import { openCoreHome, settle, shot, signIn } from "../mailbox";

// Section 1 of docs/CORE_FEATURES.md, where a model is signed in partway.

test.beforeAll(async ({ request }) => openCoreHome(request));

test("FR-5 What's left of setup is the letter's first line, with a filled button, and Later moves it to the sidebar", async ({ page, request }) => {
  test.info().annotations.push({ type: "partial", description: "that the line goes once every step is done isn't checked" });
  const line = page.getByTestId("needs-you").getByRole("listitem").first();
  // Until mail is sorted Posty reads none of it, so that comes first, said once and with no Later.
  await page.goto("/today");
  await settle(page);
  await expect(line).toContainText("Sort your mail first");
  await expect(page.getByRole("link", { name: "Sort my mail" })).toHaveCount(1);
  await expect(page.getByTestId("setup-line")).toHaveCount(2);
  await shot(page, "FR-5-sort");
  await line.click({ button: "right" });
  await expect(page.getByRole("menuitem", { name: "Later" })).toHaveCount(0);
  await line.click();
  await expect(page).toHaveURL(/\/mail\/sort/);
  // Answered here, not on the server: skipping for real starts reading the mail other checks use.
  await page.route("**/api/queries/mail.sort.get", (route) => route.fulfill({ json: { state: "skipped" } }));
  await page.goto("/today");
  await settle(page);
  await expect(line).toContainText("Connect a model");
  await expect(line.getByRole("link", { name: "Connect" })).toBeVisible();
  // The checks before this one can leave to-dos of their own in the shared mailbox.
  await expect(page.getByTestId("today-count")).toHaveText(/needs? you today/);
  await shot(page, "FR-5");
  await line.click();
  await expect(page).toHaveURL(/\/settings\?section=models/);

  await signIn(request);
  await page.goto("/today");
  await settle(page);
  await expect(line).toContainText("Read your past mail");
  await line.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Later" }).click();
  await expect(page.getByTestId("setup-line")).toHaveCount(0);
  await page.getByTestId("nav-setup").getByRole("button").click();
  await expect(line).toContainText("Read your past mail");
});
