import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { judged, openCoreHome, post, runAgent, settle, shot, signIn } from "../mailbox";

// Section 9 of docs/CORE_FEATURES.md: the Today page, on the fake model. What's still to come is put
// at the day's last minutes, so these read the same at any hour but those.

const pad = (value: number) => String(value).padStart(2, "0");
const day = (ahead = 0) => { const when = new Date(Date.now() + ahead * 86_400_000); return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}`; };
const open = async (page: Page) => { await page.goto("/today"); await settle(page); await expect(page.getByTestId("today-count")).toBeVisible(); };
const needs = (page: Page) => page.getByRole("region", { name: "Needs you" });
const need = (page: Page, text: string | RegExp) => needs(page).getByRole("listitem").filter({ hasText: text });
const said = (page: Page) => page.getByRole("region", { name: /Notifications/ });
const pick = async (page: Page, on: Locator, item: string) => { await on.click({ button: "right" }); await page.getByRole("menuitem", { name: item, exact: true }).click(); };
const mattersOf = async (request: APIRequestContext) => (await post(request, "/api/queries/matters.list", {})).matters as { id: number; title: string; state: string }[];
const taskOf = async (request: APIRequestContext, title: string) => ((await post(request, "/api/queries/tasks.list", { include_done: true })).tasks as { title: string; status: string; thread: number | null }[]).find((row) => row.title === title);
/** Light, dark, a phone, and beside an open chat. */
const looks = async (page: Page, name: string, card = false) => {
  await shot(page, name);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-dark"; });
  await shot(page, `${name}-dark`);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-light"; });
  const size = page.viewportSize()!;
  await page.setViewportSize({ width: 1366, height: 768 });
  await shot(page, `${name}-laptop`);
  await page.setViewportSize({ width: 390, height: 844 });
  const bar = page.getByRole("button", { name: "Collapse sidebar" });
  if (!card) { await bar.click(); await settle(page); }
  expect(await page.evaluate(() => document.documentElement.scrollWidth), "nothing wider than the phone").toBeLessThanOrEqual(390);
  await shot(page, `${name}-phone`);
  // On a phone the app's name opens the sidebar; its own button is there on wider windows.
  if (!card) await page.getByRole("button", { name: "Loom, open the sidebar" }).click();
  await page.setViewportSize(size);
};

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
  // Setup would sit between the greeting and the list; it has checks of its own.
  await post(request, "/api/commands/mail.sort.skip");
  await post(request, "/api/commands/onboarding.dismissChecklist");
});

test("NY-20 Today counts what needs you, each line says what it asks for, and a tick finishes it with Undo", async ({ page, request }) => {
  const mail = [];
  for (const [subject, next_action] of [["Chamber booking", "reply"], ["Sample labels", "do"], ["Spring venue", "decide"], ["Safety note", "read"]] as const) mail.push(await judged(request, { subject }, { status: "waiting_on_you", importance: "high", next_action }));
  await runAgent(page, "brief", `use tool update_brief ${JSON.stringify({ lead: `**Ana wants the chamber slot confirmed** so Jin can book it [mail:${mail[0]!.id}]`, new: [`**The sample labels** have to be printed before noon [mail:${mail[1]!.id}]`, `**Pick the spring venue** from Omar's two offers [mail:${mail[2]!.id}]`, `**The new safety note** applies from Monday [mail:${mail[3]!.id}]`] })}`);
  await post(request, "/api/commands/tasks.save", { title: "Send the signed lease", due: "2020-01-02" });
  for (let index = 1; index <= 12; index += 1) await post(request, "/api/commands/tasks.save", { title: `Small errand ${index}`, due: day() });
  await open(page);
  for (const [text, action] of [["chamber slot", "Reply"], ["sample labels", "Do"], ["spring venue", "Decide"], ["safety note", "Read"]] as const) await expect(need(page, text).getByTestId("line-action")).toHaveText(action);
  const count = page.getByTestId("today-count");
  const before = Number((await count.innerText()).match(/\d+/)?.[0]);
  expect(before).toBeGreaterThanOrEqual(14);

  // The left bar says the same number, and what each line asks for stands in one column.
  await expect(page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: /^Today/ })).toContainText(String(before));
  const asks = await needs(page).getByTestId("line-action").evaluateAll((all) => all.map((one) => Math.round(one.getBoundingClientRect().left)));
  expect(new Set(asks).size, "Do, Decide and Reply start on one line").toBe(1);

  // To-dos are in Your day, late ones first, and not in the letter as well.
  await expect(need(page, "Small errand")).toHaveCount(0);
  const mine = page.getByRole("region", { name: "Your day" });
  await expect(mine.getByRole("listitem").filter({ hasText: "Send the signed lease" })).toContainText("Overdue");
  await expect(mine.getByText("Small errand 9")).toBeHidden();
  await looks(page, "NY-20");
  // A sentence's source number is there to see, and stays with its words as the page scrolls.
  const cited = need(page, "chamber slot").getByTestId("citation");
  await expect(cited).toHaveCSS("opacity", "1");
  const offset = async () => (await cited.boundingBox())!.y - (await need(page, "chamber slot").boundingBox())!.y;
  const was = await offset();
  await page.setViewportSize({ width: 1440, height: 480 });
  await page.locator("[data-page-body]").evaluate((body) => body.scrollBy(0, 160));
  expect(await page.locator("[data-page-body]").evaluate((body) => body.scrollTop)).toBeGreaterThan(0);
  expect(Math.abs((await offset()) - was)).toBeLessThan(1);
  await page.setViewportSize({ width: 1440, height: 900 });
  await mine.getByRole("button", { name: /^\d+ more$/ }).click();
  await settle(page);
  await looks(page, "NY-20-open");
  await expect(mine.getByRole("link", { name: /^\d+ more in Tasks$/ })).toHaveAttribute("href", "/planner");
  // Beside an open chat on a small laptop, the page has about half the window.
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.getByRole("button", { name: /^Ask Posty/ }).click();
  await expect(page.getByTestId("assistant-dock")).toBeVisible();
  await settle(page);
  const main = page.getByRole("main");
  expect(await main.evaluate((node) => node.scrollWidth - node.clientWidth), "nothing cut off beside the chat").toBeLessThanOrEqual(0);
  await shot(page, "NY-20-chat");
  await page.reload();
  await settle(page);
  await page.setViewportSize({ width: 1440, height: 900 });

  // A tick crosses it out and closes its matter; Undo brings both back.
  const labels = need(page, "sample labels");
  const state = async () => (await mattersOf(request)).find((row) => row.title.includes("Sample labels"))?.state ?? "closed";
  await labels.getByRole("checkbox").click();
  await expect(labels).toHaveAttribute("data-mark", "done");
  await expect(count).toContainText(String(before - 1));
  await expect.poll(state).not.toBe("waiting_on_you");
  await shot(page, "NY-20-ticked");
  await said(page).getByRole("button", { name: "Undo" }).first().click();
  await expect(labels).not.toHaveAttribute("data-mark", "done");
  await expect.poll(state).toBe("waiting_on_you");

  // Reply is one click from the mail with its draft started.
  await need(page, "chamber slot").getByTestId("line-action").click();
  await expect(page).toHaveURL(new RegExp(`/mail/.*${mail[0]!.id}`));
  await expect(page.getByRole("textbox", { name: "Message", exact: true })).toBeVisible();
});

test("NY-20 the seal's day is the brief's own, not today's, also over New Year", async ({ page }) => {
  await open(page);
  const seal = page.locator(".wax-seal");
  await expect(seal).toContainText(/\d+:\d\d/);
  const pressed = await seal.textContent();
  const now = new Date();
  await page.clock.setFixedTime(new Date(now.getFullYear() + 1, 0, 1, 0, 20));
  await open(page);
  await expect(seal).toHaveText(pressed!);
  await expect(seal).not.toContainText(String(now.getFullYear()));
  await shot(page, "NY-20-seal");
});

test("NY-21 your day sits beside Posty's: five lines each, one more opens both, done ones last", async ({ page, request }) => {
  // The checks before this one leave to-dos and routines of their own for later today.
  for (const row of (await post(request, "/api/queries/tasks.list", { include_done: true })).tasks as { id: number; due: string | null; started?: string | null; status: string }[]) if (row.due || row.started || row.status === "done") await post(request, "/api/commands/tasks.remove", { id: row.id });
  for (const row of (await post(request, "/api/queries/reminders.list", {})).reminders as { id: number }[]) await post(request, "/api/commands/reminders.remove", { id: row.id });
  for (const row of (await post(request, "/api/queries/routines.list", {})).routines as { id: number }[]) await post(request, "/api/commands/routines.remove", { id: row.id });
  for (const row of (await post(request, "/api/queries/wakeups.list", {})).wakeups as { id: number; status: string }[]) await post(request, `/api/commands/wakeups.${row.status === "failed" ? "seen" : "cancel"}`, { id: row.id });
  for (const row of (await post(request, "/api/queries/schedules.list", {})).schedules as { id: number }[]) await post(request, "/api/commands/schedules.remove", { id: row.id });
  for (let minute = 48; minute < 55; minute += 1) await post(request, "/api/commands/reminders.save", { title: `Call number ${minute}`, when: `${day()}T23:${minute}` });
  for (let minute = 48; minute < 55; minute += 1) await post(request, "/api/commands/schedules.save", { title: `Check number ${minute}`, prompt: "Say hello", every: "day", time: `23:${minute}` });
  await post(request, "/api/commands/tasks.save", { title: "Book the train", due: day() });
  await open(page);
  const booked = page.getByRole("region", { name: "Your day" }).getByRole("listitem").filter({ hasText: "Book the train" });
  await expect(booked).toBeVisible();
  await booked.getByRole("checkbox").click();
  const mine = page.getByRole("region", { name: "Your day" });
  const posty = page.getByRole("region", { name: "Posty's day" });
  for (const [column, name] of [[mine, "Call number"], [posty, "Check number"]] as const) {
    await expect(column.getByText(new RegExp(name)).filter({ visible: true })).toHaveCount(5);
    await expect(column.locator("[data-tone=next]")).toContainText(`${name} 48`);
  }
  // Side by side, and level.
  const [left, right] = [await mine.boundingBox(), await posty.boundingBox()];
  expect(left!.y).toBe(right!.y);
  expect(left!.x + left!.width).toBeLessThanOrEqual(right!.x);
  // Both read the same way: the name first, the time at the end.
  for (const [column, name] of [[mine, "Call number 48"], [posty, "Check number 48"]] as const) await expect(column.locator("[data-tone=next]")).toHaveText(new RegExp(`^${name}\\s*11:48`));
  // A thin line between them, as far from the one as from the other, on a page that uses the window's width.
  const line = (await page.getByTestId("day-divider").boundingBox())!;
  expect(line.width).toBe(1);
  expect(line.x - left!.x - left!.width).toBeGreaterThanOrEqual(24);
  expect(Math.abs((line.x - left!.x - left!.width) - (right!.x - line.x - 1))).toBeLessThan(1);
  expect(right!.x + right!.width - left!.x).toBeGreaterThanOrEqual(900);
  await mine.getByRole("button", { name: /more$/ }).click();
  await expect(posty.getByText("Check number 54")).toBeVisible();
  await expect(mine.getByRole("listitem").last()).toHaveAttribute("data-tone", "past");
  await expect(mine.getByRole("listitem").filter({ hasText: "Book the train" }).getByRole("checkbox")).toBeChecked();
  await settle(page);
  await looks(page, "NY-21");
  await posty.getByRole("button", { name: "Show less" }).click();
  await expect(mine.getByText("Call number 54")).toBeHidden();
  // A to-do opens over the letter.
  await mine.getByText("Call number 50").click();
  await expect(page.getByRole("dialog", { name: "Call number 50" })).toBeVisible();
  await expect(page).toHaveURL(/\/today$/);
});

test("NY-22 small repeats fill a step per tap; two to start with, and any can be added, changed, removed and brought back", async ({ page, request }) => {
  await post(request, "/api/commands/habits.save", { id: 1, name: "Drink water", icon: "water", every_minutes: 60, window_start: "09:00", window_end: "17:00", weekdays: false, remind: false });
  await post(request, "/api/commands/habits.save", { id: 2, name: "Stretch", icon: "stretch", every_minutes: 120, window_start: "10:00", window_end: "17:00", weekdays: false, remind: false });
  await open(page);
  const part = page.getByRole("region", { name: "Through the day" });
  const habit = (name: string) => part.getByTestId("habit").filter({ hasText: name });
  await expect(part.getByTestId("habit")).toHaveCount(2);
  await expect(habit("Drink water")).toContainText("0 of 9");
  await habit("Drink water").click();
  await habit("Drink water").click();
  await expect(habit("Drink water")).toContainText("2 of 9");
  await pick(page, habit("Drink water"), "Take one back");
  await expect(habit("Drink water")).toContainText("1 of 9");
  await pick(page, habit("Drink water"), "Done once");
  await page.reload();
  await expect(habit("Drink water")).toContainText("2 of 9");

  await part.getByRole("button", { name: "Add a repeat" }).click();
  const card = page.getByRole("dialog", { name: "Add a repeat" });
  await expect(card.getByRole("textbox", { name: "Name" })).toBeFocused();
  await expect(card.getByRole("button", { name: "Add", exact: true })).toBeDisabled();
  await card.getByRole("textbox", { name: "Name" }).fill("Walk outside");
  await card.getByRole("combobox", { name: "On" }).click();
  await page.getByRole("option", { name: "Every day" }).click();
  await settle(page);
  await looks(page, "NY-22-card", true);
  await card.getByRole("button", { name: "Add", exact: true }).click();
  await expect(card).toHaveCount(0);
  await expect(habit("Walk outside")).toContainText("0 of 5");

  await pick(page, habit("Walk outside"), "Edit");
  const edit = page.getByRole("dialog", { name: "Edit" });
  await expect(edit.getByRole("textbox", { name: "Name" })).toHaveValue("Walk outside");
  await edit.getByRole("textbox", { name: "Name" }).fill("Short walk");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(habit("Short walk")).toBeVisible();

  await pick(page, habit("Stretch"), "Remove");
  await expect(habit("Stretch")).toHaveCount(0);
  await said(page).getByRole("button", { name: "Undo" }).first().click();
  await expect(habit("Stretch")).toBeVisible();
  await pick(page, habit("Stretch"), "Remove");
  await expect(habit("Stretch")).toHaveCount(0);
  await page.reload();
  await expect(habit("Drink water")).toBeVisible();
  await expect(habit("Stretch")).toHaveCount(0);
  await part.scrollIntoViewIfNeeded();
  await looks(page, "NY-22");
});

test("NY-23 a to-do and its line in the brief close and reopen together, whichever is ticked", async ({ page, request }) => {
  const mail = await judged(request, { subject: "Visa photos" }, { status: "waiting_on_you", importance: "high", next_action: "do", tasks: [{ title: "Bring two photos", due: day(1) }] });
  await runAgent(page, "brief", `use tool update_brief ${JSON.stringify({ lead: `**The visa desk needs two photos** [mail:${mail.id}]` })}`);
  const task = async () => (await taskOf(request, "Bring two photos"))?.status;
  await post(request, "/api/commands/tasks.save", { title: "Pick up the badge", due: null });
  await page.goto("/planner");
  const todo = page.getByTestId("todo").filter({ hasText: "Bring two photos" });
  // A suggestion becomes the person's own once kept.
  if (await todo.getByRole("button", { name: "Keep" }).count()) await todo.getByRole("button", { name: "Keep" }).click();
  const row = ((await post(request, "/api/queries/tasks.list", {})).tasks as { id: number; title: string; due: string | null; thread: number; proposed: boolean }[]).find((one) => one.title === "Bring two photos")!;
  if (row.proposed) await post(request, "/api/commands/tasks.save", { id: row.id, title: row.title, due: row.due, thread: row.thread, proposed: false });

  // The to-do first: its line in the brief is crossed out.
  await post(request, "/api/commands/todos.done", { kind: "task", id: row.id, done: true });
  await open(page);
  // The app may have put the matter's newest facts in the line since the brief was written.
  const line = need(page, /two photos|Visa photos/);
  await expect(line).toHaveAttribute("data-mark", "done");
  await line.getByRole("checkbox").click();
  await expect(line).not.toHaveAttribute("data-mark", "done");
  await expect.poll(task).toBe("todo");

  // Then the line: its to-do closes with it, and Undo opens both.
  await line.getByRole("checkbox").click();
  await expect(line).toHaveAttribute("data-mark", "done");
  await expect.poll(task).toBe("done");
  await shot(page, "NY-23");
  await said(page).getByRole("button", { name: "Undo" }).first().click();
  await expect(line).not.toHaveAttribute("data-mark", "done");
  await expect.poll(task).toBe("todo");
});

test("NY-31 a to-do is dragged to Posty's day to hand it over, and back again with Undo", async ({ page, request }) => {
  const mine = page.getByRole("region", { name: "Your day" });
  const posty = page.getByRole("region", { name: "Posty's day" });
  const line = (column: Locator, text: string) => column.getByRole("listitem").filter({ hasText: text });
  // Posty takes over only a task with its steps set, so one is set up in a chat.
  await page.goto("/agent/sessions/new?view=full");
  await runAgent(page, "posty", `use tool propose_task ${JSON.stringify({ title: "Measure the shelf", done_when: "You said the number is right", due: day(), steps: [{ text: "Confirm the number with you", needs: "ok" }] })}`);
  const task = async () => await taskOf(request, "Measure the shelf") as { id: number; done_by: string; proposed?: boolean } | undefined;
  await expect.poll(async () => Boolean(await task())).toBe(true);
  const start = page.getByRole("button", { name: /^Start/ });
  if (await start.count()) await start.first().click();
  await post(request, "/api/commands/tasks.hand", { id: (await task())!.id, to: "posty" });
  await open(page);
  // Posty's, so it stands in Posty's day and not in the person's.
  await expect(line(posty, "Measure the shelf")).toBeVisible();
  await expect(line(mine, "Measure the shelf")).toHaveCount(0);
  await line(posty, "Measure the shelf").dragTo(mine);
  await expect(line(mine, "Measure the shelf")).toBeVisible();
  await expect.poll(async () => (await task())?.done_by).toBe("me");
  await said(page).getByRole("button", { name: "Undo" }).first().click();
  await expect(line(posty, "Measure the shelf")).toBeVisible();
  await line(posty, "Measure the shelf").dragTo(mine);
  await expect(line(mine, "Measure the shelf")).toBeVisible();
  await shot(page, "NY-31");
  // Without steps, Posty works out what it needs in a chat, as from the menu.
  await post(request, "/api/commands/tasks.save", { title: "Book the chamber", due: day() });
  await line(mine, "Book the chamber").dragTo(posty);
  await expect(page.getByTestId("user-message").last()).toContainText("Please do this task for me.");
});

test("NY-32 the divider stands at the middle of Today, whatever the brief's length", async ({ page, request }) => {
  const off = () => page.evaluate(() => {
    const body = document.querySelector("[data-page-body]")!.getBoundingClientRect();
    return Math.abs(document.querySelector('[data-testid="two-days"] section')!.getBoundingClientRect().top - (body.top + body.height / 2));
  });
  const lines = [];
  for (let index = 1; index <= 9; index += 1) lines.push(`**Crate ${index}** needs a label before it ships [mail:${(await judged(request, { subject: `Crate ${index}` }, { status: "waiting_on_you", importance: "high", next_action: "do" })).id}]`);
  await runAgent(page, "brief", `use tool update_brief ${JSON.stringify({ lead: lines[0], new: lines.slice(1) })}`);
  await open(page);
  expect(await off()).toBeLessThan(2);
  // An opened brief scrolls inside its half.
  const more = needs(page).getByRole("button", { name: /more/ });
  if (await more.count()) { await more.click(); await settle(page); }
  expect(await off()).toBeLessThan(2);
  // With more than fits, it says so, and the button brings the rest up.
  await page.setViewportSize({ width: 1280, height: 720 });
  await settle(page);
  const below = page.getByRole("button", { name: "More below" });
  const opened = needs(page).getByRole("button", { name: /more/ });
  if (await opened.count()) await opened.click();
  await expect(below).toBeVisible();
  await shot(page, "NY-32-small");
  for (let turn = 0; turn < 8 && (await below.count()); turn += 1) { await below.click(); await page.waitForTimeout(500); }
  await expect(below).toHaveCount(0);
  expect(await off()).toBeLessThan(2);
  // On a phone the page scrolls as a whole.
  await page.setViewportSize({ width: 390, height: 844 });
  await settle(page);
  expect(await page.getByTestId("today-first-half").evaluate((box) => getComputedStyle(box).overflowY)).toBe("visible");
  await expect(page.getByRole("button", { name: "More below" })).toHaveCount(0);
  await shot(page, "NY-32-phone");
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(page.getByText("A newer brief is not available yet")).toHaveCount(0);
  await page.setViewportSize({ width: 1366, height: 768 });
  await settle(page);
  expect(await off()).toBeLessThan(2);
  await shot(page, "NY-32");
});
