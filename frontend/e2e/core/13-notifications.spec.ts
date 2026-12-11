import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openCoreHome, post, shot } from "./mailbox";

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
