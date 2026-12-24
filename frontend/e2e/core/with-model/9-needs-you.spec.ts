import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { connectMatrix, judged, matrixSay, matrixUser, openCoreHome, post, runAgent, settle, shot, signIn, threadRow } from "../mailbox";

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
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/^Good (morning|afternoon|evening)/);
  await expect(page.getByTestId("today-prep")).toContainText("Renew your badge today");
  await shot(page, "NY-1");
  test.fail(true, "The greeting and the brief are there; the Needs you list isn't on Today. It's split between Approvals in the top bar and Matters.");
  await expect(page.getByRole("region", { name: /Needs you|For your decision/ })).toBeVisible({ timeout: 3000 });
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
  await page.goto("/planner/tasks");
  await page.getByRole("checkbox", { name: done }).click();
  await expect(page.getByTestId("task").filter({ hasText: done })).toHaveCount(0);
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
  await expect(row("Order the cake")).toContainText("Suggested task, due");
  await shot(page, "NY-6");
  await row("Order the cake").getByRole("button", { name: "Accept" }).click();
  await expect(row("Order the cake")).toHaveCount(0);
  await row("Book the hall").getByRole("button", { name: "Decline" }).click();
  await expect(row("Book the hall")).toHaveCount(0);
  const { tasks } = await post(request, "/api/queries/tasks.list");
  expect((tasks as { title: string; proposed: boolean }[]).filter((task) => ["Order the cake", "Book the hall"].includes(task.title))).toMatchObject([{ title: "Order the cake", proposed: false }]);
});

test("NY-7 add a to-do by typing one line, with an optional date", async ({ page }) => {
  await page.goto("/planner/tasks");
  const bar = page.getByTestId("add-bar");
  await bar.getByRole("textbox", { name: "New task" }).fill("Water the plants");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("task").filter({ hasText: "Water the plants" })).toBeVisible();
  await bar.getByRole("textbox", { name: "New task" }).fill("Pay the gas bill");
  await bar.getByRole("button", { name: "No date, change the due date" }).click();
  await page.getByRole("dialog", { name: "Due" }).getByRole("button", { name: /^Tomorrow/ }).click();
  await bar.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByTestId("task").filter({ hasText: "Pay the gas bill" })).toContainText(new Date(Date.now() + 86_400_000).toLocaleDateString("en-US", { month: "short", day: "numeric" }));
  await shot(page, "NY-7");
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
const task = (page: Page, title: string) => page.getByTestId("task").filter({ hasText: title });

