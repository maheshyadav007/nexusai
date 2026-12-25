import { expect, test } from "@playwright/test";

test.beforeAll(async ({ request }) => {
  await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/NexusAI` } });
  await request.post("/api/commands/onboarding.finish", { data: {} });
});

test("password visibility toggles without changing the secret", async ({ page }) => {
  await page.goto("/connectors");
  await page.getByRole("button", { name: /^Email / }).click();
  const password = page.getByLabel("Password", { exact: true });
  await password.fill("test-only-secret");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Show password", exact: true }).click();
  await expect(password).toHaveAttribute("type", "text");
  await expect(password).toHaveValue("test-only-secret");
  await page.getByRole("button", { name: "Hide password", exact: true }).click();
  await expect(password).toHaveAttribute("type", "password");
});

test("desktop header integrates actions and exposes staged update controls", async ({ page }) => {
  await page.addInitScript(() => {
    let phase: "idle" | "available" | "ready" = "idle";
    const status = async () => ({ state: phase, version: "0.1.0", availableVersion: phase === "idle" ? null : "0.1.1", percent: phase === "ready" ? 100 : 0, error: null, configured: true });
    window.nexusDesktop = {
      platform: "win32", caption: async () => {}, status,
      action: async action => { if (action === "check") phase = "available"; if (action === "download") phase = "ready"; return status(); },
      notify: async () => true,
    };
  });
  await page.route("**/api/queries/categories.list", route => route.fulfill({ json: { categories: Array.from({ length: 25 }, (_, index) => ({ name: `Category ${index + 1}`, in_priority: false, proposed: false, count: 1, unread: 0 })) } }));
  await page.goto("/today");
  await expect(page.locator(".desktop-caption")).toBeVisible();
  await expect(page.locator("#nexus-window-tools")).not.toBeEmpty();
  await expect(page.locator("header.h-topbar")).toHaveCount(0);
  // The app's name is the sidebar's; the caption holds Back, the island and the window's buttons.
  await expect(page.locator(".desktop-caption")).not.toContainText("NexusAI");
  await expect(page.locator(".desktop-caption .window-nav")).toHaveCSS("app-region", "no-drag");
  // The island's row covers Back, so it must be no drag area, nor a hole in the caption's.
  await expect(page.locator(".desktop-caption .island-anchor")).toHaveCSS("app-region", "none");
  // A dialog opens below the caption, not under it.
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.locator(".dialog-overlay")).toHaveCSS("top", "44px");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("nav-home-reads")).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await nav.getByRole("link", { name: "Tasks", exact: true }).scrollIntoViewIfNeeded();
  await expect(nav.getByRole("link", { name: "Tasks", exact: true })).toBeInViewport();
  await nav.getByRole("link", { name: "Sessions", exact: true }).scrollIntoViewIfNeeded();
  await expect(nav.getByRole("link", { name: "Sessions", exact: true })).toBeInViewport();
  await expect(nav.getByRole("link", { name: "Today", exact: true })).toBeInViewport();
  await page.screenshot({ path: "test-results/beta-today-desktop.png", fullPage: true });
  await page.getByTestId("assistant-pill").click();
  const caption = await page.locator(".desktop-caption").boundingBox();
  await expect(page.getByTestId("assistant-dock")).toHaveCSS("top", `${caption!.y + caption!.height}px`);
  await page.getByRole("button", { name: "Minimize", exact: true }).click();
  await page.getByTestId("account-menu-trigger").click();
  await expect(page.getByRole("menuitem", { name: "Restart NexusAI" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Quit NexusAI" })).toBeVisible();
  await page.getByRole("menuitem", { name: /^Updates/ }).click();
  await page.getByRole("button", { name: "Check for updates", exact: true }).click();
  await expect(page.getByRole("button", { name: "Download update", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Download update", exact: true }).click();
  await expect(page.getByRole("button", { name: "Restart to update", exact: true })).toBeVisible();
  await page.screenshot({ path: "test-results/beta-about-updates.png", fullPage: true });
});

test("the minimised chat stays fixed at the bottom and the document does not scroll", async ({ page }) => {
  await page.setViewportSize({ width: 1080, height: 720 });
  await page.goto("/today");
  // Minimised, the chat is a small pill in the bottom-right corner (2026-12-05: the bar went).
  const pill = page.getByTestId("assistant-pill");
  await expect(pill).toBeInViewport({ ratio: 1 });
  await expect(pill).toHaveCSS("position", "fixed");
  const box = await pill.boundingBox();
  expect(box!.width).toBeLessThan(400);
  expect(box!.x + box!.width).toBeGreaterThan(1080 - 100);
  expect(box!.y + box!.height).toBeLessThanOrEqual(720);
  expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(720);
  await expect(page.locator("html")).toHaveCSS("overscroll-behavior", "none");
  await page.mouse.move(900, 400);
  await page.mouse.wheel(0, 1000);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await expect(pill).toBeInViewport({ ratio: 1 });
  await page.screenshot({ path: "test-results/review-today.png" });
});

test("a new folder stays in its home, empty or not, after navigation", async ({ page }) => {
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const names = [`Review empty A ${Date.now()}`, `Review empty B ${Date.now()}`];
  for (const name of names) {
    await nav.getByRole("link", { name: "Read by Posty", exact: true }).click({ button: "right" });
    await page.getByRole("menuitem", { name: "New folder" }).click();
    const dialog = page.getByRole("dialog", { name: "New folder" });
    await dialog.getByRole("radio", { name: "Posty", exact: true }).click();
    await dialog.getByRole("textbox", { name: "What goes here" }).fill("Reviews of empty folders");
    await dialog.getByRole("button", { name: "Next" }).click();
    await dialog.getByRole("button", { name: "Next" }).click();
    await dialog.getByRole("textbox", { name: "Name", exact: true }).fill(name);
    await dialog.getByRole("button", { name: "Create", exact: true }).click();
    await expect(page).toHaveURL(new RegExp(encodeURIComponent(name) + "$"));
  }
  await page.getByRole("link", { name: "Today", exact: true }).click();
  // Arrived first: a page change moves focus, which puts an open menu away.
  await expect(page).toHaveURL(/\/today$/);
  // Its folders are in the home's menu (2026-12 look). The page may still move focus as it
  // settles, which puts a just-opened menu away, so point again until it stays.
  const menu = page.getByRole("dialog", { name: "Read by Posty and its folders" });
  await expect(async () => {
    await page.mouse.move(700, 400);
    await nav.getByRole("link", { name: "Read by Posty", exact: true }).hover();
    await expect(menu).toBeVisible({ timeout: 1_000 });
  }).toPass();
  for (const name of names) await expect(menu.getByRole("link", { name, exact: true })).toHaveCount(1);
});

test("web settings offer browser actions instead of desktop process controls", async ({ page }) => {
  await page.goto("/today");
  await page.getByTestId("account-menu-trigger").click();
  await expect(page.getByRole("menuitem", { name: "Close tab", exact: true })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Quit NexusAI" })).toHaveCount(0);
  await page.getByRole("menuitem", { name: "Reload tab", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});
