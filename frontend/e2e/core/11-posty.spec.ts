import { expect, test } from "@playwright/test";
import { answers, findRow, openCoreHome, settle, shot } from "./mailbox";

// Section 11 of docs/CORE_FEATURES.md: Posty on mail.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("PM-9 Hide from AI and Let the AI read: Mail › Folder › Name, one size, with Undo", async ({ page }) => {
  await page.goto("/mail/all");
  await settle(page);
  // Hidden mail offers the same dialog the other way, starting on the subject's tag.
  await (await findRow(page, `${answers.ci.subjectPrefix} #101 passed`)).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Let the AI read" }).click();
  const letIn = page.getByTestId("hide-from-ai");
  await expect(page.getByRole("dialog", { name: "Let the AI read" })).toContainText("into Read by Posty");
  await expect(letIn.getByRole("checkbox", { name: /\[Jenkins\]/ })).toBeChecked();
  await page.keyboard.press("Escape");
  await expect(letIn).toHaveCount(0);

  await (await findRow(page, `${answers.filler.subjectPrefix} 7`)).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Hide from AI" }).click();
  const dialog = page.getByTestId("hide-from-ai");
  const sheet = page.getByRole("dialog", { name: "Hide from AI" });
  const height = async () => (await sheet.boundingBox())?.height ?? 0;
  await expect(sheet).toContainText("into Kept private");
  // No tag in this subject, so its sender starts ticked; senders are any of them.
  await expect(dialog).toContainText("any of them");
  await expect(dialog.getByRole("checkbox", { name: /Arjun/ })).toBeChecked();
  const first = await height();
  await dialog.getByRole("button", { name: "Next" }).click();
  // Folder: the group itself first, and the footer says how many move now.
  await expect(dialog.getByRole("radio", { name: /^Kept private/ })).toBeChecked();
  await expect(dialog.getByRole("checkbox", { name: /^Move \d+ now$/ })).toBeChecked();
  expect(await height()).toBe(first);
  await dialog.getByRole("radio", { name: /New folder/ }).click();
  await expect(dialog.getByRole("textbox", { name: "Name", exact: true })).toHaveValue(/Arjun/);
  await expect(dialog.getByRole("button", { name: "Create and hide" })).toBeEnabled();
  expect(await height()).toBe(first);
  await shot(page, "PM-9");
  // Back to the group itself, and hide.
  await dialog.getByRole("button", { name: "Back" }).click();
  await dialog.getByRole("radio", { name: /^Kept private/ }).click();
  await dialog.getByRole("button", { name: "Hide", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText(/is hidden from AI/).first()).toBeVisible();
  // Undo puts the sender's mail back where it was.
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect(await findRow(page, `${answers.filler.subjectPrefix} 7`)).toBeVisible();
});