test("NY-11 a to-do says who asked, where and by when, and who asked can be corrected", async ({ page, request }) => {
  await askInRoom(request);
  const mail = await judged(request, { subject: "Badge photos", sender: "Sara Kim/Principal Engineer/Modem Protocol Group/Partner Research Bangalore <skim@partner.example>" }, { status: "waiting_on_you", tasks: [{ title: "Send a badge photo", due: day(4) }] });
  await page.goto("/planner/tasks");
  await page.getByRole("radio", { name: /Suggested/ }).click();
  const short = (ahead: number) => new Date(`${day(ahead)}T12:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  for (const words of ["Ana Kim", "Test bench", short(3)]) await expect(task(page, "Share the bench report")).toContainText(words);
  for (const words of ["Sara Kim", "Badge photos", short(4)]) await expect(task(page, "Send a badge photo")).toContainText(words);
  expect(mail.id).toBeGreaterThan(0);
  // A company's long name doesn't push the email off the row, at the app's narrowest.
  await page.setViewportSize({ width: 1000, height: 760 });
  await expect(task(page, "Send a badge photo").getByTestId("source-ref")).toBeInViewport({ ratio: 0.9 });
  await task(page, "Share the bench report").getByRole("button", { name: "Keep" }).click();
  await page.getByRole("radio", { name: /To do/ }).click();
  const row = task(page, "Share the bench report");
  await expect(row).toContainText("Ana Kim");
  await row.getByRole("button", { name: "Open Share the bench report" }).click();
  await row.getByRole("textbox", { name: "Asked by" }).fill("Jin Park");
  await row.getByRole("textbox", { name: "Asked by" }).blur();
  await expect(row).toContainText("Jin Park");
  await expect.poll(async () => (await planner(request, "tasks")).find((item) => item.title === "Share the bench report")?.asked_by).toBe("Jin Park");
  await shot(page, "NY-11");
});

test("NY-12 filter tasks by where they came from and by who asked", async ({ page, request }) => {
  await askInRoom(request);
  await post(request, "/api/commands/tasks.save", { title: "Sweep the porch" });
  await post(request, "/api/commands/tasks.save", { title: "Lend Omar the drill", asked_by: "Omar Haddad" });
  const made = (await planner(request, "tasks")).find((item) => item.title === "Share the bench report")!;
  await post(request, "/api/commands/tasks.save", { id: made.id, title: made.title, due: day(3), proposed: false });
  await page.goto("/planner/tasks");
  await expect(task(page, "Sweep the porch")).toBeVisible();
  const pick = async (field: string, option: string) => {
    await page.getByRole("combobox", { name: field }).click();
    await page.getByRole("option", { name: option, exact: true }).click();
  };
  await page.getByRole("button", { name: "Filter", exact: true }).click();
  await pick("Where", "Test bench");
  await expect(page.getByTestId("task")).toHaveCount(1);
  await expect(task(page, "Share the bench report")).toBeVisible();
  await shot(page, "NY-12");
  await pick("Asked by", "Omar Haddad");
  await expect(page.getByText("No tasks match")).toBeVisible();
  await pick("Where", "Anywhere");
  await expect(page.getByTestId("task")).toHaveCount(1);
  await expect(task(page, "Lend Omar the drill")).toBeVisible();
  await page.getByRole("button", { name: "Clear", exact: true }).click();
  await expect(task(page, "Sweep the porch")).toBeVisible();
});

test("NY-13 a to-do opens its room at the message that asked, and at what Posty prepared", async ({ page, request }) => {
  await askInRoom(request);
  const open = async () => {
    await page.goto("/planner/tasks");
    if ((await planner(request, "tasks")).find((item) => item.title === "Share the bench report")?.proposed) await page.getByRole("radio", { name: /Suggested/ }).click();
    return task(page, "Share the bench report");
  };
  await (await open()).getByTestId("source-ref").click();
  const message = page.getByTestId("room-message").filter({ hasText: "the bench report please" });
  await expect(message).toHaveAttribute("aria-current", "true", { timeout: 20_000 });
  // It stays there once everything has drawn, not at the room's end.
  await page.waitForTimeout(2000);
  await expect(message).toBeInViewport();
  await expect(page.getByTestId("room-message").last()).not.toBeInViewport();
  await shot(page, "NY-13");
  const row = await open();
  await row.getByRole("button", { name: "Open Share the bench report" }).click();
  await row.getByRole("button", { name: /'s notes$/ }).click();
  await page.waitForURL(/turn=\d+/);
  const turn = new URL(page.url()).searchParams.get("turn");
  await expect(page.locator(`[data-turn="${turn}"]`)).toBeVisible({ timeout: 20_000 });
  await page.waitForTimeout(2000);
  await expect(page.locator(`[data-turn="${turn}"]`)).toBeInViewport();
});

test("NY-14 reminders say who asked and where, and it can be corrected", async ({ page, request }) => {
  await askInRoom(request);
  await page.goto("/planner/reminders");
  const row = page.getByTestId("reminder").filter({ hasText: "Call the lab" });
  await expect(row).toContainText("Ana Kim");
  await expect(row).toContainText("Lab desk");
  await shot(page, "NY-14");
  await row.getByRole("button", { name: "Open Call the lab" }).click();
  await row.getByRole("textbox", { name: "Asked by" }).fill("Jin Park");
  await row.getByRole("textbox", { name: "Asked by" }).blur();
  await expect(row).toContainText("Jin Park");
  await expect.poll(async () => (await planner(request, "reminders")).find((item) => item.title === "Call the lab")?.asked_by).toBe("Jin Park");
});
