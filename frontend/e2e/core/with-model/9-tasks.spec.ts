import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { ask, CONTROL, finished, judged, openCoreHome, people, post, setPreset, settle, shot, signIn } from "../mailbox";
import { findIn } from "../../find";

// Sections 9 and 10 of docs/CORE_FEATURES.md: tasks Posty does, on the fake model and the made-up
// mail server. The model only does what a check says ("use tool …"); finding whose answer a mail
// is, keeping the wait and moving on are the app's own.

interface Row { id: number; title: string; status: string; done_by: string; chat: string | null; ready: number; waiting: number; steps: { id: number; text: string; state: string; result: string }[] }
const taskOf = async (request: APIRequestContext, title: string) => ((await post(request, "/api/queries/tasks.list", { include_done: true })).tasks as Row[]).find((row) => row.title === title)!;
const card = (page: Page, title: string) => page.getByTestId("task-card").filter({ hasText: title });
/** Once it has started: the line down into its own session, and what came back from it. */
const line = (page: Page, title: string) => page.getByTestId("work").filter({ hasText: title });
const back = (page: Page, title: string) => page.getByTestId("work-returned").filter({ hasText: title });
/** The steps behind the title of the session that's open. */
const openSteps = async (page: Page, count: string) => {
  await expect(page.getByTestId("session-count")).toHaveText(count);
  await page.getByTestId("session-steps").click();
};
const row = (page: Page, title: string) => page.getByTestId("todo").filter({ hasText: title });
/** The Tasks page, with the rows a long list folds away. */
const openTasks = async (page: Page, title: string) => {
  await page.goto("/planner");
  const more = page.getByRole("region", { name: "Later" }).getByRole("button", { name: /^\d+ more$/ });
  await expect(row(page, title).or(more).first()).toBeVisible();
  if (!(await row(page, title).count())) await more.click();
};
const step = (page: Page, text: string) => page.getByRole("dialog").getByTestId("task-step").filter({ hasText: text });
const { priya, arjun } = people;
const both = async (page: Page, name: string) => {
  await shot(page, name);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-dark"; });
  await shot(page, `${name}-dark`);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-light"; });
};
const budget = (title: string) => ({
  title,
  done_when: "One table has a number each from Priya and Arjun",
  due: "2031-01-03",
  people: [{ name: priya.name }, { name: arjun.name }],
  steps: [{ text: "Get Priya's number", person: priya.name }, { text: "Get Arjun's number", person: arjun.name }, { text: "Put them in one table" }],
  messages: [{ person: priya.name, subject: title, text: "Hi Priya, could you send me your 2027 budget number by Friday? One total is enough. Thanks" }, { person: arjun.name, subject: title, text: "Hi Arjun, could you send me your 2027 budget number by Friday? Thanks" }],
});
/** Set up in a chat of its own, and its card there. Another Priya Nair writes too (beforeAll), so
 *  the addresses are said, or Posty asks which one. */
const setUp = async (page: Page, title: string) => {
  await ask(page, `Get the budget from ${priya.name} (${priya.address}) and ${arjun.name} (${arjun.address}). use tool propose_task ${JSON.stringify(budget(title))} then say This is how it goes.`);
  await finished(page);
  await expect(card(page, title)).toBeVisible();
};
/** The mail that went out about this, as the mail server has it. */
const sent = async (request: APIRequestContext, title: string) => ((await (await request.get(CONTROL)).json()) as { to: string[]; raw: string }[]).filter((one) => one.raw.includes(`Subject: ${title}`));

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
  await post(request, "/api/commands/mail.sort.skip");
  await post(request, "/api/commands/onboarding.dismissChecklist");
  await setPreset(request, "ask");
  await post(request, CONTROL, { subject: "The other Priya", sender: `${priya.name} <priya@example.com>`, body: "Hello from the other office." });
});

