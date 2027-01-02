import { execFileSync } from "node:child_process";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openCoreHome, post, settle, shot } from "../mailbox";

// Section 10 of docs/CORE_FEATURES.md: wake-ups in a chat, on the fake model
// (backend/tests/fake_chatgpt.py: "In 90 minutes: …" sets one).

interface WakeUp { id: number; purpose: string; status: string; turn: number | null }

const wakeups = async (request: APIRequestContext, session: string) => (await post(request, "/api/queries/wakeups.list", { session })).wakeups as WakeUp[];
const status = (request: APIRequestContext, session: string, purpose: string) => expect.poll(async () => (await wakeups(request, session)).find((one) => one.purpose === purpose)?.status, { timeout: 20_000 });
const marker = (page: Page, purpose: string) => page.getByTestId("wakeup-marker").filter({ hasText: purpose });
const say = async (page: Page, text: string) => {
  await page.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
};
const newChat = async (page: Page, request: APIRequestContext, title: string) => {
  const { id } = (await post(request, "/api/commands/session.create", { title })) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
  return id;
};
const set = async (page: Page, minutes: number, purpose: string) => {
  await say(page, `In ${minutes} minutes: ${purpose}`);
  await expect(marker(page, purpose)).toHaveAttribute("data-status", "waiting");
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
};
/** Its line, opened. */
const open = (page: Page, purpose: string) => marker(page, purpose).getByRole("button").first().click();
/** As if the app had been closed until this long after its time; the clock then looks again. */
const comesDue = async (request: APIRequestContext, session: string, purpose: string, minutesAgo: number) => {
  const id = (await wakeups(request, session)).find((one) => one.purpose === purpose)!.id;
  const home = process.env.E2E_HOME!;
  execFileSync("uv", ["run", "--quiet", "python", "tests/age_wakeup.py", `${home}/Core`, String(id), String(minutesAgo)], { cwd: "../backend", env: { ...process.env, VIRTUAL_ENV: "", NEXUSAI_SECRETS_TEST_FILE: `${home}/secrets.json` } });
  return id;
};
const pokeClock = async (request: APIRequestContext, other: number) => {
  await post(request, "/api/commands/wakeups.cancel", { id: other });
  await post(request, "/api/commands/wakeups.undo", { id: other });
};
const both = async (page: Page, name: string) => {
  await shot(page, name);
  const theme = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-dark"; });
  await shot(page, `${name}-dark`);
  await page.evaluate((before) => { document.documentElement.dataset.theme = before; }, theme);
};

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  const connected = async () => (await post(request, "/api/queries/models.status")).connected;
  if (!(await connected())) await post(request, "/api/commands/models.login.start");
  await expect.poll(connected, { timeout: 20_000 }).toBe(true);
  await post(request, "/api/commands/models.select", { model: "gpt-best" });
});

test("PC-12 Posty carries on in the same chat at the time set, once; late ones say so and a busy chat comes first", async ({ page, request }) => {
  const chat = await newChat(page, request, "Supplier review");
  const [onTime, late, spare, held] = ["Notes for the supplier review", "Check if the pilot build passed", "See if anyone answered about the venue", "Look at the samples again"] as const;
  for (const [minutes, purpose] of [[90, onTime], [120, late], [3000, spare], [200, held]] as const) await set(page, minutes, purpose);
  const other = (await wakeups(request, chat)).find((one) => one.purpose === spare)!.id;

  await comesDue(request, chat, onTime, 1);
  await pokeClock(request, other);
  await status(request, chat, onTime).toBe("done");
  // The open chat shows it by itself: once, where it ran, with its answer below and nothing to press.
  const ran = marker(page, onTime);
  await expect(ran).toHaveAttribute("data-status", "done");
  await expect(ran).toHaveCount(1);
  await expect(ran).not.toContainText("ran late");
  await expect(ran.getByTestId("trigger-cause")).toHaveText(/^Wake-up · .*\d+:\d\d/);
  await expect(ran.getByRole("button")).toHaveCount(0);
  await expect(page.getByTestId("agent-message").last()).toContainText("Hello from gpt-best");
  await expect(page.getByTestId("user-message").filter({ hasText: onTime })).toHaveCount(1); // what was asked, not the wake-up

  await comesDue(request, chat, late, 180);
  await pokeClock(request, other);
  await status(request, chat, late).toBe("done");
  await expect(marker(page, late)).toContainText(/ran late, .*\d{1,2}:\d{2}/);

  // Due while the chat is busy: it waits, says so, then goes next.
  await say(page, "Take a slow look at it");
  await expect(page.getByTestId("agent-message").last()).toContainText("word1");
  await comesDue(request, chat, held, 1);
  await pokeClock(request, other);
  await expect(marker(page, held)).toContainText("Waiting to start");
  await open(page, held);
  await expect(marker(page, held).getByRole("button", { name: /^Cancel/ })).toBeVisible();
  await marker(page, held).scrollIntoViewIfNeeded();
  await both(page, "PC-12-queued");
  await status(request, chat, held).toBe("done");
  await expect(marker(page, held)).toHaveAttribute("data-status", "done");
  await marker(page, late).scrollIntoViewIfNeeded();
  await both(page, "PC-12");

  // Opened again it's the same, and each ran once.
  await page.reload();
  await settle(page);
  for (const purpose of [onTime, late, held]) await expect(marker(page, purpose)).toHaveCount(1);
  const turns = (await wakeups(request, chat)).filter((one) => one.turn !== null).map((one) => one.turn);
  expect(new Set(turns).size).toBe(3);
});

