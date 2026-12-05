import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const CONTROL = "http://127.0.0.1:8767/";
const USER = "tester@example.com";
const unique = (word: string) => `${word} ${Date.now()}${Math.floor(Math.random() * 1000)}`;

const noViolations = async (page: Page) => {
  // Cards fade in, and contrast can't be judged halfway through.
  await page.waitForTimeout(300);
  const { violations } = await new AxeBuilder({ page }).exclude("iframe").analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
};

const deliver = async (page: Page, mail: Record<string, unknown>) => {
  const response = await page.request.post(CONTROL, { data: mail });
  expect(response.ok()).toBe(true);
};

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ request }) => {
  await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/NexusAI` } });
  await request.post("/api/commands/onboarding.finish", { data: {} });
  await request.post("/api/commands/models.login.start", { data: {} });
  await expect
    .poll(async () => ((await (await request.post("/api/queries/models.status", { data: {} })).json()) as { connected: boolean }).connected, { timeout: 20_000 })
    .toBe(true);
  await request.post("/api/commands/models.select", { data: { model: "gpt-best" } });
  const saved = await request.post("/api/commands/mail.accounts.save", {
    data: {
      name: "worker",
      password: "test-password",
      profile: {
        label: "Worker",
        imap: { host: "127.0.0.1", port: 8143, secure: false },
        smtp: { host: "127.0.0.1", port: 8025, secure: false },
        auth: { type: "password", user: USER },
        mailboxes: ["INBOX"],
      },
    },
  });
  expect(saved.ok(), await saved.text()).toBe(true);
  // Mail that arrives during the first sync counts as old, so it wouldn't be judged. The status
  // can still describe the account before this one, so only seeing mail arrive proves it's synced.
  const probe = unique("Probe");
  await expect
    .poll(async () => ((await (await request.post("/api/queries/mail.status", { data: {} })).json()) as { state: string }).state, { timeout: 20_000 })
    .toBe("live");
  await request.post(CONTROL, { data: { subject: probe, body: "Just checking." } });
  await expect
    .poll(async () => ((await (await request.post("/api/queries/threads.list", { data: { folder: "all" } })).json()) as { threads: { subject: string }[] }).threads.some((thread) => thread.subject === probe), { timeout: 20_000 })
    .toBe(true);
});

test.afterAll(async ({ request }) => {
  await request.post("/api/commands/mail.accounts.remove", { data: { name: "worker" } });
  await request.post("/api/commands/models.disconnect", { data: {} });
});

test("new mail is judged, and reaches Today, the thread and the channel", async ({ page }) => {
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await noViolations(page);
  const subject = unique("Urgent question");
  await deliver(page, { subject, body: "Urgent: please add a task, keep a draft, remember me, and answer my question." });

  // The agent's question is for the person's decision: the shield in the top bar opens it, with
  // its count beside it (2026-12 look: Today shows no counts).
  const decide = page.getByTestId("waiting-inbox");
  await expect(decide).toContainText(/[1-9]/, { timeout: 20_000 });
  await decide.click();
  await expect(page.getByTestId("question-card").first()).toContainText("Is this urgent for you?", { timeout: 20_000 });
  await noViolations(page);
  const question = page.getByTestId("question-card").filter({ hasText: "Is this urgent for you?" }).first();
  await question.getByRole("textbox").fill("Yes it is");
  await question.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByTestId("question-card").filter({ hasText: "Is this urgent for you?" })).toHaveCount(0);
  await page.keyboard.press("Escape");

  // The mail became a matter on the Matters page. Its email on the timeline previews with a
  // click; Cmd or Ctrl and a click opens the email itself.
  await page.goto("/matters");
  await page.getByTestId("matter-list-item").filter({ hasText: subject }).click({ timeout: 30_000 });
  await expect(page.getByTestId("matter-header")).toContainText(subject);
  const row = page.getByTestId("matter-timeline").getByTestId("source-ref").filter({ hasText: subject }).first();
  await row.click();
  const preview = page.getByTestId("thread-preview");
  await expect(preview.getByRole("heading", { name: subject })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(preview).toHaveCount(0);
  await row.click({ modifiers: ["ControlOrMeta"] });
  await expect(page).toHaveURL(/\/mail\/all\/\d+$/);
  await expect(page.getByRole("heading", { name: subject })).toBeVisible();
  await page.getByRole("button", { name: "Details" }).click();
  await expect(page.getByTestId("triage-run").first()).toContainText("Someone needs a reply.");
  await noViolations(page);
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Summarize" }).click();
  await expect(page.getByTestId("summary-text")).toContainText("They want the numbers by Friday.");
  await page.reload();
  await expect(page.getByTestId("summary-text")).toContainText("They want the numbers by Friday.");

  await page.getByTestId("draft-reply").click();
  // The agent already wrote one for this mail, so it opens that and the model isn't asked again.
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue(/Thanks, I'll look at this/);
  await page.reload();

  await page.getByRole("button", { name: "Ask agent" }).click();
  await expect(page.getByTestId("assistant-dock")).toBeVisible();
  await expect(page.getByTestId("context-chip")).toContainText(subject);
  await page.getByRole("button", { name: /^Remove (?!from )/ }).click();
  await expect(page.getByTestId("context-chip")).toHaveCount(0);
});

test("Today is the brief; matters have their own page, with a week for developers and a timeline", async ({ page }) => {
  const shots = process.env.E2E_SHOTS;
  // The page scrolls inside its frame, so a tall window shows all of it in one picture.
  if (shots) await page.setViewportSize({ width: 1440, height: 1700 });
  const ticket = `INC-${Math.floor(1000 + Math.random() * 8000)}`;
  const first = unique(`${ticket} VPN drops`);
  await deliver(page, { subject: first, body: "The VPN drops every hour." });
  await deliver(page, { subject: unique(`Update on ${ticket}`), sender: "Helpdesk <helpdesk@example.com>", body: "Still looking. Could you send logs?" });
  // Today is the brief (2026-11-29): no matter lists, no Matters tab, and Week only for developers.
  await page.goto("/today");
  // What came in since the last look is news: it's in the bell's panel, not beside the title (2026-12 look).
  await expect(page.getByTestId("notifications-dot")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: /^Notifications/ }).click();
  await expect(page.getByTestId("since-changed")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("matter-row")).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Matters" })).toHaveCount(0);
  await expect(page.getByRole("tab", { name: "Week" })).toHaveCount(0);
  await noViolations(page);
  if (shots) await page.screenshot({ path: `${shots}/brief.png`, fullPage: true });
  // What changed opens Matters, where the matter is new since the person last looked.
  await page.getByTestId("since-changed").click();
  await expect(page).toHaveURL(/\/matters/);
  const row = page.getByTestId("matter-list-item").filter({ hasText: first });
  await expect(row).toContainText("2 emails", { timeout: 30_000 });
  await expect(row.getByTestId("matter-changed")).toBeVisible();
  // An old address to a matter on Today goes to the Matters page.
  await page.goto("/matters");
  await expect(page).toHaveURL(/\/matters/);

  await page.request.post("/api/commands/settings.update", { data: { developer_options: true } });
  await page.goto("/today");
  await page.getByRole("tab", { name: "Week" }).click();
  await expect(page).toHaveURL(/view=week/);
  await expect(page.getByTestId("week-lane").filter({ hasText: first })).toBeVisible();
  await noViolations(page);
  if (shots) await page.screenshot({ path: `${shots}/week.png`, fullPage: true });

  await page.getByTestId("week-lane").filter({ hasText: first }).getByRole("button").first().click();
  await expect(page).toHaveURL(/\/matters\?matter=\d+/);
  await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
  const header = page.getByTestId("matter-header");
  await expect(header).toContainText(first);
  await expect(page.getByTestId("matter-timeline")).toContainText(`Both mention ${ticket.replace("-", "")}`);
  // The timeline reads top to bottom as it happened: it starts with the first email.
  const timeline = page.getByTestId("matter-timeline");
  await expect(timeline.getByText("Started").first()).toBeVisible();
  const order = await timeline.evaluate((list) => list.textContent ?? "");
  expect(order.indexOf("Started")).toBeGreaterThan(-1);
  expect(order.indexOf("Started")).toBeLessThan(order.indexOf("Linked"));

  // Two to-dos in one matter. Finishing one asks about the other, which had its own ask.
  const id = Number(new URL(page.url()).searchParams.get("matter"));
  const detail = await (await page.request.post("/api/queries/matters.get", { data: { id } })).json();
  const [one, two] = detail.threads.map((thread: { id: number }) => thread.id);
  const send = unique("Send the VPN logs");
  const check = unique("Check the new VPN client");
  await page.request.post("/api/commands/tasks.save", { data: { title: send, thread: two } });
  await page.request.post("/api/commands/tasks.save", { data: { title: check, thread: one } });
  await page.reload();
  await page.getByRole("checkbox", { name: send }).click();
  const sheet = page.getByRole("dialog", { name: /^Also in/ });
  await expect(sheet).toBeVisible();
  await expect(sheet.getByRole("checkbox", { name: check })).not.toBeChecked();
  await noViolations(page);
  if (shots) await page.screenshot({ path: `${shots}/rest-of-matter.png` });
  await sheet.getByRole("checkbox", { name: check }).click();
  await sheet.getByTestId("rest-close").click();
  await expect(page.getByText("Closed 1 more.")).toBeVisible();
  await expect(page.getByRole("checkbox", { name: check })).toHaveCount(0);

  await noViolations(page);
  if (shots) {
    await page.screenshot({ path: `${shots}/matter.png`, fullPage: true });
    await page.emulateMedia({ colorScheme: "dark" });
    await page.screenshot({ path: `${shots}/matter-dark.png`, fullPage: true });
    await page.emulateMedia({ colorScheme: "light" });
  }

  // Done is the one button; everything else done to a matter is in its menu.
  await expect(header.getByRole("button", { name: "Hide from AI" })).toHaveCount(0);
  await header.click({ button: "right" });
  for (const item of ["Done", "Merge with…", "Go to the start", "Hide from AI"]) await expect(page.getByRole("menuitem", { name: item })).toBeVisible();
  await page.keyboard.press("Escape");
  // So is what's done to one email on its timeline.
  await expect(page.getByRole("button", { name: "Jump to start" })).toHaveCount(0);
  await page.getByTestId("timeline-entry").last().click({ button: "right" });
  for (const item of ["Open the email", "Go to the start", "Hide from AI"]) await expect(page.getByRole("menuitem", { name: item })).toBeVisible();
  await page.keyboard.press("Escape");
  // The same matter menu on the list beside it.
  await page.getByTestId("matter-list-item").filter({ hasText: first }).click({ button: "right" });
  await expect(page.getByRole("menuitem", { name: "Open" })).toBeVisible();
  await page.keyboard.press("Escape");

  // Done is in the bar at the bottom of the matter (2026-11-29); it closes it and opens the next,
  // and the toast's Undo opens it again.
  const doneId = Number(new URL(page.url()).searchParams.get("matter"));
  await page.getByTestId("decision-bar").getByTestId("matter-done").click();
  await expect(page.getByText(/^Done: /).first()).toBeVisible();
  const open = async () => ((await (await page.request.post("/api/queries/matters.list", { data: { include_done: false } })).json()) as { matters: { id: number }[] }).matters.map((m) => m.id);
  await expect.poll(open).not.toContain(doneId);
  await page.getByRole("region", { name: /Notifications/ }).getByRole("button", { name: "Undo" }).last().click();
  await expect.poll(open).toContain(doneId);
});

test("a proposed task is accepted, finished, and removed", async ({ page }) => {
  await page.goto("/planner/tasks");
  await page.getByRole("radio", { name: /^Suggested/ }).click();
  const proposed = page.getByTestId("task").filter({ hasText: "Reply to this mail" }).first();
  await expect(proposed).toBeVisible();
  await noViolations(page);
  // Accepting one takes it out of Suggested. Others from earlier tests are accepted too, so
  // the tests after this start with none waiting.
  const accept = page.getByRole("button", { name: "Keep" });
  const waiting = await accept.count();
  await proposed.getByRole("button", { name: "Keep" }).click();
  await expect(accept).toHaveCount(waiting - 1);
  while ((await accept.count()) > 0) {
    const left = await accept.count();
    await accept.first().click();
    await expect(accept).toHaveCount(left - 1);
  }
  await page.getByRole("radio", { name: /^To do/ }).click();

  const title = unique("Send the report");
  const bar = page.getByTestId("add-bar");
  await bar.getByRole("textbox", { name: "New task" }).fill(title);
  // One quiet date button opens one picker; the day picked shows on the button.
  await bar.getByRole("button", { name: "No date, change the due date" }).click();
  await page.getByRole("dialog", { name: "Due" }).getByRole("button", { name: /^Tomorrow/ }).click();
  await expect(bar.getByRole("button", { name: /^(?!No date).*, change the due date$/ })).toBeVisible();
  await bar.getByRole("button", { name: "Add", exact: true }).click();
  const mine = page.getByTestId("task").filter({ hasText: title });
  await expect(mine).toBeVisible();
  await noViolations(page);

  await mine.getByRole("checkbox").click();
  await expect(mine).toHaveCount(0);
  // Done sits closed at the bottom, struck through, and can be opened again from there.
  const done = page.getByTestId("tasks-done");
  await done.getByRole("button", { name: /^Done/ }).click();
  const finished = done.getByTestId("task-done").filter({ hasText: title });
  await expect(finished).toBeVisible();
  await noViolations(page);
  await finished.getByRole("button", { name: "Mark not done" }).click();
  await expect(mine).toBeVisible();
  await mine.getByRole("button", { name: `Open ${title}` }).click();
  await expect(mine.getByTestId("task-times")).toContainText("Added");
  await mine.getByRole("button", { name: `Remove ${title}` }).click();
  await expect(mine).toHaveCount(0);

  await page.getByRole("radio", { name: /^To do/ }).click();
  const accepted = page.getByTestId("task").filter({ hasText: "Reply to this mail" }).first();
  await accepted.getByRole("button", { name: "Open Reply to this mail" }).click();
  await accepted.getByRole("button", { name: "Do it for me" }).click();
  await expect(page.getByTestId("assistant-dock")).toBeVisible();
  await expect(page.getByTestId("user-message")).toContainText("Please do this task for me.");
});

test("a reminder is added and snoozed", async ({ page }) => {
  await page.goto("/planner/reminders");
  const title = unique("Call the vendor");
  const bar = page.getByTestId("add-bar");
  await bar.getByRole("textbox", { name: "Remind me to" }).fill(title);
  await bar.getByRole("button", { name: /, change when$/ }).click();
  const picker = page.getByRole("dialog", { name: "When" });
  await picker.getByLabel("Day").fill("2031-05-01");
  await picker.getByLabel("Time").fill("09:00");
  await page.keyboard.press("Escape");
  await bar.getByRole("button", { name: "Add", exact: true }).click();
  const row = page.getByTestId("reminder").filter({ hasText: title });
  await expect(row).toBeVisible();
  await noViolations(page);
  const before = await row.textContent();
  await row.getByRole("button", { name: "Snooze" }).click();
  await page.getByRole("menuitem", { name: "In an hour" }).click();
  await expect.poll(() => row.textContent()).not.toBe(before);
  await row.getByRole("button", { name: `Open ${title}` }).click();
  await expect(row.getByTestId("reminder-times")).toContainText("Added");
  await row.getByRole("button", { name: `Remove ${title}` }).click();
  await expect(row).toHaveCount(0);
});

test("Today names overdue tasks and the next reminder, each linking to its page", async ({ page }) => {
  // The Due panel went in the 2026-12 look and nothing on Today said a task was late (2026-12-05).
  const task = unique("Send the signed lease");
  const reminder = unique("Call the landlord");
  expect((await page.request.post("/api/commands/tasks.save", { data: { title: task, due: "2020-01-02" } })).ok()).toBe(true);
  expect((await page.request.post("/api/commands/reminders.save", { data: { title: reminder, when: "2031-05-01T09:00" } })).ok()).toBe(true);
  await page.goto("/today");
  const line = page.getByTestId("today-due");
  await expect(line.getByTestId("today-due-tasks")).toContainText(/\d+ overdue tasks?/);
  await expect(line.getByTestId("today-due-reminder")).toContainText(reminder);
  await expect(page.getByTestId("today-clear")).toHaveCount(0);
  await noViolations(page);
  await line.getByTestId("today-due-tasks").click();
  await expect(page).toHaveURL(/\/planner\/tasks$/);
  const tasks = (await (await page.request.post("/api/queries/tasks.list", { data: {} })).json()) as { tasks: { id: number; title: string }[] };
  const reminders = (await (await page.request.post("/api/queries/reminders.list", { data: { include_done: false } })).json()) as { reminders: { id: number; title: string }[] };
  await page.request.post("/api/commands/tasks.remove", { data: { id: tasks.tasks.find((row) => row.title === task)?.id } });
  await page.request.post("/api/commands/reminders.remove", { data: { id: reminders.reminders.find((row) => row.title === reminder)?.id } });
});

test("a schedule is created and runs on demand", async ({ page }) => {
  await page.goto("/agent/schedules");
  const drawer = page.getByRole("dialog");
  // A template fills the form, and nothing is saved until the person says so.
  await page.getByRole("button", { name: "New", exact: true }).click();
  await drawer.getByRole("button", { name: "Daily prep" }).click();
  await expect(drawer.getByRole("textbox", { name: "Name", exact: true })).toHaveValue("Daily prep");
  await drawer.getByRole("button", { name: "Create schedule" }).click();
  await expect(drawer).toHaveCount(0);
  await expect(page.getByTestId("schedule").filter({ hasText: "Daily prep" })).toBeVisible();

  const title = unique("Weekly note");
  await page.getByRole("button", { name: "New", exact: true }).click();
  await drawer.getByRole("textbox", { name: "Name", exact: true }).fill(title);
  await drawer.getByRole("textbox", { name: "What should the agent do?" }).fill("Say hello");
  await drawer.getByRole("combobox", { name: "How often" }).click();
  await page.getByRole("option", { name: "Every month" }).click();
  await drawer.getByRole("combobox", { name: "Day of the month" }).click();
  await page.getByRole("option", { name: "Last day" }).click();
  await drawer.getByRole("button", { name: "Create schedule" }).click();
  // A routine is one row, saying when it runs in words; it opens a page of its own.
  const row = page.getByTestId("routine").filter({ hasText: title });
  await expect(row).toContainText("On the last day of every month at");
  await expect(row).toContainText("Not run yet");
  await noViolations(page);
  await row.getByRole("button").first().click();
  await expect(page).toHaveURL(/\/agent\/schedules\/\d+$/);
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText("Deletes anything")).toBeVisible();
  await noViolations(page);
  await page.getByRole("button", { name: "Run now" }).click();
  // The run is judged when it ends; the fake model never reports, so the app says so.
  await expect(page.getByTestId("routine-run").first()).toContainText(/Failed|Running|Waiting/, { timeout: 20_000 });
  await page.getByRole("link", { name: "Routines" }).first().click();

  // Daily prep's time and its nightly limit are the person's to set.
  const prep = page.getByTestId("schedule").filter({ hasText: "Daily prep" });
  await prep.getByRole("button").click();
  await noViolations(page);
  await drawer.getByLabel("Time", { exact: true }).fill("05:30");
  await drawer.getByRole("button", { name: "More options" }).click();
  await drawer.getByRole("spinbutton", { name: "Token limit for each run" }).fill("20000");
  await drawer.getByRole("button", { name: "Save" }).click();
  await expect(prep).toContainText("5:30");
  await prep.getByRole("button").click();
  await drawer.getByRole("button", { name: "More options" }).click();
  await expect(drawer.getByRole("spinbutton", { name: "Token limit for each run" })).toHaveValue("20000");
  await page.keyboard.press("Escape");

  // What comes with the app is folded away until asked for.
  await expect(page.getByRole("switch", { name: "Time check for reminders and deadlines" })).toHaveCount(0);
  await page.getByRole("button", { name: /^Built in/ }).click();
  await page.getByRole("switch", { name: "Time check for reminders and deadlines" }).click();
  await page.reload();
  await page.getByRole("button", { name: /^Built in/ }).click();
  await expect(page.getByRole("switch", { name: "Time check for reminders and deadlines" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Time check for reminders and deadlines" }).click();
});

test("what the agent knows, and is told, can be seen and it asks before moving mail", async ({ page }) => {
  await page.goto("/agent/memory");
  await expect(page.getByRole("tab", { name: "What it knows" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("heading", { name: "Learned from your mail" })).toBeVisible();
  const layers = page.getByRole("list", { name: "Everything it's told, in order" });
  await expect(layers.getByTestId("knowledge-layer").first()).toContainText("System prompt");
  await layers.getByRole("button", { name: "Open Mail agent's instructions" }).click();
  await expect(layers.getByText("You look after the person's email")).toBeVisible();
  await noViolations(page);
  await page.getByRole("switch", { name: "Your brief" }).click();
  await expect(page.getByRole("switch", { name: "Your brief" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Your brief" }).click();
  await expect(page.getByRole("switch", { name: "Your brief" })).toBeChecked();
  await page.getByRole("tab", { name: "What it sees" }).click();
  await expect(page.getByText("calls no model")).toBeVisible();
  await noViolations(page);
});

test("agent screens open cleanly and what Posty learned is kept without asking", async ({ page }) => {
  for (const path of ["/cockpit", "/agent/activity", "/agent/channel"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await noViolations(page);
  }
  await page.goto("/agent/memory");
  await page.getByRole("tab", { name: "Memory" }).click();
  // Learned from mail, it's kept at once with its source, with nothing waiting to be approved.
  await expect(page.getByTestId("memory-proposal")).toHaveCount(0);
  const kept = (await (await page.request.post("/api/queries/memory.list", { data: { query: "" } })).json()) as { files: { content: string }[] };
  expect(kept.files.some((file) => file.content.includes("Remember this person."))).toBe(true);
  await noViolations(page);

  const note = unique("Prefers short mails");
  await page.getByRole("textbox", { name: "Add something to remember" }).fill(note);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByTestId("memory-file").filter({ has: page.locator(`textarea:text-is("${note}")`) })).toBeVisible();

  // What you tell the agents lives in Settings › Your agents now; the Prompts tab is for developers.
  await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
  await page.reload();
  await page.getByRole("tab", { name: "Memory" }).click();
  await expect(page.getByRole("tab", { name: "Prompts" })).toHaveCount(0);
  await noViolations(page);
});

test("the new settings sections save, and the guard masks a sample", async ({ page }) => {
  await page.goto("/settings?section=permissions");
  // One setting per section; a section opens to set its tools one by one.
  await expect(page.getByTestId("permission-section")).toHaveCount(9);
  await page.getByRole("button", { name: "Set Your computer tool by tool" }).click();
  await page.getByRole("button", { name: "Set Sending tool by tool" }).click();
  await page.getByRole("combobox", { name: "Run commands" }).click();
  await page.getByRole("option", { name: "Off" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Set Your computer tool by tool" }).click();
  await page.getByRole("button", { name: "Set Sending tool by tool" }).click();
  await expect(page.getByRole("combobox", { name: "Run commands" })).toHaveText(/Off/);
  await page.getByRole("combobox", { name: "Run commands" }).click();
  await page.getByRole("option", { name: "Ask first" }).click();
  // Sending always asks, so allowing it isn't offered.
  await page.getByRole("combobox", { name: "Send mail" }).click();
  await expect(page.getByRole("option", { name: "Allow" })).toHaveCount(0);
  await page.keyboard.press("Escape");
  // A section's setting sets its tools, leaving trash asking.
  const mail = page.getByTestId("permission-section").filter({ hasText: "File, mark and draft" });
  await mail.getByRole("radio", { name: "Approve" }).click();
  await page.reload();
  await page.getByRole("button", { name: "Set Mail tool by tool" }).click();
  await expect(page.getByRole("combobox", { name: "Delete mail" })).toHaveText(/Ask first/);
  await expect(page.getByRole("combobox", { name: "Write drafts" })).toHaveText(/Approve/);
  await noViolations(page);

  await page.goto("/settings?section=guard");
  await page.getByRole("button", { name: "Test rules" }).click();
  await expect(page.getByTestId("guard-result")).toContainText("<EMAIL_1>");
  await expect(page.getByTestId("guard-result")).not.toContainText("kim.j@samsung.com");
  await noViolations(page);

  await page.goto("/settings?section=usage");
  // Since the usage card's redesign the number stands alone, with what it counts beside it.
  await expect(page.getByTestId("usage-total")).toHaveText(/^[\d,]+$/);
  await expect(page.getByText(/tokens/).first()).toBeVisible();
  await noViolations(page);

  await page.goto("/settings?section=notifications");
  await page.getByRole("switch", { name: "Quiet hours" }).click();
  await page.reload();
  await expect(page.getByRole("switch", { name: "Quiet hours" })).toBeChecked();
  await noViolations(page);

  await page.goto("/settings?section=models");
  await page.getByTestId("provider-litellm").getByRole("button", { name: "Set up" }).click();
  await expect(page.getByRole("textbox", { name: "Server address" })).toBeVisible();
  await noViolations(page);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("textbox", { name: "Server address" })).toHaveCount(0);
});

test("an agent can be set to Claude through Claude Code, and back to the default", async ({ page }) => {
  // Claude Code and Gemini CLI are faked for the browser suite (playwright.config.ts).
  await page.goto("/settings?section=models");
  const claude = page.getByTestId("provider-claude-cli");
  await expect(claude).toContainText("Signed in through Claude Code · team");
  await expect(page.getByTestId("provider-gemini-cli")).toContainText("Gemini CLI 0.9.0. Sign in checks it");
  const lead = page.getByTestId("agent-model").first();
  const picker = lead.getByRole("combobox");
  await picker.click();
  const saved = page.waitForResponse("**/api/commands/agent.setModel");
  await page.getByRole("option", { name: "Claude · Sonnet" }).click();
  await saved;
  await page.reload();
  await expect(page.getByTestId("agent-model").first().getByRole("combobox")).toHaveText("Claude · Sonnet");
  await noViolations(page);
  await page.getByTestId("agent-model").first().getByRole("combobox").click();
  await page.getByRole("option", { name: "Default", exact: true }).click();
  await expect(page.getByTestId("agent-model").first().getByRole("combobox")).toHaveText("Default");
  // Gemini signs in on its first request, so Sign in sends a small one and then it's ready.
  const gemini = page.getByTestId("provider-gemini-cli");
  await gemini.getByRole("button", { name: "Sign in" }).click();
  await expect(gemini).toContainText("Signed in through Gemini CLI 0.9.0", { timeout: 15_000 });
  await expect(gemini.getByRole("button", { name: "Make default" })).toBeVisible();
});

test("a send warns about a missing attachment, and can be undone", async ({ page }) => {
  await page.goto("/settings?section=send-checks");
  const saved = page.waitForResponse("**/api/commands/sendChecks.save");
  await page.getByRole("spinbutton", { name: "Seconds to undo a send" }).fill("3");
  await saved;
  await page.reload();
  await expect(page.getByRole("spinbutton", { name: "Seconds to undo a send" })).toHaveValue("3");

  await page.goto("/mail/all");
  await page.getByRole("button", { name: "New message" }).click();
  await page.getByRole("combobox", { name: "To", exact: true }).fill("someone@example.com");
  await page.getByRole("textbox", { name: "Subject" }).fill(unique("Report"));
  await page.getByRole("textbox", { name: "Message" }).fill("See the attached report.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByTestId("send-checks")).toContainText(/attach/i);
  await noViolations(page);

  await page.getByRole("button", { name: "Send anyway" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Sending in" })).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Sending in" })).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Message" })).toHaveValue("See the attached report.");
});

test("the chat opens from Today, starts a session and sends it", async ({ page }) => {
  await page.goto("/today");
  await page.getByTestId("assistant-pill").click();
  const dock = page.getByTestId("assistant-dock");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await dock.getByRole("textbox", { name: "Message the agent" }).fill("Hello from Today");
  await dock.getByRole("button", { name: "Send" }).click();
  await expect(dock.getByTestId("agent-message")).toContainText("Hello from gpt-best");
  await page.reload();
  await expect(page.getByTestId("assistant-dock").getByTestId("agent-message")).toContainText("Hello from gpt-best");
  await expect(page.getByTestId("assistant-dock").getByTestId("user-message").last()).toContainText("Hello from Today");
});

test("only the app's own pages get through to the backend", async ({ page, request }) => {
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  const direct = await request.post("http://127.0.0.1:4100/api/queries/settings.get", { data: {} });
  expect(direct.status()).toBe(401);
  const otherSite = await request.post("/api/queries/settings.get", { data: {}, headers: { "sec-fetch-site": "cross-site" } });
  expect(otherSite.status()).toBe(403);
  const otherOrigin = await request.post("/api/commands/settings.update", { data: { theme: "nexus-dark" }, headers: { origin: "https://evil.example" } });
  expect(otherOrigin.status()).toBe(403);
});

test("a large upload arrives whole through the token proxy", async ({ page }) => {
  await page.goto("/documents/all");
  const size = 12 * 1024 * 1024;
  const response = await page.request.post("/api/documents/upload?name=large-upload.txt", { data: Buffer.alloc(size, "a"), headers: { "content-type": "application/octet-stream" } });
  expect(response.ok(), await response.text()).toBe(true);
  expect(((await response.json()) as { size: number }).size).toBe(size);
});

test("a new recovery key can be made in Settings, and is only shown until saved", async ({ page }) => {
  // Setup shows the first one, and this file's setup skips that step.
  await page.request.post("/api/home/recovery-key/confirm", { data: {} });
  await page.goto("/settings?section=home");
  await page.getByRole("button", { name: "Create a new recovery key" }).click();
  await noViolations(page);
  await page.getByRole("button", { name: "Replace my key" }).click();
  await expect(page.getByTestId("recovery-key")).toHaveText(/^([0-9A-Z]{4}-){7}[0-9A-Z]{4}$/);
  await noViolations(page);
  await expect(page.getByRole("button", { name: "Done" })).toBeDisabled();
  await page.getByRole("checkbox", { name: "I've saved my recovery key somewhere safe" }).click();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByTestId("recovery-key")).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("button", { name: "Create a new recovery key" })).toBeVisible();
  await expect(page.getByTestId("recovery-key")).toHaveCount(0);
});

test("the page itself never scrolls, so the sidebar stays put", async ({ page }) => {
  await page.goto("/agent/schedules");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(500);
  const sizes = await page.evaluate(() => [document.documentElement.scrollHeight, window.innerHeight]);
  expect(sizes[0]).toBeLessThanOrEqual(sizes[1] as number);
});

test("switches animate from one place and keep their state", async ({ page }) => {
  await page.goto("/agent/memory");
  const toggle = page.getByRole("switch").first();
  await expect(toggle).toBeVisible();
  const before = await toggle.getAttribute("aria-checked");
  await toggle.click();
  await expect(toggle).toHaveClass(/is-init/);
  await expect(toggle).not.toHaveAttribute("aria-checked", before as string);
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", before as string);
});

test("the agent list says what each one runs on and when it runs next", async ({ page }) => {
  // The channel's tabs beyond messages are developer options.
  await page.request.post("/api/commands/settings.update", { data: { developer_options: true } });
  await page.goto("/agent/channel");
  await page.getByRole("tab", { name: "Routines" }).click();
  const rows = page.getByTestId("agent-entry");
  await expect(rows.filter({ hasText: "Judges your mail" })).toBeVisible();
  await expect(rows.filter({ hasText: "Writes your morning brief" }).getByTestId("agent-next")).toBeVisible();
  await noViolations(page);
  await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
});

test("a search result opens with the results still beside it", async ({ page }) => {
  const word = unique("Quarterzz").replace(/\s/g, "");
  await deliver(page, { subject: `${word} first`, sender: "ann@example.com", body: "One" });
  await deliver(page, { subject: `${word} second`, sender: "ann@example.com", body: "Two" });
  await page.goto(`/search?q=${word}`);
  await expect(page.getByTestId("search-hit")).toHaveCount(2, { timeout: 20_000 });
  await page.getByTestId("search-hit").first().getByRole("link").first().click();
  await expect(page).toHaveURL(/\/search\/\d+/);
  await expect(page.getByTestId("thread-row")).toHaveCount(2);
  await noViolations(page);
  await page.getByRole("link", { name: "Back to results" }).click();
  await expect(page).toHaveURL(/\/search\?/);
  await expect(page.getByRole("searchbox", { name: "Search for" })).toHaveValue(word);
});

test("a long prompt opens large from its own box", async ({ page }) => {
  await page.request.post("/api/commands/settings.update", { data: { developer_options: true } });
  await page.goto("/agent/memory");
  await page.getByRole("tab", { name: "Prompts" }).click();
  await page.getByRole("button", { name: /open/i }).first().click();
  // Moved agents point to where their instructions are kept now.
  await expect(page.getByRole("link", { name: "Your agents" }).first()).toBeVisible();
  await page.getByTestId("prompt-part").first().getByRole("button").first().click();
  await page.getByTestId("view-expand").first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await noViolations(page);
  await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
});

test("About names the team, and no third party", async ({ page }) => {
  await page.goto("/settings?section=about");
  await expect(page.getByTestId("team-member")).toHaveText("Mahesh Yadav");
  await expect(page.getByRole("link", { name: /unslop/i })).toHaveCount(0);
});

const proposeTask = async (page: Page, title: string) => {
  // Made by hand it's already accepted, so it's turned back into what an agent would propose.
  expect((await page.request.post("/api/commands/tasks.save", { data: { title } })).ok()).toBe(true);
  const listed = (await (await page.request.post("/api/queries/tasks.list", { data: {} })).json()) as { tasks: { id: number; title: string }[] };
  const made = listed.tasks.find((task) => task.title === title);
  expect((await page.request.post("/api/commands/tasks.save", { data: { id: made?.id, title, proposed: true } })).ok()).toBe(true);
};

/** For your decision lives behind the shield (2026-11-29): the top bar's shield opens it, and its
 *  folded suggestions are unfolded. */
async function openDecisions(page: Page) {
  await page.goto("/today");
  await page.getByTestId("waiting-inbox").click();
  // Past a few, suggestions fold into one line; it's there once the panel has its items.
  const fold = page.getByTestId("suggestions-fold");
  if (await fold.waitFor({ timeout: 5_000 }).then(() => true, () => false)) await fold.getByRole("button").first().click();
}

test("an action for your decision blocks its row while it runs, and a failure can be tried again", async ({ page }) => {
  const title = unique("Slow task");
  await proposeTask(page, title);
  await openDecisions(page);
  const row = page.getByTestId("proposal").filter({ hasText: title });
  await expect(row).toBeVisible();
  let fail = true;
  await page.route("**/api/commands/tasks.remove", async (route) => {
    await new Promise((done) => setTimeout(done, 400));
    if (fail) await route.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ code: "x", message: "It broke" }) });
    else await route.continue();
  });
  await row.getByRole("button", { name: "Decline" }).click();
  await expect(row).toHaveAttribute("data-state", "running");
  await expect(row.getByRole("button", { name: "Accept" })).toBeDisabled();
  await expect(row.getByRole("alert")).toContainText("It broke");
  await expect(row).toHaveAttribute("data-state", "failed");
  fail = false;
  await row.getByRole("button", { name: "Try again" }).click();
  await expect(row).toHaveCount(0);
});

test("the shield opens the Approvals tab from its top right, and Matters in the sidebar counts open matters", async ({ page }) => {
  await proposeTask(page, unique("Shield task"));
  await page.goto("/today");
  await page.getByTestId("waiting-inbox").click();
  await page.getByRole("link", { name: "Open Approvals" }).click();
  await expect(page).toHaveURL(/\/matters\?tab=approvals/);
  await expect(page.getByRole("tab", { name: /^Approvals/ })).toHaveAttribute("data-state", "active");
  // The sidebar counts matters, not what waits for a yes: that's the shield's count.
  const open = ((await (await page.request.post("/api/queries/matters.list", { data: { include_done: false } })).json()) as { matters: unknown[] }).matters.length;
  const matters = page.locator('a[href="/matters"]').first();
  if (open) await expect(matters).toContainText(String(open));
  else await expect(matters).toHaveText("Matters");
});

test("several things for your decision can be done or declined together", async ({ page }) => {
  const [one, two, three] = [unique("Bulk one"), unique("Bulk two"), unique("Bulk three")];
  for (const title of [one, two, three]) await proposeTask(page, title);
  // Doing several at once is on the Approvals tab, which the shield's panel opens (2026-12 look:
  // Today no longer links straight to it).
  await page.goto("/matters?tab=approvals");
  // Selecting unfolds the list, however many suggestions earlier tests left.
  await page.getByTestId("bulk-select").click();
  await expect(page.getByTestId("proposal").filter({ hasText: three })).toBeVisible();
  await page.getByRole("checkbox", { name: `Select ${one}` }).click();
  await page.getByRole("checkbox", { name: `Select ${two}` }).click();
  await noViolations(page);
  await page.getByTestId("bulk-bar").getByRole("button", { name: "Do it (2)" }).click();
  await expect(page.getByTestId("proposal").filter({ hasText: one })).toHaveCount(0);
  await expect(page.getByTestId("proposal").filter({ hasText: two })).toHaveCount(0);
  await expect(page.getByTestId("bulk-bar")).toHaveCount(0);
  const row = page.getByTestId("proposal").filter({ hasText: three });
  await row.getByRole("button", { name: "Decline" }).click();
  await expect(row).toHaveCount(0);
  await page.goto("/planner/tasks");
  await expect(page.getByText(one)).toBeVisible();
  await expect(page.getByText(three)).toHaveCount(0);
});

test("the team shows calm cards, and the chosen agent's details beside them", async ({ page }) => {
  await page.goto("/agent/channel?tab=team");
  const cards = page.getByTestId("agent-card");
  await expect(cards.first()).toBeVisible();
  const routines = cards.filter({ hasText: "@routines" });
  await routines.locator("[aria-pressed]").click();
  const detail = page.getByTestId("agent-detail");
  await expect(detail).toContainText("@routines");
  await expect(detail.getByRole("button", { name: "Rename" })).toBeVisible();
  await expect(detail).toContainText("Its job");
  await expect(detail).toContainText("Built in, part of Routines");
  // The Mail agent says what it can't do, and what starts it.
  await cards.filter({ hasText: "@mail" }).locator("[aria-pressed]").click();
  await expect(detail).toContainText("It reads mail from anyone");
  // Talk sits in the card's footer, inside the card, whatever the agent's name.
  const talk = routines.getByRole("button", { name: /^Talk to / });
  const card = await routines.boundingBox();
  const button = await talk.boundingBox();
  expect(card && button && button.x + button.width <= card.x + card.width).toBeTruthy();
  await noViolations(page);
});

test("a check and a trigger for some mail are set up from Routines, and runs are listed", async ({ page }) => {
  await page.goto("/agent/schedules");
  const drawer = page.getByRole("dialog");
  const name = unique("Health page");
  await page.getByRole("button", { name: "New", exact: true }).click();
  await drawer.getByRole("radio", { name: "A check" }).click();
  await drawer.getByRole("textbox", { name: "Name" }).fill(name);
  // Nothing listens on port 9, so it fails at once, without the network.
  await drawer.getByRole("textbox", { name: "Web address" }).fill("https://127.0.0.1:9/health");
  await drawer.getByRole("button", { name: "Create check" }).click();
  // Every kind of routine is one row, saying what starts it in words (2026-12-02).
  const row = page.getByTestId("routine").filter({ hasText: name });
  await expect(row).toBeVisible();
  await expect(row).toContainText("Checks https://127.0.0.1:9/health every 60 minutes");
  await noViolations(page);

  const title = unique("Invoices");
  await page.getByRole("button", { name: "New", exact: true }).click();
  await drawer.getByRole("radio", { name: "Something happening" }).click();
  await drawer.getByRole("textbox", { name: "Trigger name" }).fill(title);
  await drawer.getByRole("textbox", { name: "From" }).fill("kite.example");
  await drawer.getByRole("textbox", { name: "Subject has" }).fill("invoice");
  await drawer.getByRole("textbox", { name: "What should the agent do then?" }).fill("File it and add a task to pay it.");
  await drawer.getByRole("button", { name: "Add trigger" }).click();
  const trigger = page.getByTestId("routine").filter({ hasText: title });
  await expect(trigger).toContainText("When new mail arrives from kite.example with invoice in the subject");
  // Switching it off keeps which mail it's for.
  await trigger.getByRole("switch").click();
  await expect(trigger.getByRole("switch")).not.toBeChecked();
  await trigger.getByRole("button").first().click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByText("It hasn't run yet.")).toBeVisible();
  await noViolations(page);
  await page.getByRole("main").getByRole("button", { name: "More", exact: true }).click();
  await page.getByRole("menuitem", { name: "Change when it runs" }).click();
  await expect(drawer.getByRole("textbox", { name: "From" })).toHaveValue("kite.example");
  await expect(drawer.getByRole("textbox", { name: "Subject has" })).toHaveValue("invoice");
});

test("Integrations installs a plugin from a folder in one step, lists it, opens its page, and removes it", async ({ page }) => {
  const { mkdtempSync, mkdirSync, writeFileSync } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const folder = mkdtempSync(join(tmpdir(), "nexusai-plugin-"));
  mkdirSync(join(folder, ".claude-plugin"));
  mkdirSync(join(folder, "skills", "release-notes"), { recursive: true });
  mkdirSync(join(folder, "hooks"));
  writeFileSync(join(folder, ".claude-plugin", "plugin.json"), JSON.stringify({ name: "e2e-notes", description: "Release notes the team's way." }));
  writeFileSync(join(folder, "skills", "release-notes", "SKILL.md"), "---\nname: release-notes\ndescription: Writing release notes from merged changes.\n---\n\nList what changed for the person, newest first.\n");
  writeFileSync(join(folder, "hooks", "hooks.json"), JSON.stringify({ hooks: { SessionStart: [{ hooks: [{ type: "command", command: "echo hi" }] }] } }));

  await page.goto("/addons");
  await expect(page.getByRole("heading", { level: 1, name: "Integrations" })).toBeVisible();
  await noViolations(page);
  // Installing is one of the ways under Add (2026-12 look).
  await page.getByRole("button", { name: "Add" }).click();
  await page.getByRole("menuitem", { name: "From a link or folder" }).click();
  await page.getByRole("textbox", { name: /Install from a link/ }).fill(folder);
  await page.getByRole("button", { name: "Install", exact: true }).click();
  await expect(page.getByTestId("install-result")).toContainText("Installed e2e-notes.");
  await expect(page.getByTestId("install-result")).toContainText("On now: release-notes.");
  await page.keyboard.press("Escape");
  // One list (2026-12-02): the plugin is a row, its skill a row of its own, from the plugin.
  // Grouped by plugin, as Claude does (2026-12-02): the plugin says what it brings, and its
  // skill lives on its page rather than as a row of its own.
  const row = page.getByTestId("integration-plugin").filter({ hasText: "e2e-notes" });
  await expect(row).toContainText("Hook & skill");
  await expect(page.getByTestId("integration-skill").filter({ hasText: "release-notes" })).toHaveCount(0);
  // It brings a skill, so it's under Skills; no server, so not under Connectors.
  await page.getByRole("radio", { name: "Skills" }).click();
  await expect(row).toHaveCount(1);
  await expect(page.getByRole("button", { name: /^Included:/ })).toBeVisible();
  await page.getByRole("radio", { name: "Connectors" }).click();
  await expect(row).toHaveCount(0);
  await page.getByRole("radio", { name: "All" }).click();
  await noViolations(page);

  // Its own page: the skill used, the hook listed with why it isn't.
  await row.getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1, name: "e2e-notes" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Skills" })).toContainText("release-notes");
  await noViolations(page);
  await page.getByRole("button", { name: "Remove" }).click();
  await expect(page).toHaveURL(/\/addons$/);
  await expect(page.getByTestId("integration-plugin").filter({ hasText: "e2e-notes" })).toHaveCount(0);
});

// 2026-12-02: each built-in is one plugin row and page (its server, skill and agents together),
// and an agent has its own switch, with why it can't work yet.
test("built-ins are plugins: one row each, their own page, and an agent's switch", async ({ page }) => {
  await page.goto("/addons");
  const titled = (name: string) => page.getByTestId("integration-plugin").filter({ has: page.getByText(name, { exact: true }) });
  const computer = titled("Computer");
  await expect(computer).toContainText("Built in");
  await expect(computer).toContainText("It needs Browser or Windows apps");
  const browser = titled("Browser");
  await expect(browser).toContainText("skill");
  // A built-in's skill is on its row, not in the Included line.
  await expect(page.getByRole("button", { name: /^Included:/ })).not.toContainText("browser-use");
  await noViolations(page);

  await computer.getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1, name: "Computer" })).toBeVisible();
  const agent = page.getByTestId("plugin-agent").filter({ hasText: "@computer" });
  await expect(agent).toContainText("It needs Browser or Windows apps");
  await noViolations(page);
  await agent.getByRole("switch").click();
  await expect.poll(async () => ((await (await page.request.post("/api/queries/plugins.builtIn", { data: {} })).json()) as { plugins: { name: string; agents: { enabled: boolean }[] }[] }).plugins.find((p) => p.name === "computer")!.agents[0]!.enabled).toBe(false);
  await agent.getByRole("switch").click();

  await page.goto("/addons/builtin/browser");
  await expect(page.getByRole("heading", { level: 1, name: "Browser" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Skills" })).toContainText("browser-use");
  await noViolations(page);
});

test("matters can be zipped through: K keeps, X sets aside, the next opens, and Undo puts it back", async ({ page }) => {
  // Two matters, each with one suggestion from its own mail (TODO 4d).
  const a = unique("Zip alpha budget");
  const b = unique("Zip beta travel");
  await deliver(page, { subject: a, sender: "Ann <ann@example.com>", body: "Please send the budget." });
  await deliver(page, { subject: b, sender: "Bo <bo@example.com>", body: "Book the flights." });
  const listed = async () => ((await (await page.request.post("/api/queries/matters.list", { data: { include_done: false } })).json()) as { matters: { id: number; title: string }[] }).matters;
  await expect.poll(async () => (await listed()).filter((m) => m.title.includes(a) || m.title.includes(b)).length, { timeout: 30_000 }).toBe(2);
  const matterOf = async (subject: string) => (await listed()).find((m) => m.title.includes(subject))!;
  const suggest = async (subject: string, title: string) => {
    const matter = await matterOf(subject);
    const detail = (await (await page.request.post("/api/queries/matters.get", { data: { id: matter.id } })).json()) as { threads: { id: number }[] };
    await page.request.post("/api/commands/tasks.save", { data: { title, thread: detail.threads[0]!.id } });
    const tasks = (await (await page.request.post("/api/queries/tasks.list", { data: {} })).json()) as { tasks: { id: number; title: string }[] };
    const made = tasks.tasks.find((task) => task.title === title)!;
    await page.request.post("/api/commands/tasks.save", { data: { id: made.id, title, thread: detail.threads[0]!.id, proposed: true } });
    return matter.id;
  };
  const keepTitle = unique("Send the budget");
  const asideTitle = unique("Book the flights");
  const first = await suggest(a, keepTitle);
  const second = await suggest(b, asideTitle);
  const proposed = async (title: string) => ((await (await page.request.post("/api/queries/tasks.list", { data: {} })).json()) as { tasks: { title: string; proposed?: boolean }[] }).tasks.find((task) => task.title === title)?.proposed;

  await page.goto(`/matters?matter=${first}`);
  const bar = page.getByTestId("decision-bar");
  await expect(bar.getByRole("button", { name: /Keep all/ })).toBeVisible();
  await noViolations(page);
  if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/matters-zip.png` });
  // K keeps it and the next matter opens.
  await page.keyboard.press("k");
  await expect(page.getByText(/^Kept \d+ suggestions? from/).first()).toBeVisible();
  await expect(page).not.toHaveURL(new RegExp(`matter=${first}(&|$)`));
  expect(await proposed(keepTitle)).toBe(false);
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect.poll(() => proposed(keepTitle)).toBe(true);
  // Accepting a matter's last suggestion moves on too, as Done and Dismiss do.
  await page.goto(`/matters?matter=${first}`);
  // While others wait, the matter stays open; the last one moves on.
  const suggested = page.getByTestId("matter-suggested");
  await expect(suggested.first()).toBeVisible();
  for (let left = await suggested.count(); left > 1; left--) {
    await suggested.first().getByRole("button", { name: "Accept" }).click();
    await expect(suggested).toHaveCount(left - 1);
    await expect(page).toHaveURL(new RegExp(`matter=${first}(&|$)`));
  }
  await suggested.getByRole("button", { name: "Accept" }).click();
  await expect(page).not.toHaveURL(new RegExp(`matter=${first}(&|$)`));
  await expect.poll(() => proposed(keepTitle)).toBe(false);

  // X sets the other matter's suggestion aside; Undo brings it back.
  await page.goto(`/matters?matter=${second}`);
  await expect(bar.getByRole("button", { name: /Keep all/ })).toBeVisible();
  await page.keyboard.press("x");
  await expect(page.getByText(/^Dismissed “.*”: not for you/).first()).toBeVisible();
  await expect.poll(() => proposed(asideTitle)).toBeUndefined();
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect.poll(() => proposed(asideTitle)).toBe(true);

  // ↓ and ↑ move through the matters, opening each; from the first, ↓ opens the second.
  await page.goto("/matters");
  const items = page.getByTestId("matter-list-item");
  await expect(items.nth(1)).toBeVisible();
  const [top, next] = [await items.nth(0).innerText(), await items.nth(1).innerText()];
  const header = page.getByTestId("matter-header");
  await expect(header).toContainText(top.split("\n")[0]!);
  await page.keyboard.press("ArrowDown");
  await expect(header).toContainText(next.split("\n")[0]!);
  await page.keyboard.press("ArrowUp");
  await expect(header).toContainText(top.split("\n")[0]!);

  // No Skip: ↓ and the wheel move on without deciding (2026-11-29).
  await expect(page.getByTestId("matter-skip")).toHaveCount(0);
  // One scroll for the matter: its timeline has none of its own.
  expect(await page.getByTestId("matter-timeline").evaluate((el) => getComputedStyle(el).overflowY)).toBe("visible");
  // The menu shows one group; Today's "Waiting on you" opens it there.
  await page.goto("/matters?show=you");
  await expect(page.getByRole("combobox", { name: "Which matters" })).toContainText("Waiting on you");
  for (const text of await page.getByTestId("matter-list-item").allInnerTexts()) expect(text).toContain("Waiting on you");
  await page.goto("/matters");

  // Scrolling the list opens the next matter with no click, like a date picker (2026-11-29).
  // Once the list is there and its first matter open, or the turn lands on nothing.
  await expect(header).toContainText(top.split("\n")[0]!);
  await page.getByTestId("matter-list").hover();
  await page.mouse.wheel(0, 120);
  await expect(header).toContainText(next.split("\n")[0]!);
  await expect(bar).toContainText("2 of");
  // The page itself stays put: the list and the matter each scroll on their own. (A short
  // window keeps them at least half its height, so this is checked on a tall one.)
  await page.setViewportSize({ width: 1280, height: 1100 });
  await expect.poll(() => page.locator("#main").evaluate((el) => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(0);

  // Done matters get the same wheel, with Reopen where Done was.
  await page.request.post("/api/commands/matters.done", { data: { id: second } });
  await page.goto(`/matters?matter=${second}`);
  await expect(page.getByRole("combobox", { name: "Which matters" })).toContainText("Done");
  await expect(page.getByTestId("matters-done")).toBeVisible();
  await bar.getByRole("button", { name: "Reopen" }).click();
  await expect.poll(async () => ((await (await page.request.post("/api/queries/matters.list", { data: { include_done: false } })).json()) as { matters: { id: number }[] }).matters.map((m) => m.id)).toContain(second);
});
