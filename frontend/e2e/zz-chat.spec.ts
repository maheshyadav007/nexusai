import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { IMAP_PORT, MAIL_CONTROL, SMTP_PORT } from "./ports";

const CONTROL = MAIL_CONTROL;
const USER = "tester@example.com";
const unique = (word: string) => `${word} ${Date.now()}${Math.floor(Math.random() * 1000)}`;

const noViolations = async (page: Page) => {
  // Cards fade in, and contrast can't be judged halfway through.
  await page.waitForTimeout(300);
  const { violations } = await new AxeBuilder({ page }).exclude("iframe").analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
};

const openFresh = async (page: Page) => {
  // "New session" opens in the side panel now; these tests read the full session page.
  const created = await page.request.post("/api/commands/session.create", { data: { title: "Chat" } });
  const { id } = (await created.json()) as { id: string };
  // A session opens in the side panel unless the full page is asked for.
  await page.goto(`/agent/sessions/${id}?view=full`);
  await expect(page.getByTestId("session-status")).toBeVisible();
};

const say = async (page: Page, text: string) => {
  await page.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
};

test.describe.configure({ mode: "serial" });

let permissions: Record<string, unknown> = {};

test.beforeAll(async ({ request }) => {
  await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/NexusAI` } });
  await request.post("/api/commands/onboarding.finish", { data: {} });
  // Auto / YOLO is the default (2026-12-01). These tests check the asking itself, which needs Ask.
  permissions = await (await request.post("/api/queries/permissions.get", { data: {} })).json();
  await request.post("/api/commands/permissions.save", { data: { ...permissions, yolo: false, tools: { ...(permissions.tools as Record<string, string>), run_command: "ask" } } });
  await request.post("/api/commands/models.login.start", { data: {} });
  await expect
    .poll(async () => ((await (await request.post("/api/queries/models.status", { data: {} })).json()) as { connected: boolean }).connected, { timeout: 20_000 })
    .toBe(true);
  await request.post("/api/commands/models.select", { data: { model: "gpt-best" } });
  await request.post("/api/commands/mail.accounts.save", {
    data: {
      name: "chat",
      password: "test-password",
      profile: { label: "Chat", imap: { host: "127.0.0.1", port: IMAP_PORT, secure: false }, smtp: { host: "127.0.0.1", port: SMTP_PORT, secure: false }, auth: { type: "password", user: USER }, mailboxes: ["INBOX"] },
    },
  });
  await expect
    .poll(async () => ((await (await request.post("/api/queries/mail.status", { data: {} })).json()) as { state: string }).state, { timeout: 20_000 })
    .toBe("live");
});

test.afterAll(async ({ request }) => {
  await request.post("/api/commands/permissions.save", { data: permissions });
  await request.post("/api/commands/mail.accounts.remove", { data: { name: "chat" } });
  await request.post("/api/commands/models.disconnect", { data: {} });
});

test("a question appears as choices in the chat, and picking one carries on", async ({ page }) => {
  await openFresh(page);
  await say(page, "ask me something");
  // The session page's own card; a waiting question is also shown outside the page.
  const card = page.getByRole("main").getByTestId("question-card");
  await expect(card).toContainText("Which day works?");
  await expect(page.getByTestId("session-status")).toContainText("Waiting");
  await noViolations(page);
  await card.getByRole("radio", { name: "Tuesday" }).click();
  await expect(page.getByTestId("answered-question")).toContainText("Tuesday");
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await expect(page.getByTestId("agent-message")).toContainText("Tool said: They answered: Tuesday");
});

test("an instruction said in chat is saved at once, with Undo and See all", async ({ page }) => {
  await openFresh(page);
  await say(page, "From now on, put deadlines first in my brief.");
  const line = page.getByRole("note").filter({ hasText: "Saved for your brief" });
  await expect(line).toContainText("Deadlines first");
  await noViolations(page);
  await line.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("note").filter({ hasText: "Undone for your brief" })).toBeVisible();
  await page.getByRole("note").getByRole("link", { name: "See all" }).click();
  await expect(page.getByRole("table", { name: "Memory" }).or(page.getByText("Nothing remembered yet"))).toBeVisible();
  // Undone, it no longer applies, so it isn't among the active rows.
  await expect(page.getByTestId("memory-row").filter({ hasText: "Deadlines first" })).toHaveCount(0);
});

test("while asked, the message box answers it instead of hanging", async ({ page }) => {
  await openFresh(page);
  await say(page, "ask me something");
  await expect(page.getByTestId("question-card")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toHaveAttribute("placeholder", "Type your answer");
  await say(page, "Whenever suits");
  await expect(page.getByTestId("agent-message")).toContainText("They answered: Whenever suits");
});

test("several choices wait for Continue, and a reload doesn't lose the question", async ({ page }) => {
  await openFresh(page);
  await say(page, "ask me something with several answers");
  await expect(page.getByTestId("question-card")).toBeVisible();
  await page.reload();
  const card = page.getByTestId("question-card");
  await card.getByRole("checkbox", { name: "Monday" }).click();
  await card.getByRole("checkbox", { name: "Tuesday" }).click();
  await expect(page.getByTestId("answered-question")).toHaveCount(0);
  await card.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByTestId("answered-question")).toContainText("Monday, Tuesday");
});

test("a reply shows formatted, with copy, a time and clickable next steps", async ({ page }) => {
  await openFresh(page);
  await say(page, "offer next steps");
  const reply = page.getByTestId("agent-message");
  await expect(reply.locator("strong")).toHaveText("answer");
  await expect(reply).not.toContainText("followups");
  await expect(reply.getByRole("button", { name: "Copy" })).toHaveCount(1);
  await expect(reply.locator("time")).toHaveCount(1);
  const rows = page.getByRole("list", { name: "Suggested next steps" });
  await expect(rows.getByRole("button")).toHaveCount(2);
  await noViolations(page);
  await rows.getByRole("button", { name: "Tell me more" }).click();
  await expect(page.getByTestId("user-message").last()).toContainText("Tell me more");
  // They stay, so the earlier choices can still be read and used.
  await expect(page.getByRole("list", { name: "Suggested next steps" }).first()).toContainText("Tell me more");
});

test("a chat answer is a run on Posty's page, and the run view shows the prompt it was sent", async ({ page }) => {
  await openFresh(page);
  const asked = unique("offer next steps");
  await say(page, asked);
  await expect(page.getByTestId("agent-message").last()).toBeVisible();
  await page.goto("/agent/session");
  await page.getByRole("tab", { name: "Runs" }).click();
  const run = page.getByTestId("agent-run").filter({ hasText: asked });
  await expect(run).toHaveCount(1);
  await run.click();
  const view = page.getByTestId("run-view");
  await view.getByRole("button", { name: "Prompt" }).click();
  await expect(view).toContainText(asked);
  await noViolations(page);

  // "What it was fed" on the answer opens the same run on its own page.
  await openFresh(page);
  await say(page, asked);
  const answer = page.getByTestId("agent-message").last();
  await answer.hover();
  await answer.getByRole("button", { name: "What it was fed" }).click();
  await expect(page).toHaveURL(/\/run\/\d+$/);
  await expect(page.getByRole("heading", { level: 1, name: "What it was fed" })).toBeVisible();
  await page.getByTestId("run-view").getByRole("button", { name: "Prompt" }).click();
  await expect(page.getByTestId("run-view")).toContainText(asked);
  await noViolations(page);
});

test("a message can be copied, and Edit puts it back in the box as a new message", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await openFresh(page);
  await say(page, "Hello first");
  await expect(page.getByTestId("agent-message")).toContainText("Hello from");
  await say(page, "Hello second");
  await expect(page.getByTestId("agent-message")).toHaveCount(2);
  const mine = page.getByTestId("user-message").first();
  await mine.hover();
  await mine.getByRole("button", { name: "Copy" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe("Hello first");
  await mine.getByRole("button", { name: "Edit" }).click();
  const box = page.getByRole("textbox", { name: "Message the agent" });
  await expect(box).toHaveValue("Hello first");
  await expect(box).toBeFocused();
  await box.fill("Hello edited");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("user-message")).toHaveCount(3);
  await expect(page.getByTestId("user-message").last()).toContainText("Hello edited");
  await expect(page.getByTestId("agent-message")).toHaveCount(3);
  await page.reload();
  await expect(page.getByTestId("user-message")).toHaveCount(3);
});

test("the message box starts at two lines and grows", async ({ page }) => {
  await openFresh(page);
  const box = page.getByRole("textbox", { name: "Message the agent" });
  const empty = (await box.boundingBox())?.height ?? 0;
  const line = await box.evaluate((node) => Number.parseFloat(getComputedStyle(node).lineHeight));
  expect(empty).toBeGreaterThanOrEqual(line * 2);
  await box.fill("one\ntwo\nthree\nfour\nfive");
  expect((await box.boundingBox())?.height ?? 0).toBeGreaterThan(empty);
});

test("an answer can be tried again, and both answers stay", async ({ page }) => {
  await openFresh(page);
  await say(page, "Hello version");
  const answer = page.getByTestId("agent-message");
  await expect(answer).toContainText("Hello from");
  await expect(answer.getByRole("button", { name: "Copy" })).toHaveCount(1);
  await answer.hover();
  await answer.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByTestId("versions")).toContainText("2/2");
  await expect(page.getByTestId("user-message")).toHaveCount(1);
  await answer.hover();
  await answer.getByRole("button", { name: "Previous answer" }).click();
  await expect(page.getByTestId("versions")).toContainText("1/2");
  await page.reload();
  await expect(page.getByTestId("versions")).toContainText("1/2");
});

test("an answer can be rated, and the rating stays", async ({ page }) => {
  await openFresh(page);
  await say(page, "Hello rating");
  const answer = page.getByTestId("agent-message");
  await expect(answer).toContainText("Hello from");
  await answer.hover();
  await answer.getByRole("button", { name: "Good answer" }).click();
  await expect(answer.getByRole("button", { name: "Good answer" })).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(page.getByTestId("agent-message").getByRole("button", { name: "Good answer" })).toHaveAttribute("aria-pressed", "true");
});

test("each chat can use its own model and thinking, and the list opens where it fits", async ({ page }) => {
  await openFresh(page);
  const picker = page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" });
  const opener = await picker.boundingBox();
  await picker.click();
  const list = page.getByRole("dialog", { name: "Model for this chat" });
  await expect(list).toBeVisible();
  const opened = await list.boundingBox();
  // The box sits at the bottom of the screen, so the list has to open upward.
  expect((opened?.y ?? 0) + (opened?.height ?? 0)).toBeLessThanOrEqual(opener?.y ?? 0);
  await page.getByTestId("model-option").nth(1).click();
  await expect(picker).not.toContainText("(default)");
  await page.reload();
  await expect(page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" })).not.toContainText("(default)");
});

test("files can be attached from the box, and the chat carries them", async ({ page }) => {
  await openFresh(page);
  await page.getByTestId("attach").click();
  await page.getByTestId("attach-input").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("Plain words") });
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("context-chip")).toContainText("notes");
  await expect(page.getByTestId("context-chip")).not.toContainText("Reading");
  await say(page, "Hello attached");
  await expect(page.getByTestId("agent-message")).toContainText("Hello from");
  await expect(page.getByTestId("context-chip")).toHaveCount(0);
});

test("work folds behind a thinking line that opens to each step", async ({ page }) => {
  await openFresh(page);
  await say(page, "run a command");
  const approval = page.getByTestId("approval");
  await expect(approval).toBeVisible();
  await noViolations(page);
  await approval.getByRole("button", { name: "Allow once" }).click();
  await expect(page.getByTestId("agent-message")).toContainText("Tool said:");
  const thinking = page.getByTestId("thinking");
  await expect(thinking).toContainText("1 step");
  await expect(page.getByTestId("tool-call")).toHaveCount(0);
  await thinking.getByRole("button").first().click();
  await expect(page.getByTestId("tool-call")).toContainText("Ran command");
});

test("a reminder asked for is set, and shows as a card that links to it", async ({ page }) => {
  await openFresh(page);
  // Reminders are Posty's own work now, done in its run.
  await say(page, "remind me to call");
  const card = page.getByTestId("result-card");
  await expect(card).toContainText("Call the vendor");
  await card.getByRole("link", { name: "Open Tasks" }).click();
  await expect(page.getByTestId("todo").filter({ hasText: "Call the vendor" })).toBeVisible();
  await expect(page.getByTestId("todo").filter({ hasText: "Call the vendor" }).getByRole("button", { name: /^Keep/ })).toHaveCount(0);
});

test("a hand-over is one quiet line that opens that agent's chat, with a way back", async ({ page }) => {
  await openFresh(page);
  await say(page, "hand the filing over");
  const line = page.getByTestId("work");
  await expect(line).toContainText("Mail agent");
  await expect(line).toContainText("File last week's PLM mail under PLM");
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await expect(line).not.toContainText(/#\d+/);
  await noViolations(page);
  // A click goes into that agent's chat; back goes up to this one.
  const here = page.url();
  await line.getByRole("button").click();
  await expect(page.getByTestId("chat-agent")).toHaveText("Mail agent");
  await expect(page.getByTestId("work-said").first()).toContainText("File last week's PLM mail under PLM");
  await noViolations(page);
  await page.getByTestId("work-back").click();
  await expect(page).toHaveURL(here);
});

test("sending mail shows the mail itself, and nothing goes without a yes", async ({ page }) => {
  await openFresh(page);
  await say(page, "send an email");
  const card = page.getByTestId("prepared-message");
  await expect(card).toContainText("sam@example.com");
  await expect(card.getByRole("textbox", { name: /^Message to/ })).toHaveValue("Here they are.");
  await noViolations(page);
  await card.getByRole("button", { name: "Don't send" }).click();
  await expect(card).toHaveAttribute("data-state", "dropped");
  const sent = (await (await page.request.get(CONTROL)).json()) as { raw: string }[];
  expect(sent.filter((item) => item.raw.includes("Here they are."))).toEqual([]);
});

test("many requests at once are one decision, and one can be left out", async ({ page, request }) => {
  const current = await (await request.post("/api/queries/permissions.get", { data: {} })).json();
  await request.post("/api/commands/permissions.save", { data: { ...current, tools: { ...current.tools, create_tasks: "ask" } } });
  await openFresh(page);
  // Tasks are Posty's own work now, done in its run.
  await say(page, "add three tasks");
  const group = page.getByTestId("approval-group");
  await expect(group).toContainText("3 requests");
  await expect(page.getByTestId("approval")).toHaveCount(0);
  await noViolations(page);
  await group.getByRole("checkbox", { name: "Second task" }).click();
  await group.getByRole("button", { name: "Allow 2" }).click();
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await page.goto("/planner");
  await expect(page.getByTestId("todo").filter({ hasText: "First task" })).toBeVisible();
  await expect(page.getByTestId("todo").filter({ hasText: "Third task" })).toBeVisible();
  await expect(page.getByTestId("todo").filter({ hasText: "Second task" })).toHaveCount(0);

  await openFresh(page);
  await say(page, "add three tasks");
  await page.getByTestId("approval-group").getByRole("button", { name: "Other choice" }).click();
  await page.getByRole("menuitem", { name: "Always allow" }).click();
  await page.getByTestId("approval-group").getByRole("button", { name: "Always allow" }).click();
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await expect(page.getByTestId("approval-group")).toHaveCount(0);
  await request.post("/api/commands/permissions.save", { data: current });
});

test("the chat follows you around, minimizes to a pill, and remembers", async ({ page }) => {
  await page.goto("/today");
  await page.getByTestId("assistant-pill").click();
  const dock = page.getByTestId("assistant-dock");
  await expect(dock).toBeVisible();
  // The dock reopens the last chat; an earlier test may have left one, so start afresh.
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await noViolations(page);
  // The new chat has no starter buttons (2026-12 look): the tip line suggests, and the box is typed in.
  await dock.getByRole("textbox", { name: "Message the agent" }).fill("Set a reminder for me");
  await dock.getByRole("textbox", { name: "Message the agent" }).press("Enter");
  await expect(dock.getByTestId("user-message")).toContainText("Set a reminder for me");
  await expect(dock.getByTestId("agent-message")).toBeVisible();

  await page.goto("/mail/all");
  await expect(page.getByTestId("assistant-dock").getByTestId("user-message")).toContainText("Set a reminder for me");
  await page.getByRole("button", { name: "Minimize" }).click();
  await expect(page.getByTestId("assistant-dock")).toHaveCount(0);
  await expect(page.getByTestId("assistant-pill")).toBeVisible();
  await page.reload();
  await expect(page.getByTestId("assistant-pill")).toBeVisible();
});

test("an agent's chat never comes back by itself: a new chat does", async ({ page }) => {
  // Saved before the app starts, as a left-open chat is.
  await page.addInitScript(() => localStorage.setItem("nexusai.assistant", JSON.stringify({ open: true, session: "mail-agent" })));
  const looked = page.waitForResponse("**/api/queries/session.get");
  await page.goto("/today");
  await looked;
  await expect(page.getByTestId("assistant-dock").getByTestId("conversation-switcher")).toContainText("New chat");
});

test("a long chat opened from the pill shows its last line, with nothing left to scroll", async ({ page }) => {
  // It opened a line short of the bottom, behind the message box (2026-12-05).
  await page.setViewportSize({ width: 1280, height: 560 });
  await page.goto("/today");
  await page.getByTestId("assistant-pill").click();
  const dock = page.getByTestId("assistant-dock");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  const box = dock.getByRole("textbox", { name: "Message the agent" });
  for (const words of ["First question", "Second question", "Third question", "Fourth question"]) {
    await box.fill(words);
    await box.press("Enter");
    await expect(dock.getByTestId("user-message").filter({ hasText: words })).toBeVisible();
    await expect(dock.getByTestId("agent-message")).toHaveCount(["First question", "Second question", "Third question", "Fourth question"].indexOf(words) + 1);
  }
  const log = dock.getByRole("log");
  await expect.poll(() => log.evaluate((el) => el.scrollHeight > el.clientHeight)).toBe(true);
  await page.getByRole("button", { name: "Minimize" }).click();
  await page.getByTestId("assistant-pill").click();
  await expect.poll(() => page.getByTestId("assistant-dock").getByRole("log").evaluate((el) => Math.round(el.scrollHeight - el.scrollTop - el.clientHeight))).toBe(0);
});

test("what an agent asks elsewhere pops up at the bottom right, and opens the chat", async ({ page, request }) => {
  await page.goto("/mail/all");
  await expect(page.getByTestId("assistant-pill")).toBeVisible();
  const session = ((await (await request.post("/api/commands/session.create", { data: { title: "Elsewhere" } })).json()) as { id: string }).id;
  void request.post("/api/sessions/chat", { data: { id: session, text: "ask me something" } }).catch(() => undefined);
  const toast = page.getByTestId("agent-toast").filter({ hasText: "Which day works?" });
  await expect(toast).toBeVisible({ timeout: 15_000 });
  // At the screen's own edge, with no gap left for a chat that isn't showing.
  const box = await toast.boundingBox();
  expect((box?.x ?? 0) + (box?.width ?? 0)).toBeGreaterThan((page.viewportSize()?.width ?? 0) - 40);
  await noViolations(page);
  // A count of what's waiting; how many depends on what earlier tests left.
  await expect(page.getByRole("link", { name: "Sessions" })).toContainText(/[1-9]/);
  await toast.getByRole("button", { name: "Answer" }).click();
  await expect(page.getByTestId("assistant-dock").getByTestId("question-card")).toContainText("Which day works?");
  await page.getByTestId("assistant-dock").getByRole("radio", { name: "Monday" }).click();
  await expect(page.getByTestId("assistant-dock").getByTestId("answered-question")).toContainText("Monday");
  await page.getByRole("button", { name: "Minimize" }).click();
});

test("a session waiting on you is first in the list and says so at the top", async ({ page, request }) => {
  const session = ((await (await request.post("/api/commands/session.create", { data: { title: "Waiting one" } })).json()) as { id: string }).id;
  void request.post("/api/sessions/chat", { data: { id: session, text: "ask me something" } }).catch(() => undefined);
  await page.goto("/agent/sessions");
  const group = page.getByRole("region", { name: "Waiting on you" });
  await expect(group.getByTestId("session-row").filter({ hasText: "Waiting one" })).toBeVisible({ timeout: 15_000 });
  await noViolations(page);
  // It opens beside the list, in the side panel, and says it's waiting at the top.
  await group.getByTestId("session-row").filter({ hasText: "Waiting one" }).click();
  const dock = page.getByTestId("assistant-dock");
  const current = dock.getByTestId("conversation-switcher");
  await expect(current).toContainText("Waiting one");
  // The switcher puts it first, under what's waiting on the person.
  await current.click();
  const waiting = page.getByRole("dialog", { name: "Switch conversation" }).getByRole("group", { name: "Waiting on you" }).getByTestId("conversation-option").filter({ hasText: "Waiting one" });
  await expect(waiting).toContainText("Your answer");
  await noViolations(page);
  await page.keyboard.press("Escape");
  await dock.getByTestId("question-card").getByRole("radio", { name: "Monday" }).click();
  await expect(dock.getByTestId("answered-question")).toContainText("Monday");
});

test("agents' chats live on the Agents page, not in Sessions, and the picker leaves them out", async ({ page }) => {
  const own = unique("Mine");
  await page.request.post("/api/commands/session.create", { data: { title: own } });
  await page.goto("/agent/sessions");
  await expect(page.getByTestId("session-row").filter({ hasText: own })).toBeVisible();
  await expect(page.getByTestId("session-row").filter({ hasText: "Mail agent" })).toHaveCount(0);
  await noViolations(page);
  // The Mail agent's own chat is always there, on the Agents page's tab.
  await page.goto("/agents?tab=chats");
  await expect(page.getByTestId("work-list").getByTestId("work-row").filter({ hasText: "Mail agent" }).first()).toBeVisible();
  await noViolations(page);
  // The chat's picker offers the person's own chats and a way to the rest.
  await page.getByTestId("assistant-pill").or(page.getByTestId("assistant-dock")).first().click();
  const dock = page.getByTestId("assistant-dock");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await expect(dock.getByTestId("conversation-switcher")).toContainText("New chat");
  await dock.getByTestId("conversation-switcher").click();
  const picker = page.getByRole("dialog", { name: "Switch conversation" });
  await expect(picker.getByTestId("conversation-option").filter({ hasText: own })).toBeVisible();
  await expect(picker.getByTestId("conversation-option").filter({ hasText: "Mail agent" })).toHaveCount(0);
  await picker.getByTestId("all-sessions").click();
  await expect(page).toHaveURL(/\/agent\/sessions$/);
});

test("new mail appears live in the Mail agent's chat, as a message and a judgement", async ({ page }) => {
  await page.goto("/agent/sessions/mail-agent");
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toBeVisible();
  const subject = unique("Live trigger");
  await page.request.post(CONTROL, { data: { subject, body: "Please review." } });
  const message = page.getByTestId("user-message").filter({ hasText: subject });
  await expect(message).toContainText("Triage it.", { timeout: 20_000 });
  await expect(message.getByTestId("trigger-cause")).toContainText("New mail");
  await expect(page.getByTestId("triage-card").last()).toBeVisible();
  await noViolations(page);
  // An agent's chat is its own: what's written there goes to it (2026-12-26, no lock any more).
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toHaveAttribute("placeholder", "Message Mail agent");
});

test("Today leads with the day; the app speaks there only when something of its own needs fixing", async ({ page }) => {
  await page.goto("/today");
  await expect(page.getByRole("heading", { name: /^Good (morning|afternoon|evening)/ })).toBeVisible();
  // No counts beside the title (2026-12 look): they're in the sidebar, the shield and the bell.
  await expect(page.getByTestId("today-stat")).toHaveCount(0);
  await expect(page.getByTestId("today-brief")).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Ask the agent to do something" })).toHaveCount(0);
  // No status line and no count of filed mail: those live in the Cockpit and the sidebar.
  await expect(page.getByTestId("today-status")).toHaveCount(0);
  await expect(page.getByText(/automated messages? filed/)).toHaveCount(0);
  // A problem says so, with the way to fix it.
  await page.route("**/api/queries/cockpit.view", async (route) => {
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, health: [...real.health, { id: "mail", label: "Mail", state: "problem", detail: "Stopped coming in at 9:12 AM", link: "/connectors?connector=email" }] } });
  });
  await page.reload();
  // It's behind the top bar's problem icon, never in the letter (2026-12-25).
  await expect(page.getByRole("main")).not.toContainText("Stopped coming in at 9:12 AM");
  await page.getByTestId("problems").click();
  const problem = page.getByTestId("problem").filter({ hasText: "Stopped coming in at 9:12 AM" });
  await expect(problem).toContainText("Mail");
  await problem.getByRole("link", { name: "Fix it" }).click();
  // Connectors moved into Settings › Mail; the old link still opens the email account there.
  await expect(page).toHaveURL(/\/connectors\?connector=email$/);
});

test("the Cockpit shows health, what's running and what happened", async ({ page }) => {
  const subject = unique("Cockpit");
  // The Cockpit is Back office › Overview now (2026-12 look); its old address still gets there.
  await page.goto("/cockpit");
  await expect(page.getByRole("heading", { level: 1, name: "Back office" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");
  const health = page.getByRole("button", { name: "Health", exact: true });
  if ((await health.getAttribute("aria-expanded")) !== "true") await health.click();
  await expect(page.getByTestId("health-mail")).toContainText("Mail");
  await page.request.post(CONTROL, { data: { subject, body: "Please review." } });
  await expect(page.getByTestId("cockpit-event").filter({ hasText: `New mail: ${subject}` })).toBeVisible({ timeout: 20_000 });
  await page.getByRole("radio", { name: "Problems" }).click();
  await expect(page.getByTestId("cockpit-event").filter({ hasText: subject })).toHaveCount(0);
  await noViolations(page);
});

test("a trigger can be added from the Schedules page, and runs in its own chat", async ({ page }) => {
  await page.goto("/agent/schedules");
  const title = unique("Watch");
  const drawer = page.getByRole("dialog");
  await page.getByRole("button", { name: "New schedule" }).click();
  await drawer.getByRole("radio", { name: "Something happening" }).click();
  await drawer.getByRole("textbox", { name: "Trigger name" }).fill(title);
  await drawer.getByRole("textbox", { name: "What should the agent do then?" }).fill("Hello from the trigger");
  await drawer.getByRole("button", { name: "Add trigger" }).click();
  // The person's own trigger is a routine like any other (2026-12-02).
  const row = page.getByTestId("routine").filter({ hasText: title });
  await expect(row).toBeVisible();
  // What reads new mail comes with the app, and is there once: one switch, one row.
  await expect(page.getByRole("region", { name: "Built in" }).getByRole("listitem").filter({ hasText: /When mail comes/ })).toHaveCount(1);
  await noViolations(page);
  await row.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Pause" }).click();
  await expect(page.getByRole("region", { name: "Paused" })).toContainText(title);
});

test("the Mail agent's timing and how much a chat remembers are set in Back office", async ({ page }) => {
  // Moved to the Mail agent's page, Settings (2026-12-13); the old address still gets there.
  await page.goto("/settings?section=mail-agent");
  await expect(page).toHaveURL(/\/agent\/mail\?tab=settings$/);
  await expect(page.getByRole("tab", { name: "Settings", selected: true })).toBeVisible();
  await page.getByRole("button", { name: "Run now" }).click();
  await expect(page.getByText(/Nothing new|is running/).first()).toBeVisible();
  await page.goto("/settings?section=context");
  await expect(page.getByTestId("context-settings").getByRole("combobox").first()).toContainText("Keep the latest messages");
});

test("mail has folders, a reading pane, and categories people make", async ({ page }) => {
  // Not "invoice": a rule an earlier test wrote files those in Finance, and an email has one folder.
  const subject = unique("Billing statement");
  await page.goto("/mail/all");
  await page.request.post(CONTROL, { data: { subject, body: "Your statement is ready.", sender: "Billing <billing@vendor.example>" } });
  const row = page.getByTestId("thread-row").filter({ hasText: subject });
  await expect(row).toBeVisible({ timeout: 15_000 });
  await noViolations(page);
  await row.getByRole("link").click();
  await expect(page).toHaveURL(/\/mail\/all\/\d+$/);
  // The list stays beside what's being read.
  await expect(page.getByTestId("thread-row").filter({ hasText: subject })).toBeVisible();
  await expect(page.getByRole("heading", { name: subject })).toBeVisible();
  await noViolations(page);

  await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Read by Posty", exact: true }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "New folder" }).click();
  const dialog = page.getByRole("dialog", { name: "New folder" });
  await noViolations(page);
  // One rule line, on who it's from; the footer says how many move (FO-10 steps).
  await dialog.getByRole("combobox", { name: "Condition" }).first().click();
  await page.getByRole("option", { name: "From", exact: true }).click();
  await dialog.getByRole("textbox", { name: "From", exact: true }).fill("billing@vendor.example");
  await dialog.getByRole("textbox", { name: "From", exact: true }).press("Enter");
  await dialog.getByRole("button", { name: "Next" }).click();
  await expect(dialog.getByRole("checkbox", { name: /^Move \d+ now$/ })).toBeVisible({ timeout: 10_000 });
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("textbox", { name: "Name" }).fill("Invoices");
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  // A new folder is in its home's menu, which opens on hover (2026-12 look).
  const menu = page.getByRole("dialog", { name: "Read by Posty and its folders" });
  await expect(async () => {
    await page.mouse.move(700, 400);
    await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name: "Read by Posty", exact: true }).hover();
    await expect(menu).toBeVisible({ timeout: 1_000 });
  }).toPass();
  const link = menu.getByRole("link", { name: "Invoices" });
  await expect(link).toBeVisible();
  await link.click();
  await expect(page.getByRole("heading", { name: "Invoices" })).toBeVisible();
  await expect(page.getByTestId("thread-row").filter({ hasText: subject })).toBeVisible();
  await page.goto("/mail/priority");
  await expect(page.getByTestId("thread-row").filter({ hasText: subject })).toBeVisible();

  // Renaming in Settings, under Folders, carries the mail with it, and the sidebar follows from the event alone.
  await page.goto("/mail/folders");
  const category = page.getByTestId("folder-row").filter({ hasText: "Invoices" });
  await expect(category).toBeVisible();
  await noViolations(page);
  let asked = 0;
  await page.route("**/api/queries/categories.list", (route) => {
    asked += 1;
    return route.continue();
  });
  await category.hover();
  await category.getByRole("button", { name: "Edit Invoices" }).click();
  const edit = page.getByRole("dialog", { name: "Edit folder" });
  await edit.getByRole("textbox", { name: "Name" }).fill("Bills");
  await edit.getByRole("button", { name: "Save", exact: true }).click();
  await expect(edit).toHaveCount(0);
  // The home's menu has the new name and not the old (2026-12 look: folders are in it).
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const folders = page.getByRole("dialog", { name: "Read by Posty and its folders" });
  await nav.getByRole("link", { name: "Read by Posty", exact: true }).hover();
  await expect(folders.getByRole("link", { name: "Bills" })).toBeVisible();
  await expect(folders.getByRole("link", { name: "Invoices" })).toHaveCount(0);
  expect(asked).toBe(0);
  await page.goto("/mail/category/Bills");
  await expect(page.getByTestId("thread-row").filter({ hasText: subject })).toBeVisible();
});

test("counts in the sidebar change the moment mail moves, without asking the server", async ({ page, request }) => {
  await request.post("/api/commands/categories.save", { data: { name: "Moved here" } });
  await page.goto("/mail/all");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(page.getByTestId("thread-row").first()).toBeVisible();
  // Made by the person, it's listed though empty, in its home's menu (2026-12 look).
  const home = nav.getByTestId("nav-home-reads").getByRole("link", { name: "Read by Posty", exact: true });
  const moved = page.getByRole("dialog", { name: "Read by Posty and its folders" }).getByRole("link", { name: "Moved here" });
  await home.hover();
  await expect(moved).toHaveCount(1);
  await expect(moved).not.toContainText("1");
  let asked = 0;
  await page.route("**/api/queries/categories.list", (route) => {
    asked += 1;
    return route.continue();
  });
  const threads = (await (await request.post("/api/queries/threads.list", { data: { folder: "all" } })).json()) as { threads: { id: number; unread_count: number }[] };
  const thread = threads.threads[0];
  await request.post("/api/commands/thread.setRead", { data: { id: thread?.id, read: false } });
  await request.post("/api/commands/thread.setCategory", { data: { id: thread?.id, category: "Moved here" } });
  await home.hover();
  await expect(moved).toContainText("1");
  expect(asked).toBe(0);
});

test("the chat sits attached on the right, beside the page, and keeps the conversation", async ({ page }) => {
  await page.goto("/today");
  await page.getByTestId("assistant-pill").click();
  const dock = page.getByTestId("assistant-dock");
  // Floating was retired: the chat is always attached beside the page.
  await expect(dock).toHaveAttribute("data-pinned", "true");
  // Exact: on a new chat the conversation picker reads "New chat" too.
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  // The new chat has no starter buttons (2026-12 look): the tip line suggests, and the box is typed in.
  await dock.getByRole("textbox", { name: "Message the agent" }).fill("Set a reminder for me");
  await dock.getByRole("textbox", { name: "Message the agent" }).press("Enter");
  await expect(dock.getByTestId("agent-message")).toBeVisible();
  const session = dock.getByTestId("conversation-switcher");
  const title = await session.textContent();
  await expect(session).toHaveText(title ?? "");
  // The same conversation, still on screen rather than loaded again.
  await expect(dock.getByTestId("agent-message")).toBeVisible();
  // The page moves over rather than sitting underneath, and the two meet as one sheet (2026-11-30):
  // the page ends where the chat starts, with no gap and the same top and bottom.
  await expect(dock).toHaveAttribute("data-sheet-joined", "true");
  await expect.poll(async () => {
    const main = await page.locator("main").boundingBox();
    const chat = await dock.boundingBox();
    return main && chat ? Math.abs(main.x + main.width - chat.x) <= 1 && Math.abs(main.y - chat.y) <= 1 && Math.abs(main.y + main.height - (chat.y + chat.height)) <= 1 : false;
  }).toBe(true);
  await noViolations(page);
  await page.reload();
  await expect(page.getByTestId("assistant-dock")).toHaveAttribute("data-pinned", "true");
  await expect(page.getByTestId("assistant-dock").getByTestId("conversation-switcher")).toHaveText(title ?? "");
  await page.getByRole("button", { name: "Minimize" }).click();
});

test("a chat opened just as its answer ends shows the answer", async ({ page }) => {
  await openFresh(page);
  await say(page, "Say hello");
  const answer = page.getByTestId("agent-message").last();
  await expect(answer).toContainText("Hello from gpt-best");
  // Read while the run was still open, so without its answer, and over by the time it's joined.
  let early = true;
  await page.route("**/api/queries/session.get", async (route) => {
    const response = await route.fetch();
    const view = await response.json();
    if (early) Object.assign(view, { active: true, messages: view.messages.filter((message: { role: string }) => message.role === "user") });
    await route.fulfill({ response, json: view });
  });
  await page.route("**/api/sessions/chat/*/stream", async (route) => {
    early = false;
    await route.continue();
  });
  await page.reload();
  await expect(page.getByTestId("user-message")).toContainText("Say hello");
  await expect(answer).toContainText("Hello from gpt-best");
});