test("PC-28 A task for Posty is set up in the chat as one card, and nothing starts before Start", async ({ page, request }) => {
  const title = "Get the 2027 budget numbers";
  await setUp(page, title);
  const made = card(page, title);
  await expect(made.getByTestId("task-goal")).toHaveText("Done when one table has a number each from Priya and Arjun");
  await expect(made).toContainText("Priya Nair by mail, Arjun Mehta by mail");
  await expect(made).toContainText("When Priya Nair or Arjun Mehta answers");
  await expect(made).toContainText("to nudge anyone quiet");
  await expect(made.getByRole("combobox", { name: "Sending" })).toHaveText("Ask me");
  await expect(made.getByTestId("step-count")).toHaveText("3");
  await expect(made.getByTestId("task-message").first()).toContainText("Ready");
  await made.scrollIntoViewIfNeeded();
  await both(page, "PC-28");
  expect((await taskOf(request, title)).done_by).toBe("me");
  expect(await sent(request, title)).toHaveLength(0);

  // Change starts the sentence; the person finishes it.
  await made.getByRole("button", { name: "Change" }).click();
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toHaveValue(`Change the task ${title}: `);
  await page.getByRole("textbox", { name: "Message the agent" }).fill("");
  await made.getByRole("button", { name: "Start and send 2" }).click();
  await expect(made).toHaveCount(0);
  await expect(line(page, title)).toContainText("Next: nudge anyone quiet");
  // Under way it's one line, which opens the session it's worked on in, and the arrow comes back.
  await line(page, title).getByRole("button").first().click();
  await openSteps(page, "0/3");
  await expect(page.getByTestId("task-step")).toHaveCount(3);
  await page.keyboard.press("Escape");
  await page.getByTestId("work-back").click();
  expect(await taskOf(request, title)).toMatchObject({ done_by: "posty", ready: 0, waiting: 2 });
  await expect.poll(async () => (await sent(request, title)).length, { timeout: 20_000 }).toBe(2);
  await shot(page, "PC-28-started");
});

test("NY-28 An answer by mail finds its task and step by itself", async ({ page, request }) => {
  const title = "Get the 2027 budget numbers";
  const number = (who: string, amount: string) => `use tool update_plan ${JSON.stringify({ steps: [{ text: `Get ${who}'s number`, state: "done", note: amount }] })}`;
  await openTasks(page, title);
  await expect(row(page, title)).toContainText("Waiting for 2");
  // Someone else's mail with the same words changes nothing.
  await post(request, CONTROL, { subject: "Lunch on Friday", sender: `${people.sara.name} <${people.sara.address}>`, body: "Lunch?" });
  await post(request, CONTROL, { subject: `Re: ${title}`, sender: `${arjun.name} <${arjun.address}>`, body: `Mine is 118,000. ${number("Arjun", "118,000")}` });
  await expect(row(page, title)).toContainText("Waiting for 1", { timeout: 30_000 });
  await row(page, title).getByRole("button", { name: title }).click();
  await expect(step(page, "Get Arjun's number")).toHaveAttribute("data-state", "done");
  await expect(step(page, "Get Arjun's number")).toContainText("118,000");
  await expect(step(page, "Get Priya's number")).toHaveAttribute("data-state", "current");
  await both(page, "NY-28");
  await post(request, CONTROL, { subject: `Re: ${title}`, sender: `${priya.name} <${priya.address}>`, body: `240,500. ${number("Priya", "240,500")}` });
  await expect(step(page, "Get Priya's number")).toContainText("240,500", { timeout: 30_000 });
  await expect(page.getByRole("dialog").getByTestId("step-count")).toHaveText("2 of 3");
});

