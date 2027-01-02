import AxeBuilder from "@axe-core/playwright";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { MODEL } from "./ports";

const FAKE = `${MODEL}/__sent`;

const noViolations = async (page: Page) => {
  // Cards fade in, and contrast can't be judged halfway through.
  await page.waitForTimeout(300);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
};

// A new chat on its own page. The session itself starts with the first message.
const newSession = async (page: Page) => {
  await page.goto("/agent/sessions/new?view=full");
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toBeVisible();
};

const SESSION_PAGE = /\/agent\/sessions\/[0-9a-f]{32}\?view=full$/;

const say = async (page: Page, text: string) => {
  await page.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
};

const connect = async (request: APIRequestContext) => {
  await request.post("/api/commands/models.login.start", { data: {} });
  await expect
    .poll(async () => ((await (await request.post("/api/queries/models.status", { data: {} })).json()) as { connected: boolean }).connected, { timeout: 20_000 })
    .toBe(true);
  await request.post("/api/commands/models.select", { data: { model: "gpt-best" } });
};

test.describe.configure({ mode: "serial" });

let permissions: Record<string, unknown> = {};

test.beforeAll(async ({ request }) => {
  await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/NexusAI` } });
  await request.post("/api/commands/onboarding.finish", { data: {} });
  // Auto / YOLO is the default (2026-12-01). These tests check the asking itself, which needs Ask.
  permissions = await (await request.post("/api/queries/permissions.get", { data: {} })).json();
  await request.post("/api/commands/permissions.save", { data: { ...permissions, yolo: false, tools: { ...(permissions.tools as Record<string, string>), run_command: "ask" } } });
  await connect(request);
});

test.afterAll(async ({ request }) => {
  await request.post("/api/commands/permissions.save", { data: permissions });
  await request.post("/api/commands/models.disconnect", { data: {} });
});

// 2026-12-02: full screen has the panel's switcher, and /new and New chat stay full screen.
test("full screen switches chats and starts a new one without leaving full screen", async ({ page }) => {
  await newSession(page);
  await say(page, "First of two");
  await expect(page).toHaveURL(SESSION_PAGE);
  const first = page.url();
  await expect(page.getByTestId("conversation-switcher")).toContainText("First of two");

  const box = page.getByRole("textbox", { name: "Message the agent" });
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await box.fill("/new");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/agent\/sessions\/new\?view=full$/);
  await expect(page.getByTestId("conversation-switcher")).toContainText("New chat");

  await page.getByTestId("conversation-switcher").click();
  // Only the switcher's rows: the status pill at the top also says "First of two is ready" once it answers.
  await page.getByTestId(/^conversation-(option|new)$/).filter({ hasText: "First of two" }).first().click();
  await expect(page).toHaveURL(first);
  await expect(page.getByTestId("user-message")).toContainText("First of two");
});

// 2026-12-02: what the person sends goes to the top, and nothing scrolls while the answer comes.
test("a sent message slides to the top of the chat", async ({ page }) => {
  await newSession(page);
  await say(page, "Opening message");
  await expect(page).toHaveURL(SESSION_PAGE);
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await say(page, "Second message");
  await expect(page.getByTestId("agent-message")).toHaveCount(2);
  const log = page.getByRole("log");
  const sent = page.getByTestId("user-message").filter({ hasText: "Second message" });
  await expect
    .poll(async () => ((await sent.boundingBox())?.y ?? 0) - ((await log.boundingBox())?.y ?? 0))
    .toBeLessThan(40);
});

// 2026-12-02: the answer writes below like an endless page; the chat never follows it.
test("a long answer streams below without scrolling the chat", async ({ page }) => {
  await newSession(page);
  await say(page, "Opening message");
  await expect(page).toHaveURL(SESSION_PAGE);
  await expect(page.getByTestId("session-status")).toContainText("Done");
  const log = page.getByRole("log");
  await say(page, "Give me a long answer");
  const sent = page.getByTestId("user-message").filter({ hasText: "Give me a long answer" });
  await expect
    .poll(async () => ((await sent.boundingBox())?.y ?? 0) - ((await log.boundingBox())?.y ?? 0))
    .toBeLessThan(40);
  // The slide to the top is smooth; read where it came to rest.
  await page.waitForTimeout(400);
  const settled = await log.evaluate((box) => box.scrollTop);
  await expect(page.getByTestId("agent-message").last()).toContainText("Line 59.");
  // Grown well past the screen, and still exactly where the person left it.
  expect(await log.evaluate((box) => box.scrollHeight - box.clientHeight)).toBeGreaterThan(settled + 200);
  expect(await log.evaluate((box) => box.scrollTop)).toBe(settled);
  await expect(page.getByRole("button", { name: /Go to the latest/ })).toBeVisible();
});

// 2026-12-02: with developer options on, an answer's model calls can be copied as the server sent them.
test("developer options copy a reply exactly as the model sent it", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.request.post("/api/commands/settings.update", { data: { developer_options: true } });
  try {
    await newSession(page);
    await say(page, "Raw please");
    const reply = page.getByTestId("agent-message");
    await expect(reply).toContainText("Hello from gpt-best");
    await expect(page.getByTestId("session-status")).toContainText("Done");
    await reply.hover();
    await reply.getByRole("button", { name: "Copy raw reply" }).click();
    // It asks the app for the reply first, then copies.
    await expect(reply.getByRole("button", { name: "Copied" })).toBeVisible();
    const copied = await page.evaluate(() => navigator.clipboard.readText());
    expect(copied).toMatch(/^--- model call 1 of 1 · gpt-best · done/);
    expect(copied).toContain("Hello from gpt-best");
  } finally {
    await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
  }
  // Off, the button isn't there.
  await page.reload();
  await page.getByTestId("agent-message").hover();
  await expect(page.getByRole("button", { name: "Copy raw reply" })).toHaveCount(0);
});

// 2026-12-02: Settings opened from the full chat was taken as the page to dock back to, so Dock
// opened Settings, and closing it went back to the full chat.
test("docking the full chat after opening Settings goes back to the page, not Settings", async ({ page }) => {
  await page.goto("/today");
  await newSession(page);
  await say(page, "Dock me");
  await expect(page).toHaveURL(SESSION_PAGE);
  await page.getByTestId("account-menu-trigger").click();
  await page.getByRole("menuitem", { name: "Settings", exact: true }).click();
  const settings = page.getByRole("dialog", { name: "Settings" });
  await expect(settings).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(settings).toHaveCount(0);
  await expect(page).toHaveURL(SESSION_PAGE);

  await page.getByRole("button", { name: "Attach to right panel" }).click();
  await expect(page).toHaveURL(/\/today$/);
  await expect(settings).toHaveCount(0);
  await expect(page.getByTestId("assistant-dock")).toBeVisible();
  await expect(page.getByTestId("assistant-dock").getByTestId("user-message")).toContainText("Dock me");
});

test("a reply streams in, and the session is kept", async ({ page }) => {
  await newSession(page);
  await noViolations(page);
  await say(page, "Hello there");
  await expect(page).toHaveURL(SESSION_PAGE);
  const reply = page.getByTestId("agent-message");
  await expect(reply).toContainText("Hello from gpt-best");
  await expect(page.getByTestId("session-status")).toContainText("Done");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Hello there");
  await noViolations(page);

  await page.reload();
  await expect(page.getByTestId("user-message")).toContainText("Hello there");
  await expect(page.getByTestId("agent-message")).toContainText("Hello from gpt-best");

  await page.goto("/agent/sessions");
  // One line per chat since 2026-12-06: what was asked, and when, with no reply under it.
  const row = page.getByTestId("session-row").filter({ hasText: "Hello there" });
  await expect(row).toHaveAttribute("data-state", "done");
  await noViolations(page);
});

test("sensitive values stay on this computer, and the final prompt shows both versions", async ({ page }) => {
  await newSession(page);
  const secret = "kim.j@samsung.com";
  await say(page, `Please write to ${secret}`);
  await expect(page.getByTestId("agent-message")).toContainText("Hello from");
  const sent = JSON.stringify(await (await page.request.get(FAKE)).json());
  expect(sent).not.toContain(secret);
  expect(sent).toContain("<EMAIL_");
  await expect(page.getByTestId("user-message")).toContainText(secret);

  // /prompt opens it, from the same / list as everything else the chat does. It's a developer
  // option, so they're turned on first.
  await page.request.post("/api/commands/settings.update", { data: { developer_options: true } });
  await page.reload();
  const box = page.getByRole("textbox", { name: "Message the agent" });
  await box.fill("/prom");
  await page.getByRole("option", { name: /\/prompt/ }).click();
  const task = page.getByTestId("prompt-layer").filter({ hasText: "Task content" });
  await expect(task).not.toContainText(secret);
  await expect(page.getByTestId("prompt-layer").first()).toContainText("System prompt");
  await page.getByRole("button", { name: "Show real values" }).click();
  await expect(task).toContainText(secret);
  // Off again, so later tests see the app as people do.
  await page.request.post("/api/commands/settings.update", { data: { developer_options: false } });
});

test("a command waits for approval in the session, then runs and finishes", async ({ page }) => {
  await newSession(page);
  await say(page, "please run a command");
  const approval = page.getByTestId("approval");
  await expect(approval).toContainText("Prove commands work");
  await expect(approval).toContainText("echo from-the-agent");
  await expect(page.getByTestId("session-status")).toContainText("Waiting for you");
  await noViolations(page);

  await approval.getByRole("button", { name: "Allow once" }).click();
  await expect(page.getByTestId("agent-message").last()).toContainText("Tool said: from-the-agent");
  await page.getByTestId("thinking").getByRole("button").first().click();
  await expect(page.getByTestId("tool-call")).toContainText("Ran command");
  await expect(page.getByTestId("session-status")).toContainText("Done");
});

test("approvals can be answered from the top bar, and a denied command never runs", async ({ page }) => {
  await newSession(page);
  await say(page, "please run a command");
  await expect(page.getByTestId("approval")).toBeVisible();

  await page.goto("/today");
  // The shield holds everything waiting for the person: approvals, questions and suggestions.
  // Named by what it shows: the word and its count (2026-12 look).
  await page.getByRole("button", { name: /^Approvals\s*\d+$/ }).click();
  const waiting = page.getByRole("dialog", { name: "Approvals" });
  await expect(waiting.getByRole("button", { name: "Deny" })).toBeVisible();
  await noViolations(page);
  // Today shows the same approval, so this answers the one in the top bar's list.
  await waiting.getByRole("button", { name: "Deny" }).click();
  await expect(waiting.getByRole("button", { name: "Deny" })).toHaveCount(0);

  await page.goto("/agent/sessions");
  // Agent chats are listed first now, so pick this conversation by what was said.
  await page.getByTestId("session-row").filter({ hasText: "please run a command" }).first().click();
  await expect(page.getByTestId("agent-message").last()).toContainText("Tool said: The person declined this.");
  await page.getByTestId("thinking").getByRole("button").first().click();
  await expect(page.getByTestId("tool-call")).toContainText("Declined");
});

test("reloading in the middle of a reply reconnects, and nothing is lost", async ({ page }) => {
  await newSession(page);
  await say(page, "a slow answer please");
  await expect(page.getByTestId("agent-message")).toContainText("word3", { timeout: 10_000 });
  await page.reload();
  // Back straight away, with what was already said, and it keeps coming.
  await expect(page.getByTestId("agent-message")).toContainText("word0 word1 word2", { timeout: 5_000 });
  await expect(page.getByTestId("agent-message")).toContainText("word29", { timeout: 15_000 });
  await expect(page.getByTestId("session-status")).toContainText("Done");
  const text = await page.getByTestId("agent-message").innerText();
  expect(text.match(/word0 /g)).toHaveLength(1);
});

test("leaving and coming back while it works shows the live reply", async ({ page }) => {
  await newSession(page);
  await say(page, "another slow answer");
  await expect(page).toHaveURL(SESSION_PAGE);
  const url = page.url();
  await expect(page.getByTestId("agent-message")).toContainText("word1", { timeout: 10_000 });
  await page.goto("/today");
  await page.goto(url);
  await expect(page.getByTestId("agent-message")).toContainText("word29", { timeout: 15_000 });
});

test("stop ends the work, and the session can carry on", async ({ page }) => {
  await newSession(page);
  await say(page, "slow one to stop");
  await expect(page.getByTestId("agent-message")).toContainText("word1", { timeout: 10_000 });
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await expect(page.getByTestId("session-status")).toContainText("Stopped", { timeout: 10_000 });
  const text = await page.getByTestId("agent-message").innerText();
  expect(text).not.toContain("word29");
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  await say(page, "Hello again");
  await expect(page.getByTestId("agent-message").last()).toContainText("Hello from");
});
