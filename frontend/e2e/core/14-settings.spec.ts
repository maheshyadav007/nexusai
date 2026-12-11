import { expect, test } from "@playwright/test";
import { openCoreHome, shot } from "./mailbox";

// Section 14 of docs/CORE_FEATURES.md. Each test is one feature, named by its ID.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("ST-1 opens on You: name, role, signature, what matters to you", async ({ page }) => {
  await page.goto("/settings");
  const you = page.getByRole("link", { name: "You", exact: true });
  await expect(you).toBeVisible();
  await expect(you).toHaveAttribute("aria-current", /page|true/);
  const sections = await page.getByRole("link").filter({ hasText: /^(You|General|Mail|Privacy|Models)$/ }).allInnerTexts();
  expect(sections[0], "You is first").toBe("You");
  for (const text of ["Signature", "What matters most", "About your work"]) await expect(page.getByText(text, { exact: true }).first(), text).toBeVisible();
  // Name and role are edited together on the card.
  await page.getByRole("button", { name: "Edit" }).first().click();
  await expect(page.getByLabel("Role")).toBeVisible();
  await shot(page, "ST-1");
});