test("NY-27 An opened task shows its steps, the messages under them, one Send, and first what came of it", async ({ page, request }) => {
  const title = `Settle the launch date ${process.env.TRY ?? ""}`.trim();
  await setUp(page, title);
  const { id } = await taskOf(request, title);
  await page.goto(`/planner?task=${id}`);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByTestId("step-count")).toHaveText("3");
  // Closed, it stays closed: the link opened it once.
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL(/\/planner$/);
  await page.goto(`/planner?task=${id}`);

  // A message is changed where it stands, and pressing Send right after sends the new words.
  const first = step(page, "Get Priya's number").getByTestId("task-message");
  await expect(first).toContainText("Ready");
  await both(page, "NY-27");
  await step(page, "Get Arjun's number").getByTestId("task-message").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Don't send" }).click();
  await expect(step(page, "Get Arjun's number").getByTestId("task-message")).toHaveCount(0);
  await first.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Edit" }).click();
  await dialog.getByRole("textbox", { name: "Message to Priya Nair" }).fill("Hi Priya, which day in March suits you?");
  await shot(page, "NY-27-edit");
  await dialog.getByRole("button", { name: "Start and send 1" }).click();
  await expect.poll(async () => (await sent(request, title)).length, { timeout: 20_000 }).toBe(1);
  await expect(first).toContainText("Hi Priya, which day in March suits you?");
  await expect(first).toContainText("Sent");

  // The person ticks what they did, and adds an answer they got another way.
  await step(page, "Get Arjun's number").getByText("Get Arjun's number").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Add the answer" }).click();
  await dialog.getByRole("textbox", { name: "Add the answer" }).fill("12 March");
  await page.keyboard.press("Enter");
  await expect(step(page, "Get Arjun's number")).toContainText("12 March");
  await step(page, "Put them").getByText("Put them").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Add a step" }).click();
  await dialog.getByRole("textbox", { name: "Add a step" }).fill("Tell everyone");
  await page.keyboard.press("Enter");
  await expect(dialog.getByTestId("step-count")).toHaveText("1 of 4");
  await step(page, "Tell everyone").getByText("Tell everyone").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove" }).click();
  await step(page, "Get Priya's number").getByRole("checkbox").click();
  await expect(dialog.getByTestId("step-count")).toHaveText("2 of 3");
  await page.keyboard.press("Escape");
  const { chat } = await taskOf(request, title);
  await page.goto(`/agent/sessions/${chat}?view=full`);
  await settle(page);
  await page.getByRole("textbox", { name: "Message the agent" }).fill(`use tool update_plan ${JSON.stringify({ steps: [{ text: "Put them in one table", state: "done" }] })} then say Both agreed on 12 March.`);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByTestId("session-count")).toHaveText("3/3", { timeout: 20_000 });
  await finished(page);
  await page.goto(`/planner?task=${(await taskOf(request, title)).id}`);
  await expect(dialog.getByTestId("task-result")).toContainText("Both agreed on 12 March.");
  await expect(dialog.getByTestId("step-count")).toHaveText("3 of 3");
  await both(page, "NY-27-done");
});