test("PC-13 A wake-up's marker: time, purpose, Cancel with Undo, one line when scrolled past, and Missed with Run now", async ({ page, request }) => {
  const chat = await newChat(page, request, "Supplier notes");
  const [notes, build, venue] = ["Notes for the supplier review", "Check if the pilot build passed", "See if anyone answered about the venue"] as const;
  const line = page.getByTestId("wakeups-waiting");
  await set(page, 2, notes);
  await expect(marker(page, notes)).toContainText(/starts .*\d{1,2}:\d{2}/);
  await expect(line).toHaveCount(0);
  await post(request, "/api/commands/wakeups.cancel", { id: (await wakeups(request, chat))[0]!.id });
  await expect(marker(page, notes)).toContainText("Cancelled");

  // Cancel and Undo, from the screen.
  await set(page, 2880, build);
  await expect(marker(page, build)).toContainText(/starts [A-Z][a-z]{2} \d{1,2}:\d{2}/);
  await expect(marker(page, build).getByRole("button", { name: /^Cancel/ })).toHaveCount(0);
  await open(page, build);
  await marker(page, build).getByRole("button", { name: /^Cancel/ }).click();
  await expect(marker(page, build)).toContainText("Cancelled");
  await status(request, chat, build).toBe("cancelled");
  await both(page, "PC-13-cancelled");
  await marker(page, build).getByRole("button", { name: /^Undo/ }).click();
  await expect(marker(page, build)).not.toContainText("Cancelled");
  await status(request, chat, build).toBe("waiting");
  await open(page, build);

  await set(page, 4320, venue);
  await set(page, 90, "Ask Alder Parts for the new price list");
  await both(page, "PC-13");

  // Scrolled past: one line above the box, which opens to all of them, each with a cross.
  await say(page, "Give me a long answer");
  await expect(page.getByTestId("agent-message").last()).toContainText("Line 59", { timeout: 20_000 });
  await page.getByRole("log").evaluate((log) => log.scrollTo({ top: log.scrollHeight }));
  await expect(line).toHaveText("3 waiting");
  await both(page, "PC-13-line");
  await line.getByRole("button", { name: "3 waiting" }).click();
  await expect(line.getByRole("listitem")).toHaveCount(3);
  await both(page, "PC-13-line-open");
  await line.getByRole("button", { name: `Cancel: ${venue}` }).click();
  await expect(line).toContainText("2 waiting");
  await status(request, chat, venue).toBe("cancelled");
  // Back where they are, the line goes.
  await marker(page, "Ask Alder Parts").evaluate((mark) => mark.scrollIntoView({ block: "end" }));
  await expect(marker(page, build)).toBeInViewport();
  await expect(line).toHaveCount(0);

  // Missed by more than a day: it says so and waits for Run now.
  const other = (await wakeups(request, chat)).find((one) => one.purpose.startsWith("Ask Alder"))!.id;
  await comesDue(request, chat, build, 3 * 1440);
  await pokeClock(request, other);
  const missed = marker(page, build);
  await expect(missed).toContainText("Missed");
  await expect(missed).toContainText(/[A-Z][a-z]{2} .*, \d{1,2}:\d{2}/);
  await both(page, "PC-13-missed");
  await missed.getByRole("button", { name: /^Run now/ }).click();
  await status(request, chat, build).toBe("done");
  await expect(missed).toContainText("ran late");
  await expect(missed).toHaveCount(1);

  // Undo after its time has passed is refused, and nothing runs.
  const gone = await comesDue(request, chat, venue, 5);
  const refused = await request.post("/api/commands/wakeups.undo", { data: { id: gone } });
  expect(refused.status()).toBe(409);
  expect((await refused.json()).message).toContain("has passed");
  await status(request, chat, venue).toBe("cancelled");

  // In the side panel too.
  await page.goto("/mail/all");
  await settle(page);
  await page.goto("/agent/sessions");
  await page.getByTestId("session-row").filter({ hasText: "Supplier notes" }).click();
  await expect(page.getByTestId("assistant-dock").getByTestId("wakeup-marker").first()).toBeVisible();
  await both(page, "PC-13-panel");

  // A long instruction never stands as the title: Posty's own does, or a short one made from it.
  const report = await newChat(page, request, "Supplier report");
  const orders = "At 11:00 PM today, create a report about Dana based on her emails; explain what the app is all about; summarize how people use AI in 2026; and share some funny trivia. Search the relevant email, then give a concise answer.";
  await say(page, `In 3000 minutes: [Report, app summary, AI trends and trivia] ${orders}`);
  const titled = marker(page, "Report, app summary, AI trends and trivia");
  await expect(titled).toHaveAttribute("data-status", "waiting");
  await expect(titled).not.toContainText("concise answer");
  await both(page, "PC-13-title");
  await titled.getByRole("button", { expanded: false }).click();
  await expect(titled.getByTestId("wakeup-open")).toContainText("concise answer");
  await both(page, "PC-13-title-open");
  await titled.getByRole("button", { expanded: true }).click({ button: "right" });
  await expect(page.getByRole("menuitem")).toHaveText(["Edit", "Run now", "Cancel"]);
  await page.getByRole("menuitem", { name: "Cancel" }).click();
  await expect(titled).toContainText("Cancelled");
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  await say(page, `In 3000 minutes: ${orders}`);
  await expect(marker(page, "Create a report about Dana based on her emails")).toHaveAttribute("data-status", "waiting");
  await post(request, "/api/commands/wakeups.cancel", { id: (await wakeups(request, report)).find((one) => one.purpose === orders && one.status === "waiting")!.id });
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
});

