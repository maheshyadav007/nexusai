import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { CONTROL, ME, openCoreHome, post, shot } from "./mailbox";

// Section 13 of docs/CORE_FEATURES.md. Each test is one feature, named by its ID.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

const stamp = (date: Date) => {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
};

/** A reminder already due fires at once: a notification that needs the person. */
async function dueReminder(request: APIRequestContext, title: string) {
  await post(request, "/api/commands/reminders.save", { title, when: stamp(new Date(Date.now() - 60_000)) });
  await expect.poll(async () => ((await post(request, "/api/queries/notifications.list", {})).items as { title: string }[]).some((item) => item.title === title), { timeout: 30_000 }).toBe(true);
}

async function openBell(page: Page) {
  await page.goto("/today");
  await page.getByRole("button", { name: /^Notifications/ }).first().click();
  return page.getByRole("dialog").filter({ has: page.getByRole("heading", { name: "Notifications" }) });
}

test("NT-2 bell shows the count of things that need the person now, not everything", async ({ page, request }) => {
  await post(request, "/api/commands/notifications.markRead", {});
  await dueReminder(request, "NT-2 pay the bill");
  const list = await post(request, "/api/queries/notifications.list", {});
  expect(list.needs_you, "only what needs the person is counted").toBeLessThanOrEqual(list.unread);
  await page.goto("/today");
  const bell = page.getByRole("button", { name: `Notifications, ${list.needs_you} need you` });
  await expect(bell).toBeVisible();
  await expect(page.getByTestId("notifications-dot")).toBeVisible();
  await bell.click();
  await expect(page.getByText(`· ${list.needs_you} need you`)).toBeVisible();
  await shot(page, "NT-2");
  // Read, it no longer needs the person: the dot goes.
  await post(request, "/api/commands/notifications.markRead", {});
  await page.goto("/today");
  await expect(page.getByTestId("notifications-dot")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Notifications", exact: true })).toBeVisible();
});

test("NT-3 notification list: newest first, grouped by source, act from the list", async ({ page, request }) => {
  await dueReminder(request, "NT-3 older reminder");
  await dueReminder(request, "NT-3 newer reminder");
  const panel = await openBell(page);
  const reminders = panel.getByRole("region", { name: "Reminders" });
  await expect(reminders).toBeVisible();
  const titles = await reminders.getByRole("listitem").allInnerTexts();
  expect(titles.findIndex((text) => text.includes("NT-3 newer")), "newest first").toBeLessThan(titles.findIndex((text) => text.includes("NT-3 older")));
  await shot(page, "NT-3");
  // Act from the list: Mark read on the row moves it out of what needs you, into Earlier.
  const row = reminders.getByRole("listitem").filter({ hasText: "NT-3 newer" });
  await row.hover();
  await row.getByRole("button", { name: "Mark read" }).click();
  await expect(panel.getByRole("region", { name: "Earlier" }).getByRole("listitem").filter({ hasText: "NT-3 newer" })).toBeVisible();
  // Opening a row goes to its item.
  await reminders.getByRole("listitem").filter({ hasText: "NT-3 older" }).getByRole("button").first().click();
  await expect(page).toHaveURL(/\/planner\/reminders/);
});

test("NT-4 Mark all read and Clear all, on one line", async ({ page, request }) => {
  await dueReminder(request, "NT-4 reminder");
  const panel = await openBell(page);
  const header = panel.getByTestId("notifications-header");
  const markAll = header.getByRole("button", { name: "Mark all read" });
  const clearAll = header.getByRole("button", { name: "Clear all" });
  await expect(markAll).toBeVisible();
  await expect(clearAll).toBeVisible();
  const [a, b, title] = await Promise.all([markAll.boundingBox(), clearAll.boundingBox(), header.getByRole("heading", { name: "Notifications" }).boundingBox()]);
  expect(Math.abs((a?.y ?? 0) - (b?.y ?? -100)), "the two on one line").toBeLessThan(4);
  expect((await header.boundingBox())?.height ?? 999, "the header is one line").toBeLessThan((title?.height ?? 0) * 2 + 24);
  await shot(page, "NT-4");
  await markAll.click();
  await expect(page.getByTestId("notifications-dot")).toHaveCount(0);
  // Clear all closes the panel so its toast's Undo is in reach (it sat under the panel before).
  await clearAll.click();
  await expect(panel).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect.poll(async () => (await post(request, "/api/queries/notifications.list", {})).items.length).toBeGreaterThan(0);
});

/** Pop-ups land in window.__pops; the app is made to look like it's in the background. */
async function watchPopUps(page: Page) {
  await page.addInitScript(() => {
    const pops: { title: string; body: string; click: () => void }[] = [];
    (window as unknown as { __pops: typeof pops }).__pops = pops;
    class Stub {
      static permission = "granted";
      static requestPermission = async () => "granted";
      onclick: (() => void) | null = null;
      constructor(title: string, options?: { body?: string }) {
        pops.push({ title, body: options?.body ?? "", click: () => this.onclick?.() });
      }
    }
    (window as unknown as { Notification: unknown }).Notification = Stub;
    document.hasFocus = () => false;
  });
}
const popTitles = (page: Page) => page.evaluate(() => (window as unknown as { __pops: { title: string }[] }).__pops.map((pop) => pop.title));

test("NT-1 a pop-up for a due item (and urgent mail, a mention, a finished chat); clicking opens it", async ({ page, request }) => {
  // Urgent mail, a mention and a finished chat take the same path; tests/alerts.test.ts covers each kind.
  await watchPopUps(page);
  await page.goto("/today");
  await expect(page.getByRole("button", { name: /^Notifications/ }).first()).toBeVisible();
  await post(request, "/api/commands/reminders.save", { title: "NT-1 call the bank", when: stamp(new Date(Date.now() - 60_000)) });
  await expect.poll(() => popTitles(page), { timeout: 30_000 }).toContain("NT-1 call the bank");
  await page.evaluate(() => (window as unknown as { __pops: { title: string; click: () => void }[] }).__pops.find((pop) => pop.title === "NT-1 call the bank")?.click());
  await expect(page).toHaveURL(/\/planner\/reminders/);
});

test("NT-5 quiet hours: no sounds or pop-ups in them, except urgent", async ({ page, request }) => {
  const before = await post(request, "/api/queries/quietHours.get", {});
  const now = new Date();
  const hm = (date: Date) => `${String(date.getHours()).padStart(2, "0")}:${String(date.getMinutes()).padStart(2, "0")}`;
  await post(request, "/api/commands/quietHours.save", { ...before, enabled: true, start: hm(new Date(now.getTime() - 60 * 60_000)), end: hm(new Date(now.getTime() + 60 * 60_000)) });
  try {
    await watchPopUps(page);
    await page.goto("/settings?section=notifications");
    await expect(page.getByRole("switch", { name: "Quiet hours" })).toBeChecked();
    await shot(page, "NT-5");
    await dueReminder(request, "NT-5 hushed reminder");
    // It's in the list, but nothing popped up. (Urgent mail still would: tests/alerts.test.ts.)
    await page.waitForTimeout(1500);
    expect(await popTitles(page)).not.toContain("NT-5 hushed reminder");
  } finally {
    await post(request, "/api/commands/quietHours.save", before);
  }
});

test("NT-6 mute notifications from one sender, older ones too", async ({ page, request }) => {
  const sender = "alerts@bank.example";
  const rules = (await post(request, "/api/queries/rules.get", {})).rules;
  const rule = { name: "NT-6 bank", conditions: [{ field: "sender", value: sender }], actions: { notify: true } };
  await post(request, "/api/commands/rules.save", { rules: [...rules, rule] });
  const bankMail = async (subject: string) => post(request, CONTROL, { subject, sender: `Bank <${sender}>`, to: ME, body: "Your statement.", date: new Date().toUTCString() });
  const count = async () => ((await post(request, "/api/queries/notifications.list", {})).items as { about: string }[]).filter((item) => item.about === sender).length;
  try {
    await bankMail("NT-6 statement one");
    await expect.poll(count, { timeout: 60_000 }).toBe(1);
    // One from before senders were kept has none; it's muted by its conversation's sender.
    await page.route("**/api/queries/notifications.list", async (route) => {
      // A request the page dropped when it moved on is already gone.
      const real = await route.fetch().then((response) => response.json()).catch(() => null);
      if (real) await route.fulfill({ json: { ...real, items: real.items.map((item: { about: string }) => ({ ...item, about: "" })) } }).catch(() => undefined);
    });
    const old = await openBell(page);
    const oldRow = old.getByRole("listitem").filter({ hasText: "New mail matched a rule" }).first();
    await oldRow.hover();
    await oldRow.getByRole("button", { name: "Mute this sender" }).click();
    await expect(page.getByText(`Muted ${sender}`, { exact: true })).toBeVisible();
    await post(request, "/api/commands/notifications.mute", { about: sender, muted: false });
    await page.unroute("**/api/queries/notifications.list");
    await page.keyboard.press("Escape");
    const panel = await openBell(page);
    const row = panel.getByRole("listitem").filter({ hasText: "New mail matched a rule" }).first();
    await row.hover();
    await shot(page, "NT-6");
    await row.getByRole("button", { name: `Mute ${sender}` }).click();
    await expect(page.getByText(`Muted ${sender}`, { exact: true })).toBeVisible();
    await bankMail("NT-6 statement two");
    await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "all", limit: 500 })).threads.some((row: { subject: string }) => row.subject === "NT-6 statement two"), { timeout: 60_000 }).toBe(true);
    expect(await count(), "nothing new from the muted sender").toBe(1);
  } finally {
    await post(request, "/api/commands/notifications.mute", { about: sender, muted: false });
    await post(request, "/api/commands/rules.save", { rules });
  }
});