test("NY-29 A task changes hands midway with nothing lost, and Undo brings a removed one back whole", async ({ page, request }) => {
  const title = "Collect the visitor names";
  await setUp(page, title);
  await card(page, title).getByRole("button", { name: "Start and send 2" }).click();
  await expect(line(page, title)).toBeVisible();
  await openTasks(page, title);
  const pick = async (item: string) => { await row(page, title).click({ button: "right" }); await page.getByRole("menuitem", { name: item, exact: true }).click(); };
  await expect(row(page, title)).toContainText("Waiting for 2");
  await pick("I'll do it");
  await expect(row(page, title)).not.toContainText("Waiting");
  expect(await taskOf(request, title)).toMatchObject({ done_by: "me" });
  await row(page, title).getByRole("button", { name: title }).click();
  await step(page, "Get Priya's number").getByRole("checkbox").click();
  await expect(page.getByRole("dialog").getByTestId("step-count")).toHaveText("1 of 3");
  await page.getByRole("dialog").getByRole("combobox", { name: "Done by" }).click();
  await page.getByRole("option", { name: "Posty" }).click();
  await expect.poll(async () => (await taskOf(request, title)).done_by).toBe("posty");
  // The list of names is still fading out, and it would take the Escape.
  await expect(page.getByRole("listbox")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(row(page, title)).toContainText("Waiting for 1");
  await shot(page, "NY-29");

  const before = await taskOf(request, title);
  await pick("Remove");
  await expect(row(page, title)).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect(row(page, title)).toContainText("Waiting for 1");
  const after = await taskOf(request, title);
  expect({ id: after.id, steps: after.steps }).toEqual({ id: before.id, steps: before.steps });

  // One the person wrote in a line goes to Posty through a chat, which works out what it needs.
  await post(request, "/api/commands/todos.save", { title: "Book the test chamber" });
  await row(page, "Book the test chamber").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Do it for me" }).click();
  await expect(page.getByTestId("user-message")).toContainText("Please do this task for me.");
});

test("PC-29 A message asked for in a chat waits there with Send, and is counted in the top bar", async ({ page, request }) => {
  await ask(page, `use tool send_mail ${JSON.stringify({ to: [priya.address], subject: "Badge for Monday", body: "Hi Priya, can you print my badge for Monday?" })} then say Ready to send.`);
  await finished(page);
  const kept = page.getByTestId("prepared-message");
  await expect(kept).toHaveAttribute("data-state", "ready");
  await expect(kept).toContainText("To Priya Nair");
  await both(page, "PC-29");
  // The chat goes on while it waits.
  await page.getByRole("textbox", { name: "Message the agent" }).fill("And what's the time?");
  await page.getByRole("button", { name: "Send" }).last().click();
  await finished(page);
  const chat = page.url();
  await page.goto("/today");
  await settle(page);
  await page.getByRole("button", { name: /^Approvals/ }).click();
  const queue = page.getByTestId("ready-to-send");
  await expect(queue).toContainText("1 ready");
  await shot(page, "PC-29-top-bar");
  await queue.getByRole("link", { name: /Priya Nair/ }).click();
  await expect(page).toHaveURL(new RegExp(new URL(chat).pathname));
  await kept.getByRole("textbox", { name: "Message to Priya Nair" }).fill("Hi Priya, can you print my badge for Tuesday?");
  await kept.getByRole("button", { name: "Send", exact: true }).click();
  await expect(kept).toHaveAttribute("data-state", "sent");
  await expect(kept).toContainText("Tuesday");
  await expect.poll(async () => (await sent(request, "Badge for Monday")).length, { timeout: 20_000 }).toBe(1);

  await ask(page, `use tool send_mail ${JSON.stringify({ to: [arjun.address], subject: "Old chairs", body: "Do you want the old chairs?" })} then say Ready to send.`);
  await finished(page);
  await page.getByTestId("prepared-message").getByRole("button", { name: "Don't send" }).click();
  await expect(page.getByTestId("prepared-message")).toHaveAttribute("data-state", "dropped");
  expect(await sent(request, "Old chairs")).toHaveLength(0);
});

const SPEND = "What I spent in December";
const dock = (page: Page) => page.getByTestId("assistant-dock");
const inWork = (page: Page, title: string) => page.getByTestId("work-list").getByTestId("work-row").filter({ hasText: title });

test("PC-42 A time you give starts the task by itself, as one line you can step into and back out of", async ({ page, request }) => {
  await setPreset(request, "auto");
  // An hour from now, so it can't come while the check looks.
  const at = new Date(Date.now() + 3_600_000);
  const local = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}-${String(at.getDate()).padStart(2, "0")}T${String(at.getHours()).padStart(2, "0")}:${String(at.getMinutes()).padStart(2, "0")}`;
  await ask(page, `In an hour add up what I spent in December and confirm it with me. use tool propose_task ${JSON.stringify({ title: SPEND, done_when: "You said the total is right", start_at: local, start_words: "In an hour", steps: [{ text: "Add up the receipts" }, { text: "Confirm the total with you", needs: "ok" }] })}`);
  await finished(page);
  const started = line(page, SPEND);
  await expect(started).toHaveAttribute("data-state", "next");
  await expect(started.getByTestId("task-next")).toContainText(/^Starts /);
  await expect(page.getByRole("button", { name: /^Start/ })).toHaveCount(0);
  await both(page, "PC-42");
  // In, with its steps, and back.
  await started.getByRole("button").click();
  await expect(page.getByTestId("chat-title")).toHaveText(SPEND);
  await openSteps(page, "0/2");
  await expect(page.getByTestId("task-step")).toHaveCount(2);
  await both(page, "PC-42-in");
  await page.keyboard.press("Escape");
  await page.getByTestId("work-back").click();
  await expect(page.getByTestId("user-message").first()).toContainText("In an hour");

  // Waiting for its time, it's one row in each place, by its name.
  await page.goto("/agents");
  await expect(inWork(page, SPEND)).toHaveAttribute("data-state", "next");
  await expect(inWork(page, SPEND)).toHaveCount(1);
  await shot(page, "PC-42-work");
  await page.goto("/agent/schedules");
  // Rows go by the time of day, so in the evening it's past the ones that show at first.
  // The search is only there once the list is long.
  await expect(page.getByTestId("wakeup").first()).toBeVisible();
  if (await page.getByRole("button", { name: "Find a routine", exact: true }).count()) await findIn(page, "Find a routine", SPEND);
  await expect(page.getByTestId("wakeup").filter({ hasText: SPEND })).toHaveCount(1);
  await shot(page, "PC-42-routines");
  await openTasks(page, SPEND);
  await expect(row(page, SPEND)).toContainText("Starts ");
  await shot(page, "PC-42-todo");
});

test("PC-43 A step that needs your OK waits for you with what it found, everywhere it's listed, and Confirm finishes it", async ({ page, request }) => {
  const { id } = await taskOf(request, SPEND);
  const { set_up_in: asked } = ((await post(request, "/api/queries/tasks.get", { id })) as { set_up_in: string });
  await page.goto("/agents");
  await inWork(page, SPEND).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Start now" }).click();
  await expect(inWork(page, SPEND)).toHaveAttribute("data-state", "asks", { timeout: 20_000 });
  await expect(inWork(page, SPEND)).toContainText("Confirm the total with you");
  await expect(page.getByRole("link", { name: "Agents", exact: true })).toContainText(/[1-9]/);
  await inWork(page, SPEND).getByRole("button").click();
  await expect(dock(page).getByTestId("chat-title")).toHaveText(SPEND);
  await both(page, "PC-43-work");
  // Its run ended, and it hasn't: the day says where the task is.
  await page.goto("/today");
  const inDay = page.getByTestId("two-days").getByTestId("day-line").filter({ hasText: SPEND });
  const more = page.getByTestId("two-days").getByRole("button", { name: /more/ }).last();
  await expect(page.getByTestId("two-days")).toBeVisible();
  if (!(await inDay.last().isVisible()) && (await more.isVisible())) await more.click();
  await expect(inDay.filter({ hasText: "Waiting on you" })).toBeVisible();
  await expect(inDay.filter({ hasText: "Done" })).toHaveCount(0);
  await inDay.last().scrollIntoViewIfNeeded();
  await both(page, "PC-43-today");
  // Where it was asked for, what it found is under its title, with the two answers.
  await page.goto(`/agent/sessions/${asked}?view=full`);
  await settle(page);
  const waits = back(page, SPEND);
  await expect(waits).toHaveCount(1);
  await expect(waits).toContainText("Posty asks");
  await expect(waits.getByTestId("work-words")).toContainText("6,050");
  await waits.scrollIntoViewIfNeeded();
  await both(page, "PC-43");
  // Change is said in its own chat; nothing is ticked by it.
  await waits.getByRole("button", { name: "Change" }).click();
  await expect(page.getByTestId("chat-title")).toHaveText(SPEND);
  await page.getByTestId("work-back").click();
  await waits.getByRole("button", { name: "Confirm" }).click();
  // The question stays where it was, settled, and the result comes after it.
  await expect(waits).toHaveCount(2, { timeout: 20_000 });
  await expect(waits.first().getByRole("button", { name: "Confirm" })).toHaveCount(0);
  await expect(waits.last()).toHaveAttribute("data-kind", "finished");
  await expect(waits.last()).toContainText("6,050");
  await expect(line(page, SPEND)).toHaveAttribute("data-state", "done");
  const seen = await page.getByRole("log").innerText();
  await page.reload();
  await settle(page);
  await expect(waits).toHaveCount(2);
  // The agent's name comes a moment after its line.
  await expect.poll(() => page.getByRole("log").innerText()).toBe(seen);
  await both(page, "PC-43-done");
  expect((await taskOf(request, SPEND)).status).toBe("done");
  // It ran once.
  await page.goto("/agents");
  await expect(inWork(page, SPEND)).toHaveAttribute("data-state", "done");
  await expect(inWork(page, SPEND)).toHaveCount(1);
});

test("PC-43 when a task asks before a change, Answer in the chat it came from opens it, and Approve lets it go on", async ({ page, request }) => {
  await setPreset(request, "ask", { run_command: "ask" });
  const title = "Order the printer paper";
  await page.goto("/agent/sessions/new?view=full");
  await ask(page, `We're out of paper. use tool propose_task ${JSON.stringify({ title, done_when: "You said the order is right", steps: [{ text: "Count what's left" }, { text: "Confirm the order with you", needs: "ok" }] })}`);
  await finished(page);
  const start = card(page, title).getByRole("button", { name: /^Start/ });
  await expect(start.or(line(page, title)).first()).toBeVisible();
  if (await start.count()) await start.click();
  const waits = back(page, title);
  // Confirm here would tick the step that waits for a yes, and leave the change waiting.
  await expect(waits.getByRole("button", { name: "Answer" })).toBeVisible({ timeout: 20_000 });
  await expect(waits.getByRole("button", { name: "Confirm" })).toHaveCount(0);
  await waits.scrollIntoViewIfNeeded();
  await both(page, "PC-43-approval");
  await waits.getByRole("button", { name: "Answer" }).click();
  await expect(page.getByTestId("chat-title")).toHaveText(title);
  const approval = page.getByTestId("approval");
  await expect(approval).toContainText("echo from-the-agent");
  expect((await taskOf(request, title)).steps.map((one) => one.state)).toEqual(["done", "pending"]);
  await approval.getByRole("button", { name: "Allow once" }).click();
  await expect(page.getByRole("log")).toContainText("5 reams are in the basket.", { timeout: 20_000 });
  // Then the step's own yes is asked for, and Confirm finishes it.
  await page.getByTestId("work-back").click();
  await expect(waits.last()).toContainText("5 reams are in the basket.");
  await waits.last().getByRole("button", { name: "Confirm" }).click();
  await expect(line(page, title)).toHaveAttribute("data-state", "done", { timeout: 20_000 });
  expect((await taskOf(request, title)).status).toBe("done");
});