test("PC-49 One wake-up holds a time and a mail to wait for, says both, and runs once at whichever is first", async ({ page, request }) => {
  const chat = await newChat(page, request, "Ana's answer");
  const [purpose, spare] = ["Compare Ana's figures with ours", "Look at the venue list"] as const;
  await say(page, `In 3000 minutes or on mail from ana: ${purpose}`);
  await expect(marker(page, purpose)).toHaveAttribute("data-status", "waiting");
  await expect(marker(page, purpose)).toContainText(/starts .*\d{1,2}:\d{2}( [AP]M)?, or mail from ana/);
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  await set(page, 4000, spare);
  await both(page, "PC-49");
  const id = (await wakeups(request, chat)).find((one) => one.purpose === purpose)!.id;

  // Its page says both, and new words leave both.
  await page.goto(`/agent/schedules/wakeup/${id}`);
  await expect(page.getByRole("main")).toContainText(/Once, .*\d{1,2}:\d{2}( [AP]M)?, or mail from ana/);
  await page.goto(`/agent/schedules/wakeup/${id}?edit=1`);
  await expect(page.getByRole("button", { name: /^Date/ })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "From" })).toHaveValue("ana");
  await page.getByRole("textbox", { name: "Does" }).fill(purpose);
  await both(page, "PC-49-edit");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("routine-edit")).toHaveCount(0);
  await expect(page.getByRole("main")).toContainText(/Once, .*\d{1,2}:\d{2}( [AP]M)?, or mail from ana/);
  await page.getByRole("link", { name: "Routines" }).last().click();
  // Its time has the row's place; what else starts it shows with the rest on hover.
  await expect(page.getByTestId("wakeup").filter({ hasText: purpose })).toHaveAttribute("title", /or mail from ana/);
  await both(page, "PC-49-routines");

  // Its time comes first: it runs once.
  await page.goto(`/agent/sessions/${chat}?view=full`);
  await settle(page);
  const other = (await wakeups(request, chat)).find((one) => one.purpose === spare)!.id;
  await comesDue(request, chat, purpose, 1);
  await pokeClock(request, other);
  await status(request, chat, purpose).toBe("done");
  await expect(marker(page, purpose)).toHaveCount(1);
  await expect(marker(page, purpose).getByTestId("trigger-cause")).toHaveText(/^Wake-up · /);
});
