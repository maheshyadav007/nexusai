import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { ask, connectMatrix, finished, judged, matrixSay, matrixUser, openCoreHome, post, runAgent, setPreset, settle, shot, signIn, threadRow } from "../mailbox";

// Section 9 of docs/CORE_FEATURES.md: Needs you. Emails are judged, and the brief is written, by the
// made-up model, which says what each check tells it to.

const day = (ahead: number) => new Date(Date.now() + ahead * 86_400_000 - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
const brief = (page: Page, input: Record<string, unknown>) => runAgent(page, "brief", `use tool update_brief ${JSON.stringify(input)}`);
const waiting = async (page: Page) => {
  await page.getByTestId("waiting-inbox").click();
  return page.getByRole("dialog", { name: "Approvals" });
};
const matters = async (request: APIRequestContext) => (await post(request, "/api/queries/matters.brief")).needs_you as { id: number; title: string }[];

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test("NY-1 Today shows a greeting, the morning brief and the Needs you list", async ({ page, request }) => {
  const mail = await judged(request, { subject: "Badge renewal" }, { status: "waiting_on_you", importance: "high" });
  await brief(page, { lead: `Renew your badge today, Sara is waiting [mail:${mail.id}]` });
  await page.goto("/today");
  await expect(page.getByRole("heading", { name: /^Good (morning|afternoon|evening)/ })).toBeVisible();
  await expect(page.getByTestId("today-prep")).toContainText("Renew your badge today");
  await shot(page, "NY-1");
  await expect(page.getByRole("region", { name: "Needs you" })).toContainText("Renew your badge today");
});

test("NY-3 each item shows what, from whom, due when, and why", async ({ page, request }) => {
  const subject = "Lease papers";
  await judged(request, { subject }, { status: "waiting_on_you", reason: "Sara asks you to sign the lease.", tasks: [{ title: "Sign the lease", due: day(2) }] });
  await page.goto("/matters");
  await settle(page);
  const item = page.getByTestId("matter-list-item").filter({ hasText: subject });
  await expect(item).toBeVisible();
  await item.click();
  const matter = page.getByRole("main");
  await expect(matter).toContainText("Sign the lease");
  await expect(matter).toContainText("Sara Kim");
  await shot(page, "NY-3");
  await expect(matter).toContainText(/Due \w+ \d+/);
  test.fail(true, "Opened, an item says what, from whom and when, but not why; in the list it says only what and that it waits on you.");
  await expect(matter).toContainText("Sara asks you to sign the lease.", { timeout: 3000 });
  await expect(item).toContainText("Sara Kim", { timeout: 3000 });
});

test("NY-5 done or replied items leave the list by themselves", async ({ page, request }) => {
  const subject = "Can you confirm the venue";
  const mail = await judged(request, { subject, message_id: "<venue@partner.example>" }, { status: "waiting_on_you", next_action: "reply" });
  expect(mail.reply_owed).toBe(true);
  expect((await matters(request)).map((row) => row.title)).toContain(subject);
  await page.goto(`/mail/all/${mail.id}`);
  await page.getByRole("button", { name: "Reply", exact: true }).click();
  await page.getByRole("textbox", { name: "Message" }).fill('Confirmed. TRIAGE {"status": "waiting_on_others", "next_action": "none"}');
  await page.getByRole("button", { name: /^Send/ }).first().click();
  await expect.poll(async () => (await threadRow(request, mail.id)).reply_owed, { timeout: 40_000 }).toBe(false);
  await expect.poll(async () => (await matters(request)).map((row) => row.title), { timeout: 30_000 }).not.toContain(subject);

  const done = "Return the projector";
  await post(request, "/api/commands/tasks.save", { title: done });
  await page.goto("/planner");
  await page.getByRole("checkbox", { name: done }).click();
  await expect(todo(page, done)).toHaveCount(0);
});

test("NY-6 Posty's suggestions are in the list with Accept and Decline", async ({ page, request }) => {
  for (const title of ["Order the cake", "Book the hall"]) await post(request, "/api/commands/tasks.save", { title, due: day(3), proposed: true });
  await page.goto("/today");
  const list = await waiting(page);
  const row = (title: string) => list.getByTestId("proposal").filter({ hasText: title });
  // More than a few are folded behind Review, and then many tasks behind one of their own.
  await expect(async () => {
    if (!(await row("Order the cake").isVisible())) await list.getByRole("button", { name: "Review" }).last().click({ timeout: 1000 });
    await expect(row("Order the cake")).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });
  await expect(row("Order the cake")).toContainText("Suggested task, ");
  await shot(page, "NY-6");
  await row("Order the cake").getByRole("button", { name: "Accept" }).click();
  await expect(row("Order the cake")).toHaveCount(0);
  await row("Book the hall").getByRole("button", { name: "Decline" }).click();
  await expect(row("Book the hall")).toHaveCount(0);
  // A repeating one is kept with the days and hours it was suggested with.
  const hourly = { title: "Look at the build", every_minutes: 60, days: [0, 1, 2, 3, 4], window_start: "10:00", window_end: "18:00" };
  await post(request, "/api/commands/reminders.save", { ...hourly, when: `${day(3)}T10:00`, repeat: "interval", proposed: true });
  await expect(async () => {
    if (!(await row(hourly.title).isVisible())) await list.getByRole("button", { name: "Review" }).last().click({ timeout: 1000 });
    await expect(row(hourly.title)).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });
  await row(hourly.title).getByRole("button", { name: "Accept" }).click();
  await expect(row(hourly.title)).toHaveCount(0);
  expect(await listed(request, hourly.title)).toMatchObject({ ...hourly, proposed: false });
  const { tasks } = await post(request, "/api/queries/tasks.list");
  expect((tasks as { title: string; proposed: boolean }[]).filter((task) => ["Order the cake", "Book the hall"].includes(task.title))).toMatchObject([{ title: "Order the cake", proposed: false }]);
});

const todo = (page: Page, title: string) => page.getByTestId("todo").filter({ hasText: title });
const line = (page: Page) => page.getByTestId("add-todo").getByRole("textbox", { name: "What needs doing?" });
const view = (page: Page, name: string | RegExp) => page.getByRole("radio", { name }).click();
const option = async (page: Page, name: string) => {
  await page.getByRole("button", { name: "Options" }).click();
  await page.getByRole("menuitemcheckbox", { name }).click();
  // The menu stays for another choice.
  await page.keyboard.press("Escape");
};
/** Checks before this one finish to-dos too, so today's can be past the first few. */
const allOfToday = async (page: Page) => {
  const more = page.getByRole("region", { name: "Today" }).getByRole("button", { name: /^\d+ more$/ });
  await settle(page);
  if (await more.count()) await more.click();
};
const listed = async (request: APIRequestContext, title: string) => {
  const [tasks, reminders] = [await post(request, "/api/queries/tasks.list"), await post(request, "/api/queries/reminders.list")];
  return ([...tasks.tasks, ...reminders.reminders] as Record<string, unknown>[]).find((row) => row.title === title);
};

test("NY-7 add a to-do by typing one line, kept as typed, with an optional day in one click", async ({ page, request }) => {
  await page.goto("/planner");
  await line(page).fill("Water the plants at 5pm tomorrow");
  await page.keyboard.press("Enter");
  // The words are never read for a time, and the line is ready for the next one.
  await expect(todo(page, "Water the plants at 5pm tomorrow")).toBeVisible();
  expect(await listed(request, "Water the plants at 5pm tomorrow")).toMatchObject({ due: null });
  await expect(line(page)).toBeFocused();
  await page.keyboard.type("Pay the gas bill");
  await page.getByTestId("add-todo").getByRole("button", { name: "When" }).click();
  await page.getByRole("dialog", { name: "When" }).getByRole("button", { name: "Tomorrow" }).click();
  // The day it will land on shows it before it's added.
  await expect(page.getByRole("list", { name: "Two weeks" }).getByRole("button", { name: "New task" })).toBeVisible();
  await page.keyboard.press("Escape");
  await shot(page, "NY-7");
  await page.getByTestId("add-todo").getByRole("button", { name: "Add", exact: true }).click();
  await expect(todo(page, "Pay the gas bill")).toBeVisible();
  expect(await listed(request, "Pay the gas bill")).toMatchObject({ due: day(1) });
});

test("NY-8 the brief's lines open their item, and the brief and the list never disagree", async ({ page, request }) => {
  const [first, second] = [await judged(request, { subject: "Audit answers" }, { status: "waiting_on_you" }), await judged(request, { subject: "Travel form" }, { status: "waiting_on_you" })];
  await brief(page, { lead: `Send the audit answers [mail:${first.id}]`, new: [`Fill in the travel form [mail:${second.id}]`] });
  await page.goto("/today");
  const line = page.getByTestId("brief-line").filter({ hasText: "travel form" });
  // It opens its matter once that has loaded, and points so.
  await expect(line).toHaveCSS("cursor", "pointer");
  await line.click({ position: { x: 60, y: 12 } });
  await expect(page).toHaveURL(/\/matters\?matter=\d+/);
  await expect(page.getByTestId("matter-header")).toContainText("Travel form");
  const id = Number(new URL(page.url()).searchParams.get("matter"));
  await page.getByTestId("decision-bar").getByTestId("matter-done").click();
  await expect.poll(async () => (await matters(request)).map((row) => row.id)).not.toContain(id);
  await page.goto("/today");
  await expect(line).toHaveAttribute("data-mark", "done");
  await expect(page.getByTestId("brief-line").filter({ hasText: "audit answers" })).not.toHaveAttribute("data-mark", "done");
  await shot(page, "NY-8");
});

test("NY-20 every line of the brief has its circle, with a matter or without, and Undo puts it back", async ({ page, request }) => {
  const mail = await judged(request, { subject: "New sign-in" }, { status: "waiting_on_you" });
  // It only informs, so its matter has nothing open.
  await post(request, "/api/commands/thread.setStatus", { id: mail.id, status: "fyi" });
  await brief(page, { lead: "Check your accounts before anything else", new: [`Verify the sign-in from Pune [mail:${mail.id}]`] });
  await page.goto("/today");
  for (const words of ["Check your accounts", "Verify the sign-in"]) {
    const line = page.getByTestId("brief-line").filter({ hasText: words });
    await line.getByRole("checkbox").click();
    await expect(line).toHaveAttribute("data-mark", "done");
    await page.getByRole("button", { name: "Undo" }).first().click();
    await expect(line).not.toHaveAttribute("data-mark", "done");
    await expect(line.getByRole("checkbox")).not.toBeChecked();
  }
  await shot(page, "NY-20-circles");
});

test("NY-9 a due item reminds the person once, at its time", async ({ page, request }) => {
  test.setTimeout(150_000);
  const title = "Join the stand-up";
  const at = new Date(Date.now() + 60_000 - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  await post(request, "/api/commands/reminders.save", { title, when: at });
  const told = async () => ((await post(request, "/api/queries/notifications.list")).items as { title: string; body?: string }[]).filter((item) => `${item.title} ${item.body ?? ""}`.includes(title)).length;
  expect(await told(), "not before its time").toBe(0);
  await expect.poll(told, { timeout: 90_000 }).toBe(1);
  await page.goto("/today");
  await page.reload();
  await page.waitForTimeout(20_000);
  expect(await told(), "only once").toBe(1);
});

// To-dos from a room and from mail (NY-11 to NY-14): someone names the person, and the made-up model suggests.
const names = { "mahesh.yadav": "Mahesh Yadav", "ana.kim": "Ana Kim" };
type Item = { id: number; title: string; proposed?: boolean; asked_by: string | null };
const planner = async (request: APIRequestContext, kind: "tasks" | "reminders") => (await post(request, `/api/queries/${kind}.list`))[kind] as Item[];
/** A room where Ana asks for one thing. A room each: the made-up model acts on the first ask it reads. */
const askIn = async (request: APIRequestContext, name: string, words: string, tool: string, args: { title: string } & Record<string, unknown>) => {
  const room = `!${name.toLowerCase().replaceAll(" ", "-")}-${Date.now()}:nexus.local`;
  await matrixSay(request, room, "mahesh.yadav", { name }, { type: "m.room.name", state_key: "" });
  for (const [who, displayname] of Object.entries(names)) await matrixSay(request, room, "mahesh.yadav", { membership: "join", displayname }, { type: "m.room.member", state_key: matrixUser(who) });
  await matrixSay(request, room, "ana.kim", "Hello.");
  let id = 0;
  await expect.poll(async () => (id = ((await post(request, "/api/queries/messages.rooms", { active: 200 })).rooms as { id: number; source_room_id: string }[]).find((row) => row.source_room_id === room)?.id ?? 0), { timeout: 15_000 }).toBeGreaterThan(0);
  await post(request, "/api/commands/messages.room.set", { id, posty: { on_posty: true, on_me: true, direct_mode: "auto", behalf_mode: "plan" } });
  await matrixSay(request, room, "ana.kim", { msgtype: "m.text", body: `Mahesh, ${words} use tool ${tool} ${JSON.stringify(args)}`, "m.mentions": { user_ids: [matrixUser("mahesh.yadav")] } });
  await expect.poll(async () => [...(await planner(request, "tasks")), ...(await planner(request, "reminders"))].some((item) => item.title === args.title), { timeout: 20_000 }).toBe(true);
  return room;
};
let asked: Promise<void> | undefined;
/** Ana asks for a task, long before that room's newest message, and for a reminder. Made once. */
const askInRoom = (request: APIRequestContext) => (asked ??= (async () => {
  await connectMatrix(request);
  const bench = await askIn(request, "Test bench", "the bench report please.", "propose_task", { title: "Share the bench report", due: day(3) });
  await askIn(request, "Lab desk", "call the lab.", "propose_reminder", { title: "Call the lab", when: `${day(3)}T09:00` });
  for (let line = 0; line < 30; line += 1) await matrixSay(request, bench, "ana.kim", `Bench note ${line}`);
})());
test("NY-11 a to-do says who asked, where and by when, and who asked can be corrected", async ({ page, request }) => {
  await askInRoom(request);
  await judged(request, { subject: "Badge photos", sender: "Sara Kim/Principal Engineer/Modem Protocol Group/Partner Research Bangalore <skim@partner.example>" }, { status: "waiting_on_you", tasks: [{ title: "Send a badge photo", due: day(4) }] });
  await page.goto("/planner");
  // What's suggested has a page of its own, so it never buries the person's list.
  await expect(todo(page, "Share the bench report")).toHaveCount(0);
  await view(page, /^Suggested \d+$/);
  await expect(page.getByRole("region", { name: "Later" })).toContainText("Share the bench report");
  const weekday = (ahead: number) => new Date(`${day(ahead)}T12:00`).toLocaleDateString("en-US", { weekday: "short" });
  for (const words of ["Ana Kim in Test bench", weekday(3)]) await expect(todo(page, "Share the bench report")).toContainText(words);
  for (const words of ["Sara Kim", weekday(4)]) await expect(todo(page, "Send a badge photo")).toContainText(words);
  // Keeping it takes it out of Suggested.
  await todo(page, "Share the bench report").getByRole("button", { name: /^Keep/ }).click();
  await expect(todo(page, "Share the bench report")).toHaveCount(0);
  await view(page, "Day");
  // Opened, it shows what was asked, in Ana's own words.
  await todo(page, "Share the bench report").getByText("Share the bench report").click();
  const open = page.getByRole("dialog", { name: "Share the bench report" });
  await expect(open).toContainText("Mahesh, the bench report please.");
  await open.getByRole("button", { name: /^Asked by/ }).click();
  await page.getByRole("dialog", { name: "Person or room" }).getByRole("textbox").fill("Jin Park");
  await page.keyboard.press("Enter");
  await expect(open).toContainText("Jin Park in Test bench");
  await page.keyboard.press("Escape");
  await expect(open).toHaveCount(0);
  await expect(todo(page, "Share the bench report")).toContainText("Jin Park in Test bench");
  await expect.poll(async () => (await listed(request, "Share the bench report"))?.asked_by).toBe("Jin Park");
  await shot(page, "NY-11");
});

test("NY-12 pin a room or a person, and see only theirs under Pinned, until unpinned", async ({ page, request }) => {
  await askInRoom(request);
  const room = Number((await listed(request, "Share the bench report"))!.room);
  await post(request, "/api/commands/todos.save", { title: "Check the bench cables", room, due: day(0) });
  await post(request, "/api/commands/todos.save", { title: "Lend Omar the drill", asked_by: "Omar Haddad" });
  await post(request, "/api/commands/todos.save", { title: "Sweep the porch" });
  await page.goto("/planner");
  await expect(todo(page, "Sweep the porch")).toBeVisible();
  // With nothing pinned there's nothing to switch to.
  await expect(page.getByRole("radio", { name: "Pinned" })).toHaveCount(0);
  await todo(page, "Check the bench cables").click({ button: "right", position: { x: 120, y: 12 } });
  await page.getByRole("menuitem", { name: "Pin Test bench" }).click();
  await todo(page, "Lend Omar the drill").click({ button: "right", position: { x: 120, y: 12 } });
  await page.getByRole("menuitem", { name: "Pin Omar Haddad" }).click();
  await page.getByRole("radio", { name: "Pinned" }).click();
  await expect(page.getByRole("region", { name: "Test bench" })).toContainText("Check the bench cables");
  await expect(page.getByRole("region", { name: "Omar Haddad" })).toContainText("Lend Omar the drill");
  await expect(todo(page, "Sweep the porch")).toHaveCount(0);
  await shot(page, "NY-12");
  // It opens on the view used last.
  await page.reload();
  await expect(page.getByRole("radio", { name: "Pinned" })).toBeChecked();
  // Pinned stays when nothing is left, and only the person unpins it.
  await todo(page, "Lend Omar the drill").getByRole("checkbox").click();
  await expect(page.getByTestId("pinned-quiet")).toContainText("Omar Haddad");
  await page.getByTestId("pinned-quiet").getByRole("button", { name: "Omar Haddad" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Unpin Omar Haddad" }).click();
  await expect(page.getByTestId("pinned-quiet")).toHaveCount(0);
  await page.getByRole("heading", { name: "Test bench" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Unpin Test bench" }).click();
  await expect(todo(page, "Sweep the porch")).toBeVisible();
});

test("NY-13 a to-do opens its room at the message that asked, and at what Posty prepared", async ({ page, request }) => {
  await askInRoom(request);
  await page.goto("/planner");
  await todo(page, "Share the bench report").getByRole("button", { name: /in Test bench$/ }).click();
  const message = page.getByTestId("room-message").filter({ hasText: "the bench report please" });
  await expect(message).toHaveAttribute("aria-current", "true", { timeout: 20_000 });
  // It stays there once everything has drawn, not at the room's end.
  await page.waitForTimeout(2000);
  await expect(message).toBeInViewport();
  await expect(page.getByTestId("room-message").last()).not.toBeInViewport();
  await shot(page, "NY-13");
  await page.goto("/planner");
  await todo(page, "Share the bench report").getByText("Share the bench report").click();
  await page.getByRole("button", { name: /'s notes$/ }).click();
  await page.waitForURL(/turn=\d+/);
  const turn = new URL(page.url()).searchParams.get("turn");
  await expect(page.locator(`[data-turn="${turn}"]`)).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2000);
  await expect(page.locator(`[data-turn="${turn}"]`)).toBeInViewport();
});

test("NY-14 a to-do with a time says who asked and where too, and its room can be changed", async ({ page, request }) => {
  await askInRoom(request);
  await page.goto("/planner");
  await view(page, /^Suggested \d+$/);
  await expect(todo(page, "Call the lab")).toContainText("Ana Kim in Lab desk");
  await expect(todo(page, "Call the lab")).toContainText(/9:00\sAM/);
  await todo(page, "Call the lab").getByText("Call the lab").click();
  const open = page.getByRole("dialog", { name: "Call the lab" });
  await open.getByRole("button", { name: /^Asked by/ }).click();
  const picker = page.getByRole("dialog", { name: "Person or room" });
  await picker.getByRole("textbox").fill("bench");
  await picker.getByRole("button", { name: "Test bench" }).click();
  await expect(open).toContainText("Ana Kim in Test bench");
  await expect.poll(async () => (await listed(request, "Call the lab"))?.room_name).toBe("Test bench");
  await shot(page, "NY-14");
});

test("NY-15 one page has late, today, later and undated to-dos, and dropping one on a day moves it", async ({ page, request }) => {
  const make = (title: string, more: Record<string, unknown>) => post(request, "/api/commands/todos.save", { title, ...more });
  await make("Renew the parking pass", { due: day(-2) });
  await make("Print the badges", { due: day(0) });
  await make("Order new chairs", { due: day(5) });
  await make("Think about the offsite", {});
  await page.goto("/planner");
  const today = page.getByRole("region", { name: "Today" });
  // What's past its day is apart, above Today.
  const overdue = page.getByRole("region", { name: "Overdue" });
  await expect(overdue).toContainText("Renew the parking pass");
  await expect(today).not.toContainText("Renew the parking pass");
  expect((await overdue.boundingBox())!.y).toBeLessThan((await today.boundingBox())!.y);
  await expect(today).toContainText("Print the badges");
  await expect(page.getByRole("region", { name: "Later" })).toContainText("Order new chairs");
  await expect(page.getByRole("region", { name: "No date" })).toContainText("Think about the offsite");
  await shot(page, "NY-15");
  // A day says only its name; pointing at it says the date too.
  const tomorrow = page.getByRole("list", { name: "Two weeks" }).locator(`[data-day="${day(1)}"]`);
  const date = new Date(`${day(1)}T12:00`);
  const name = tomorrow.getByText(new RegExp(`^${date.toLocaleDateString("en-US", { weekday: "short" })}$`));
  await name.hover();
  await expect(page.getByRole("tooltip")).toContainText(String(date.getDate()));
  await todo(page, "Print the badges").dragTo(tomorrow, { sourcePosition: { x: 120, y: 12 } });
  await expect(page.getByRole("region", { name: "Later" })).toContainText("Print the badges");
  await expect.poll(async () => (await listed(request, "Print the badges"))?.due).toBe(day(1));
  await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).last().click();
  await expect(today).toContainText("Print the badges");
  // The old addresses still open it.
  for (const old of ["/planner/tasks", "/planner/reminders"]) {
    await page.goto(old);
    await expect(page).toHaveURL(/\/planner$/);
  }
});

test("NY-16 a time, a repeat and an earlier reminder are set by clicking, or with only the keyboard", async ({ page, request }) => {
  await page.goto("/planner");
  await line(page).fill("Send the weekly numbers");
  const add = page.getByTestId("add-todo");
  await add.getByRole("button", { name: "When" }).click();
  const when = page.getByRole("dialog", { name: "When" });
  await when.getByRole("button", { name: "Next week" }).click();
  // The app's own list of times, kept inside the window, by mouse and by keys, or typed any way.
  const time = when.getByRole("combobox", { name: "Time" });
  const hours = page.getByRole("listbox", { name: "Hours of the day" });
  await expect(time).toHaveAttribute("placeholder", "No time");
  await time.click();
  await expect(time, "an open, empty field says it takes any time").toHaveAttribute("placeholder", "Type any time");
  await expect(hours.getByRole("option", { name: "9:00 AM", exact: true }), "opens around the working day").toBeInViewport();
  await shot(page, "NY-16-time");
  const [box, height] = [(await hours.boundingBox())!, page.viewportSize()!.height];
  expect(box.y).toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(height);
  await hours.getByRole("option", { name: "9:30 AM", exact: true }).click();
  await expect(time).toHaveValue(/^9:30\sAM$/);
  await time.press("ArrowDown");
  await time.press("ArrowDown");
  await time.press("Enter");
  await expect(time).toHaveValue(/^10:00\sAM$/);
  await time.fill("3pm");
  await time.press("Escape");
  await expect(when, "Escape closes the list, not the picker").toBeVisible();
  await expect(time).toHaveValue(/^10:00\sAM$/);
  await time.fill("1120");
  await time.press("Enter");
  await expect(time).toHaveValue(/^11:20\sAM$/);
  await time.fill("12:35");
  await time.press("Enter");
  await expect(time).toHaveValue(/^12:35\sPM$/);
  await time.fill("17:00");
  await time.press("Enter");
  const pick = async (field: string, option: string) => {
    await when.getByRole("combobox", { name: field }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  };
  await pick("Repeat", "Every week");
  await pick("Remind", "1 hour before");
  await shot(page, "NY-16");
  await page.keyboard.press("Escape");
  await expect(add).toContainText("Every week");
  await expect(add).toContainText("1 hour before");
  await add.getByRole("button", { name: "Note" }).click();
  await add.getByRole("textbox", { name: "Note" }).fill("From the shared sheet.");
  await add.getByRole("button", { name: "Add", exact: true }).click();
  await expect(todo(page, "Send the weekly numbers")).toBeVisible();
  expect(await listed(request, "Send the weekly numbers")).toMatchObject({ repeat: "week", early_minutes: 60, notes: "From the shared sheet." });
  expect(String((await listed(request, "Send the weekly numbers"))!.when)).toContain("T17:00");

  // From the keyboard alone: type, Tab past Add to When, pick Tomorrow, back out, Enter.
  await line(page).focus();
  await page.keyboard.type("Book the train");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(when).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(when.getByRole("button", { name: "Today", exact: true })).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  await expect(add.getByRole("button", { name: "Tomorrow" })).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await expect(todo(page, "Book the train")).toBeVisible();
  expect(await listed(request, "Book the train")).toMatchObject({ due: day(1) });
});

test("NY-17 right-click has everything a to-do can do, and each can be undone", async ({ page, request }) => {
  await post(request, "/api/commands/todos.save", { title: "Return the library book", due: day(0), notes: "Second floor" });
  await page.goto("/planner");
  const book = todo(page, "Return the library book");
  const menu = async (...path: string[]) => {
    await book.click({ button: "right", position: { x: 120, y: 12 } });
    for (const name of path) await page.getByRole("menuitem", { name, exact: true }).click();
  };
  const undo = () => page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).last().click();
  await menu("Move to", "Tomorrow");
  await expect.poll(async () => (await listed(request, "Return the library book"))?.due).toBe(day(1));
  await undo();
  await expect.poll(async () => (await listed(request, "Return the library book"))?.due).toBe(day(0));
  await expect(page.getByRole("region", { name: "Today" })).toContainText("Return the library book");
  await menu("Remove");
  await expect(book).toHaveCount(0);
  await undo();
  await expect(book).toBeVisible();
  expect(await listed(request, "Return the library book")).toMatchObject({ due: day(0), notes: "Second floor" });
  await menu("Done");
  await expect(book).toHaveCount(0);
  // Finished ones show in the same list, crossed out, once asked for.
  await option(page, "Show completed");
  await allOfToday(page);
  await expect(book.getByRole("checkbox")).toBeChecked();
  await book.getByRole("checkbox").click();
  await expect(page.getByRole("region", { name: "Today" }).getByTestId("todo").filter({ hasText: "Return the library book" }).getByRole("checkbox")).not.toBeChecked();
});

test("NY-18 a reminder that has gone off stays until it's ticked, and a repeating one moves on", async ({ page, request }) => {
  const past = `${day(-1)}T08:00`;
  await post(request, "/api/commands/reminders.save", { title: "Take the medicine", when: past });
  await post(request, "/api/commands/reminders.save", { title: "Back up the laptop", when: past, repeat: "day" });
  await page.goto("/planner");
  await expect(page.getByRole("region", { name: "Overdue" })).toContainText("Take the medicine");
  await todo(page, "Take the medicine").getByRole("checkbox").click();
  await expect(todo(page, "Take the medicine")).toHaveCount(0);
  await todo(page, "Back up the laptop").getByRole("checkbox").click();
  // Its next time is still ahead.
  await expect.poll(async () => String((await listed(request, "Back up the laptop"))?.when) > `${day(0)}T00:00`).toBe(true);
  await shot(page, "NY-18");
});

test("NY-19 Posty sets every part of a to-do, and pins a room or a person when asked", async ({ page, request }) => {
  await setPreset(request, "auto");
  await page.goto("/planner");
  await ask(page, `use tool create_reminders ${JSON.stringify({ reminders: [{ title: "Call the printer shop", when: `${day(2)}T15:00`, remind_before_minutes: 60, repeat: "week", asked_by: "Jin Park", notes: "Ask about A3." }] })}`);
  await expect.poll(async () => listed(request, "Call the printer shop"), { timeout: 20_000 }).toMatchObject({ early_minutes: 60, repeat: "week", asked_by: "Jin Park", notes: "Ask about A3." });
  await finished(page);
  await ask(page, `use tool pin_todos ${JSON.stringify({ name: "Jin Park", pinned: true })}`);
  await finished(page);
  await page.goto("/planner");
  await page.getByRole("radio", { name: "Pinned" }).click();
  await expect(page.getByRole("region", { name: "Jin Park" })).toContainText("Call the printer shop");
  await shot(page, "NY-19");
});

test("NY-24 Suggested is a page of its own: past dates fold away, the same ask is one line, and Keep or Dismiss clears it", async ({ page, request }) => {
  const offer = (title: string, due: string | null, asked_by = "Pepperfry") => post(request, "/api/commands/tasks.save", { title, due, proposed: true, asked_by });
  await offer("Confirm the sofa slot", day(2));
  await offer("Give the driver the code", null);
  await offer("Give the driver the code", null);
  await offer("Pack the old return", day(-9));
  await page.goto("/planner");
  await view(page, "Day");
  await expect(todo(page, "Confirm the sofa slot")).toHaveCount(0);
  await view(page, /^Suggested \d+$/);
  await expect(page.getByRole("region", { name: "Later" })).toContainText("Confirm the sofa slot");
  await expect(todo(page, "Give the driver the code")).toHaveCount(1);
  const past = page.getByRole("region", { name: "Past dates" });
  await expect(past).not.toContainText("Pack the old return");
  await past.getByRole("button", { name: /^Past dates/ }).click();
  await expect(past).toContainText("Pack the old return");
  await shot(page, "NY-24");
  await todo(page, "Give the driver the code").getByRole("button", { name: /^Keep/ }).click();
  await expect(todo(page, "Give the driver the code")).toHaveCount(0);
  const { tasks } = await post(request, "/api/queries/tasks.list", { include_done: true });
  expect((tasks as { title: string; proposed: boolean }[]).filter((task) => task.title === "Give the driver the code" && task.proposed)).toHaveLength(0);
  await view(page, "Day");
  await expect(todo(page, "Give the driver the code")).toHaveCount(1);
});

test("NY-25 finished to-dos show crossed out when asked for, and sections and the week fold and stay as left", async ({ page, request }) => {
  await post(request, "/api/commands/todos.save", { title: "Water the ficus", due: day(0) });
  await post(request, "/api/commands/todos.save", { title: "Clean the attic" });
  await page.goto("/planner");
  await todo(page, "Water the ficus").getByRole("checkbox").click();
  await expect(todo(page, "Water the ficus")).toHaveCount(0);
  await option(page, "Show completed");
  await allOfToday(page);
  await expect(page.getByRole("region", { name: "Today" })).toContainText("Water the ficus");
  await expect(todo(page, "Water the ficus").getByRole("checkbox")).toBeChecked();
  await shot(page, "NY-25");
  // Every section's arrow is in one place and always there, whatever the name's length.
  const arrows = await page.getByRole("region").getByRole("button", { expanded: true }).locator("svg").evaluateAll((all) => all.map((one) => one.getBoundingClientRect().left));
  expect(arrows.length).toBeGreaterThan(1);
  expect(new Set(arrows).size, `arrows at ${arrows}`).toBe(1);
  const undated = page.getByRole("region", { name: "No date" });
  await undated.getByRole("button", { name: /^No date/ }).click();
  await expect(undated).not.toContainText("Clean the attic");
  await option(page, "Show week");
  await expect(page.getByRole("list", { name: "Two weeks" })).toHaveCount(0);
  await page.reload();
  await allOfToday(page);
  await expect(todo(page, "Water the ficus")).toBeVisible();
  await expect(undated.getByRole("button", { name: /^No date \d+/ })).toBeVisible();
  await expect(undated).not.toContainText("Clean the attic");
  await expect(page.getByRole("list", { name: "Two weeks" })).toHaveCount(0);
});

test("NY-26 a to-do opens over the page, closes with its button, Escape or a click beside it, and one row at most is lit", async ({ page, request }) => {
  await post(request, "/api/commands/todos.save", { title: "Oil the hinge", due: day(0) });
  await post(request, "/api/commands/todos.save", { title: "Sharpen the shears", due: day(0) });
  await page.goto("/planner");
  const dialog = page.getByRole("dialog", { name: "Oil the hinge" });
  const top = async () => (await todo(page, "Sharpen the shears").boundingBox())?.y;
  await expect(todo(page, "Sharpen the shears")).toBeVisible();
  await settle(page);
  const before = await top();
  for (const close of [() => page.getByRole("button", { name: "Close" }).click(), () => page.keyboard.press("Escape"), () => page.mouse.click(20, 880)]) {
    await todo(page, "Oil the hinge").getByText("Oil the hinge").click();
    await expect(dialog).toBeVisible();
    expect(await top(), "the list stays where it was").toBe(before);
    await close();
    await expect(dialog).toHaveCount(0);
  }
  await todo(page, "Sharpen the shears").hover();
  await page.waitForTimeout(300);
  const lit = await page.getByTestId("todo").evaluateAll((rows) => rows.filter((row) => !["rgba(0, 0, 0, 0)", "transparent"].includes(getComputedStyle(row).backgroundColor)).length);
  expect(lit, "rows lit").toBeLessThanOrEqual(1);
  await todo(page, "Oil the hinge").getByText("Oil the hinge").click();
  await dialog.getByRole("textbox", { name: "Title" }).fill("Oil the gate hinge");
  await page.keyboard.press("Enter");
  await expect(todo(page, "Oil the gate hinge")).toBeVisible();
  await shot(page, "NY-26");
});
