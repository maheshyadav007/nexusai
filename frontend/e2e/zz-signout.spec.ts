import { expect, test } from "@playwright/test";
test("each signed-in provider can sign out by right-click", async ({ page }) => {
  await page.goto("/settings?section=models");
  const claude = page.getByTestId("provider-claude-cli");
  await expect(claude).toContainText("Signed in through Claude Code");
  await claude.getByTestId("provider-line").click({ button: "right" });
  const signOut = page.waitForResponse("**/api/commands/models.cli.signOut");
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  expect((await signOut).status()).toBe(200);
  await page.screenshot({ path: "test-results/sign-out.png" });
});