test("PC-45 a task that ends with nothing to read says so where it comes back", async ({ page, request }) => {
  await setPreset(request, "auto");
  const title = "Clear the desk";
  const local = new Date(Date.now() + 3 * 3600_000 - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
  await page.goto("/agent?view=full");
  await ask(page, `Later. use tool propose_task ${JSON.stringify({ title, done_when: "It's clear", start_at: local, start_words: "Later", steps: [{ text: "Clear it" }] })} then say Set for later.`);
  await finished(page);
  // The person did it themselves before it started.
  const task = await taskOf(request, title);
  await post(request, "/api/commands/tasks.step", { task: task.id, id: task.steps[0]!.id, done: true });
  await expect(back(page, title)).toHaveCount(1, { timeout: 20_000 });
  await expect(back(page, title)).toContainText("No report");
  await shot(page, "PC-45-no-report");
});

test("PC-45 a question with choices asked in a session is answered in the chat it was started from", async ({ page, request }) => {
  await setPreset(request, "auto");
  const title = "Which printer to buy";
  await page.goto("/agent/sessions/new?view=full");
  await ask(page, `Find me a printer. use tool propose_task ${JSON.stringify({ title, done_when: "One is picked", steps: [{ text: "Pick a printer" }] })}`);
  const asks = back(page, title);
  await expect(asks).toContainText("Posty asks", { timeout: 20_000 });
  await expect(asks.getByTestId("question-card")).toContainText("Which size do you need?");
  // Said once: the line it started with doesn't say it again.
  await expect(line(page, title)).not.toContainText("Posty asks");
  await page.reload();
  await settle(page);
  await both(page, "PC-45-question");
  await asks.getByRole("radio", { name: "A3" }).click();
  await expect(asks).toHaveCount(2, { timeout: 20_000 });
  await expect(asks.first().getByTestId("answered-question")).toContainText("A3");
  await expect(asks.last()).toContainText("Buy the small A3 one.");
  await expect(line(page, title)).toHaveAttribute("data-state", "done");
  await both(page, "PC-45-answered");
  // The same where it was asked.
  await line(page, title).getByRole("button").click();
  await expect(page.getByTestId("answered-question")).toContainText("A3");
});

test("PC-44 A wake-up on its own is enough for something short, and waits under Up next", async ({ page, request }) => {
  await setPreset(request, "auto");
  await ask(page, "In 45 minutes: Say hi to me");
  await expect(page.getByTestId("wakeup-marker")).toContainText("Say hi to me");
  await expect(page.getByTestId("task-card")).toHaveCount(0);
  await page.goto("/agents");
  const list = page.getByTestId("work-list");
  await expect(inWork(page, "Say hi to me")).toHaveAttribute("data-state", "next");
  // A folded group stays folded, with how many it has.
  await list.getByRole("button", { name: /^Up next/ }).click();
  await expect(inWork(page, "Say hi to me")).toHaveCount(0);
  await page.reload();
  await expect(list.getByRole("button", { name: /^Up next/ })).toBeVisible();
  await expect(inWork(page, "Say hi to me")).toHaveCount(0);
  await list.getByRole("button", { name: /^Up next/ }).click();
  await expect(inWork(page, "Say hi to me")).toHaveCount(1);
});

test("PC-46 A task's own chat says what set Posty going, and its steps count the same everywhere", async ({ page, request }) => {
  const title = "Refund for the cancelled trip";
  await setPreset(request, "ask");
  const steps = [{ text: "Ask for the refund status", person: priya.name }, { text: "Ask who to escalate to", person: priya.name }, { text: "Check the refund came" }];
  await ask(page, `Follow up the refund with ${priya.name} (${priya.address}). use tool propose_task ${JSON.stringify({ title, done_when: "The refund came", people: [{ name: priya.name }], steps, messages: [{ person: priya.name, subject: title, text: "Hi Priya, where is the refund?" }] })}`);
  await card(page, title).getByRole("button", { name: "Start and send 1" }).click();
  await line(page, title).getByRole("button").first().click();
  await expect(page.getByTestId("session-count")).toHaveText("0/3");
  const plan = { steps: [{ text: steps[0]!.text, state: "done", note: "45 to 60 working days" }, { text: steps[1]!.text, state: "in_progress" }, { text: steps[2]!.text, state: "pending" }] };
  await post(request, CONTROL, { subject: `Re: ${title}`, sender: `${priya.name} <${priya.address}>`, body: `It takes 45 to 60 working days. use tool update_plan ${JSON.stringify(plan)}` });
  // What came is a line of its own, with its time, above what Posty did about it.
  await expect(page.getByTestId("wakeup-marker").filter({ hasText: "Priya Nair replied" })).toContainText(/\d+:\d\d/, { timeout: 30_000 });
  await expect(page.getByTestId("trigger-cause").filter({ hasText: "New reply" })).toHaveCount(1);
  await finished(page);
  await openSteps(page, "1/3");
  await expect(page.getByTestId("task-step").first()).toHaveAttribute("data-state", "done");
  await expect(page.getByTestId("task-step").nth(1)).toHaveAttribute("data-state", "current");
  await shot(page, "PC-46-steps");
  await page.keyboard.press("Escape");
  await page.reload();
  await settle(page);
  await expect(page.getByTestId("wakeup-marker").filter({ hasText: "Priya Nair replied" })).toHaveCount(1);
  await both(page, "PC-46");
});

test("NY-30 On its matter, a task opens from its words, and is marked done from its circle or menu, with Undo", async ({ page, request }) => {
  const subject = "Trip refund papers";
  const title = "Chase the trip refund";
  await setPreset(request, "ask");
  await judged(request, { subject }, { status: "waiting_on_you", importance: "high" });
  const matter = async () => ((await post(request, "/api/queries/matters.brief")).needs_you as { id: number; title: string }[]).find((one) => one.title.includes(subject))?.id;
  await expect.poll(matter, { timeout: 20_000 }).toBeTruthy();
  const id = (await matter())!;
  await ask(page, `Chase it with ${priya.name} (${priya.address}). use tool propose_task ${JSON.stringify({ title, done_when: "The refund came", matter: id, people: [{ name: priya.name }], steps: [{ text: "Ask for the refund", person: priya.name }], messages: [{ person: priya.name, subject: title, text: "Hi Priya, where is it?" }] })}`);
  await card(page, title).getByRole("button", { name: "Start and send 1" }).click();
  await expect(line(page, title)).toBeVisible();
  await page.goto(`/matters?matter=${id}`);
  const task = page.getByRole("region", { name: "Suggested" }).getByRole("link", { name: title });
  await expect(task).toBeVisible();
  // Posty is doing it, so there is no circle to press by mistake.
  await expect(page.getByRole("main").getByRole("checkbox", { name: new RegExp(title) })).toHaveCount(0);
  await shot(page, "NY-30");
  await task.click();
  await expect(page.getByRole("dialog")).toContainText("Ask for the refund");
  expect((await taskOf(request, title)).status).not.toBe("done");
  await page.goto(`/matters?matter=${id}`);
  await task.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Done", exact: true }).click();
  await expect.poll(async () => (await taskOf(request, title)).status).toBe("done");
  // When more is open in the matter, it asks about that first. Left open, Undo is still there.
  await page.addLocatorHandler(page.getByRole("dialog"), () => page.keyboard.press("Escape"));
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect.poll(async () => (await taskOf(request, title)).status).not.toBe("done");
});
