import { expect, test } from "@playwright/test";
import { openCoreHome, post, shot } from "./mailbox";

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

test("ST-2 accounts: mail account and model sign-in, each with status and Test", async ({ page }) => {
  // Knox is left out: messenger rows are set aside for now.
  await page.goto("/connectors?connector=email");
  await expect(page.getByTestId("mail-state")).toContainText(/Up to date|Syncing|Connected/, { timeout: 30_000 });
  await page.getByRole("button", { name: "Test", exact: true }).click();
  await expect(page.getByTestId("account-test")).toHaveText("Connection works", { timeout: 30_000 });
  await shot(page, "ST-2");
  await page.goto("/settings?section=models");
  const claude = page.getByTestId("provider-claude-cli");
  for (const id of ["chatgpt", "claude-cli", "gemini"]) await expect(page.getByTestId(`provider-${id}`).getByText(/signed in|Not signed in|Signed in|Ready/i).first()).toBeVisible();
  await claude.getByRole("button", { name: "More for Claude" }).click();
  await page.getByRole("menuitem", { name: "Send a test message" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Send test" }).click();
  await expect(page.getByTestId("model-reply")).not.toBeEmpty({ timeout: 30_000 });
});

test("ST-3 Posty: model, and what it may do without asking (Allow / Ask / Off)", async ({ page }) => {
  await page.goto("/settings?section=models");
  await expect(page.getByRole("list", { name: "Models" })).toBeVisible();
  await page.goto("/settings?section=privacy");
  // The choices per tool are for Custom; in the other presets they're shown but locked.
  await expect(page.getByRole("radio", { name: /^Auto \/ YOLO/ })).toBeChecked();
  await expect(page.getByRole("radiogroup", { name: "Mail", exact: true }).getByRole("radio", { name: "Ask first" })).toBeDisabled();
  await page.getByRole("radio", { name: /^Custom/ }).click();
  for (const group of ["Sending", "Mail", "Documents and memory"]) {
    const choice = page.getByRole("radiogroup", { name: group });
    for (const option of ["Approve", "Ask first", "Off"]) await expect(choice.getByRole("radio", { name: option }), `${group}: ${option}`).toBeVisible();
  }
  const mail = page.getByRole("radiogroup", { name: "Mail" });
  const was = (await mail.getByRole("radio", { name: "Approve" }).isChecked()) ? "Approve" : "Ask first";
  await mail.getByRole("radio", { name: "Ask first" }).click();
  await page.reload();
  await expect(page.getByRole("radiogroup", { name: "Mail" }).getByRole("radio", { name: "Ask first" })).toBeChecked();
  await shot(page, "ST-3");
  await page.getByRole("radiogroup", { name: "Mail" }).getByRole("radio", { name: was }).click();
  await page.getByRole("radio", { name: /^Auto \/ YOLO/ }).click();
  await expect(page.getByRole("radio", { name: /^Auto \/ YOLO/ })).toBeChecked();
});

test("ST-4 what Posty knows about you: see, edit and remove each item", async ({ page }) => {
  const fact = `Prefers calls before ten ${Date.now()}`;
  await page.goto("/agent/memory");
  await page.getByRole("button", { name: "New memory" }).click();
  const added = page.getByTestId("memory-detail");
  await added.getByRole("textbox", { name: "Memory" }).first().fill(fact);
  await added.getByRole("button", { name: "Save" }).click();
  // Each item is its own row in the one memory table: open it, edit it, stop using it.
  const row = page.getByTestId("memory-row").filter({ hasText: fact });
  await expect(row).toHaveCount(1);
  await row.getByRole("button", { name: fact }).click();
  const editor = page.getByTestId("memory-detail").getByRole("textbox", { name: "Memory" }).first();
  await editor.fill(`${fact} on weekdays`);
  await page.getByTestId("memory-detail").getByRole("button", { name: "Save" }).click();
  await page.reload();
  await expect(page.getByTestId("memory-row").filter({ hasText: `${fact} on weekdays` })).toHaveCount(1);
  await shot(page, "ST-4");
  await page.getByTestId("memory-row").filter({ hasText: fact }).hover();
  await page.getByTestId("memory-row").filter({ hasText: fact }).getByRole("button", { name: "Stop using" }).click();
  await expect(page.getByTestId("memory-row").filter({ hasText: fact })).toHaveCount(0);
});

test("ST-5 notifications: kinds on or off, quiet hours, sound", async ({ page }) => {
  await page.goto("/settings?section=notifications");
  // A link to the part lands on it, even while the parts above it are still loading.
  await expect(page.getByRole("switch", { name: "Quiet hours" })).toBeInViewport();
  await expect(page.getByRole("combobox", { name: "From" })).toBeVisible();
  await expect(page.getByRole("switch", { name: "Play sounds" })).toBeVisible();
  for (const kind of ["Important mail", "Something needs you", "A chat finished", "Reminders"]) await expect(page.getByRole("switch", { name: kind })).toBeVisible();
  // A kind turned off stays off (it's neither heard nor popped up: tests/alerts.test.ts).
  const saved = page.waitForResponse((response) => response.url().includes("/api/commands/settings"));
  await page.getByRole("switch", { name: "A chat finished" }).click();
  await saved;
  await page.reload();
  await expect(page.getByRole("switch", { name: "A chat finished" })).not.toBeChecked();
  await shot(page, "ST-5");
  await page.getByRole("switch", { name: "A chat finished" }).click();
  await expect(page.getByRole("switch", { name: "A chat finished" })).toBeChecked();
});

test("ST-6 appearance: light, dark, follow system", async ({ page }) => {
  await page.goto("/settings?section=general");
  const theme = page.getByRole("radiogroup", { name: "Theme" });
  await theme.getByRole("radio", { name: "Dark" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", /dark/);
  await shot(page, "ST-6");
  await theme.getByRole("radio", { name: "Follow system" }).click();
  await expect(theme.getByRole("radio", { name: "Follow system" })).toBeChecked();
  await theme.getByRole("radio", { name: "Light" }).click();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /dark/);
});

test("ST-7 this computer: where data lives, storage used, recovery key (start with Windows in the desktop app)", async ({ page, request }) => {
  const home = (await post(request, "/api/home/status", {})).path as string;
  await page.goto("/settings?section=computer");
  await expect(page.getByText(home)).toBeVisible();
  await expect(page.getByText("Used by NexusAI")).toBeVisible();
  await expect(page.getByText(/\d+(\.\d)? (MB|GB)/).first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Recovery key" })).toBeVisible();
  await shot(page, "ST-7");
});

test("ST-8 search settings by word", async ({ page }) => {
  await page.goto("/settings");
  await page.getByRole("searchbox", { name: /Search settings/ }).fill("quiet");
  const found = page.getByRole("list", { name: "Settings found" });
  await expect(found.getByRole("button", { name: /Notifications/ })).toBeVisible();
  await shot(page, "ST-8");
  await found.getByRole("button", { name: /Notifications/ }).click();
  await expect(page.getByRole("switch", { name: "Quiet hours" })).toBeInViewport();
});

test("ST-9 new install reads in Bookish: Newsreader headings, Inter text", async ({ page }) => {
  await page.goto("/settings?section=general");
  await expect(page.getByRole("radio", { name: /Bookish/ })).toBeChecked();
  const family = (name: string) => page.evaluate((n) => getComputedStyle(document.body).getPropertyValue(n).toLowerCase(), name);
  await expect.poll(() => family("--type-family-serif")).toContain("newsreader");
  await expect.poll(() => family("--type-family-sans")).toContain("inter");
  await shot(page, "ST-9");
});

test("ST-10 a link to one part of Settings opens with that part at the top, even the last one", async ({ page }) => {
  for (const part of ["profile", "me", "rules"]) {
    await page.goto(`/settings?section=${part}`);
    const target = page.locator(`#part-${part}`);
    await expect(target).toBeInViewport();
    // At the top: nothing of the part above it shows, and it isn't left low on the screen.
    await expect.poll(async () => (await target.boundingBox())?.y ?? 9999, { message: part }).toBeLessThan(200);
  }
  await shot(page, "ST-10");
});

test("ST-11 You starts filled: your name and the names people call you, found from your mail", async ({ page, request }) => {
  const me = await post(request, "/api/queries/me.get", {});
  expect(me.names.length, "names found without the person typing them").toBeGreaterThan(0);
  await page.goto("/settings?section=profile");
  await expect(page.getByTestId("profile-names")).toBeVisible();
  await expect(page.locator("#part-profile").getByText(me.names[0], { exact: false }).first()).toBeVisible();
  await shot(page, "ST-11");
});
