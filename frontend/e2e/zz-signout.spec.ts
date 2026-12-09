import { expect, test } from "@playwright/test";
test("each signed-in provider can sign out from its ⋯", async ({ page }) => {
  await page.goto("/settings?section=models");
  const claude = page.getByTestId("provider-claude-cli");
  await expect(claude).toContainText("Signed in through Claude Code");
  await page.getByRole("button", { name: "More for Claude" }).click();
  const signOut = page.waitForResponse("**/api/commands/models.cli.signOut");
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  expect((await signOut).status()).toBe(200);
  await page.screenshot({ path: "/Users/maheshyadav/Projects/nexusai/output/model-effort-picker-mockup/sign-out.png" });
});
