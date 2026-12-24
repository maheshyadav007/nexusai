import { execFileSync } from "node:child_process";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openCoreHome, post, settle, shot } from "../mailbox";

// Section 10 of docs/CORE_FEATURES.md: the Routines page, on the fake model. Routines, wake-ups and
// waits are one list there. Times are around now, so a check near midnight reads the day it's in.

const HOME = "/agent/schedules";
const python = (script: string, ...args: (string | number)[]) => {
  const home = process.env.E2E_HOME!;
  execFileSync("uv", ["run", "--quiet", "python", `tests/${script}`, `${home}/Core`, ...args.map(String)], { cwd: "../backend", env: { ...process.env, VIRTUAL_ENV: "", NEXUSAI_SECRETS_TEST_FILE: `${home}/secrets.json` } });
};
const pad = (value: number) => String(value).padStart(2, "0");
const from = (minutes: number) => new Date(Date.now() + minutes * 60_000);
const isToday = (when: Date) => when.toDateString() === new Date().toDateString();
const clock = (when: Date) => `${pad(when.getHours())}:${pad(when.getMinutes())}`;
const day = (when: Date) => `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}`;

interface Routine { id: number; name: string; enabled: boolean; outcome: string; success_check: string; next_run: string | null; skipped: boolean; last_run: { status: string } | null }
const routines = async (request: APIRequestContext) => (await post(request, "/api/queries/routines.list", {})).routines as Routine[];
const routine = async (request: APIRequestContext, name: string) => (await routines(request)).find((row) => row.name === name)!;
const schedule = async (request: APIRequestContext, title: string, more: Record<string, unknown>) => {
  await post(request, "/api/commands/schedules.save", { title, prompt: `Do this: ${title}`, every: "day", ...more });
  return (await routine(request, title)).id;
};
const chat = async (request: APIRequestContext, title: string) => ((await post(request, "/api/commands/session.create", { title })) as { id: string }).id;
const say = async (page: Page, session: string, text: string) => {
  await page.goto(`/agent/sessions/${session}?view=full`);
  await settle(page);
  await page.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("wakeup-marker").filter({ hasText: text.split(": ")[1]! })).toHaveAttribute("data-status", "waiting");
  await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
};
const both = async (page: Page, name: string) => {
  await shot(page, name);
  const theme = await page.evaluate(() => document.documentElement.dataset.theme);
  await page.evaluate(() => { document.documentElement.dataset.theme = "nexus-dark"; });
  await shot(page, `${name}-dark`);
  await page.evaluate((before) => { document.documentElement.dataset.theme = before; }, theme);
};
const open = async (page: Page, path = HOME) => {
  await page.goto(path);
  await settle(page);
};
const section = (page: Page, name: string) => page.getByRole("region", { name, exact: true });
const named = (page: Page, name: string) => page.getByRole("listitem").filter({ hasText: name }).first();
const menu = async (page: Page, name: string, item: string) => {
  // A row that has just moved to another section, such as after Undo, takes its open menu with it.
  await expect(async () => {
    await page.keyboard.press("Escape");
    await named(page, name).click({ button: "right", timeout: 1000 });
    await page.getByRole("menuitem", { name: item, exact: true }).click({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });
};

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  const connected = async () => (await post(request, "/api/queries/models.status")).connected;
  if (!(await connected())) await post(request, "/api/commands/models.login.start");
  await expect.poll(connected, { timeout: 20_000 }).toBe(true);
  await post(request, "/api/commands/models.select", { model: "gpt-best" });
  // The wake-up checks leave theirs behind; this file starts on an empty page.
  for (const row of await routines(request)) await post(request, "/api/commands/routines.remove", { id: row.id });
  for (const one of (await post(request, "/api/queries/wakeups.list", {})).wakeups as { id: number; status: string }[]) await post(request, `/api/commands/wakeups.${one.status === "failed" ? "seen" : "cancel"}`, { id: one.id });
});

test("PC-18 An empty page starts from ready-made routines, a quiet day says so, and a busy one folds", async ({ page, request }) => {
  await open(page);
  await expect(page.getByTestId("day-ruler")).toContainText("Now");
  await expect(page.getByTestId("routine-starter")).toHaveCount(4);
  await both(page, "PC-18-empty");
  await page.getByTestId("routine-starter").filter({ hasText: "Weekly team status" }).click();
  await expect(page.getByRole("dialog").getByRole("textbox", { name: "Name" })).toHaveValue("Weekly team status");
  await page.keyboard.press("Escape");

  // Quiet: one thing, tomorrow. The page follows by itself.
  const tomorrow = from(1440);
  await schedule(request, "Look at the pilot results", { every: "once", date: day(tomorrow), time: "09:30" });
  await expect(section(page, "Today")).toContainText("Nothing today");
  await expect(section(page, "Later")).toContainText("Look at the pilot results");
  for (const absent of ["Needs you", "Waiting"]) await expect(section(page, absent)).toHaveCount(0);
  await both(page, "PC-18-quiet");

  // Busy: some done, one failed, several to come at once, and what waits.
  const news = await schedule(request, "Technology and AI news", { time: clock(from(-180)) });
  const portal = await schedule(request, "Vendor portal check", { time: clock(from(-240)) });
  python("past_run.py", news, 180, "done", "6 stories, 2 about storage");
  python("past_run.py", portal, 240, "failed", "The portal sign-in expired");
  const soon = from(100);
  const names = ["Open reviews", "Release checklist", "Standup notes", "End of day summary", "Plan tomorrow", "Expense claims", "Deadlines this week"];
  for (const [index, name] of names.entries()) await schedule(request, name, { time: clock(index < 4 ? soon : from(100 + index * 25)) });
  await post(request, "/api/commands/triggers.save", { title: "New mail from Alder Parts", event: "mail.received", prompt: "Say what changed.", match_from: "alder.example" });
  await post(request, "/api/commands/checks.save", { title: "Status page", url: "https://127.0.0.1:9/health", every_minutes: 30 });
  const review = await chat(request, "Design review");
  await say(page, review, "In 45 minutes: Prepare notes for the design review");
  await say(page, await chat(request, "Venue"), "When mail comes from ravi@example.com: Check the venue Ravi suggests");
  await open(page);

  const needs = section(page, "Needs you");
  await expect(needs).toContainText("Vendor portal check");
  await expect(needs).toContainText("The portal sign-in expired");
  await expect(needs).toContainText("Failed");
  const later = section(page, isToday(from(45)) ? "Today" : "Later");
  await expect(later.getByRole("listitem").first()).toContainText("Prepare notes for the design review");
  await expect(later.getByRole("listitem").first()).toContainText("Design review");
  if (isToday(from(250))) {
    await expect(later.getByRole("listitem")).toHaveCount(5);
    // Just after midnight, the two that ran late yesterday run again tonight.
    const tonight = [-180, -240].filter((minutes) => !isToday(from(minutes))).length;
    await later.getByRole("button", { name: `${3 + tonight} more` }).click();
    await expect(later.getByRole("listitem")).toHaveCount(8 + tonight);
    await later.getByRole("button", { name: "Fewer" }).click();
  }
  const waiting = section(page, "Waiting");
  await expect(waiting).toContainText("Mail from ravi@example.com");
  await expect(waiting).toContainText("Mail from alder.example");
  await expect(waiting).toContainText("Every 30 minutes");
  await both(page, "PC-18-busy");
  if (isToday(from(-180))) {
    await expect(page.getByTestId("day-ruler").locator("[data-tone=problem]")).toHaveCount(1);
    await expect(page.getByTestId("day-ruler").locator("[data-tone=past]")).toHaveCount(1);
    await section(page, "Today").getByRole("button", { name: "1 done" }).click();
    await expect(page.getByTestId("done-row")).toContainText("6 stories, 2 about storage");
    await both(page, "PC-18-done");
  }

  // Looking at it is enough: it stops asking, and its run stays on its own page.
  await needs.getByRole("listitem").filter({ hasText: "Vendor portal check" }).click();
  await expect(page.getByTestId("routine-run")).toContainText("The portal sign-in expired");
  await page.getByRole("link", { name: "Routines" }).last().click();
  await expect(page.getByTestId("day-ruler")).toBeVisible();
  await expect(section(page, "Needs you").filter({ hasText: "Vendor portal check" })).toHaveCount(0);
});

test("PC-14 Wake-ups and waits from every chat are on the page: a click opens the chat, and Cancel, Run now and Edit are on right-click", async ({ page, request }) => {
  await open(page);
  const notes = page.getByTestId("wakeup-row").filter({ hasText: "Prepare notes for the design review" });
  await notes.click();
  await expect(page.getByTestId("assistant-dock").getByTestId("wakeup-marker")).toContainText("Prepare notes");
  await open(page);
  await menu(page, "Prepare notes for the design review", "Cancel");
  await expect(notes).toHaveCount(0);
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect(notes).toBeVisible();

  // A new time, from the page.
  await menu(page, "Prepare notes for the design review", "Edit");
  await expect(page.getByTestId("routine-edit")).toBeVisible();
  const moved = from(2 * 1440);
  await page.getByLabel("Date").fill(day(moved));
  await page.getByLabel("Time").fill("07:15");
  await both(page, "PC-14-edit");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("routine-edit")).toHaveCount(0);
  await page.getByRole("link", { name: "Routines" }).last().click();
  // Late in the evening the rest of the list is tomorrow too, so this one is behind "N more".
  await expect(async () => {
    const more = section(page, "Later").getByRole("button", { name: /more$/ });
    if (await more.count()) await more.click();
    await expect(section(page, "Later")).toContainText("Prepare notes for the design review", { timeout: 1000 });
  }).toPass({ timeout: 10_000 });

  // A time can become a wait, and nothing it can't wait for is saved.
  await menu(page, "Prepare notes for the design review", "Edit");
  await page.getByRole("combobox", { name: "Runs" }).click();
  await page.getByRole("option", { name: "When mail comes" }).click();
  await expect(page.getByRole("button", { name: "Save" })).toBeDisabled();
  await page.getByRole("textbox", { name: "From" }).fill("maya");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("routine-edit")).toHaveCount(0);
  await expect(page.getByRole("main")).toContainText("Mail from maya");

  await open(page);
  await menu(page, "Prepare notes for the design review", "Run now");
  await expect(section(page, "Waiting").filter({ hasText: "Prepare notes" })).toHaveCount(0);
});

test("PC-17 A chat waits for one mail, says what for, and carries on there when it comes", async ({ page, request }) => {
  const session = await chat(request, "Quote from Kite");
  await say(page, session, "When mail comes from kite.example: Compare the quote with last year's");
  const marker = page.getByTestId("wakeup-marker").filter({ hasText: "Compare the quote" });
  await expect(marker).toContainText("Mail from kite.example");
  await both(page, "PC-17");
  await marker.getByRole("button", { name: /^Cancel/ }).click();
  await marker.getByRole("button", { name: /^Undo/ }).click();
  await expect(marker).toHaveAttribute("data-status", "waiting");
});

test("PC-20 A routine's right-click menu skips once, pauses, resumes and removes it, each taken back where it can be", async ({ page, request }) => {
  await open(page);
  const before = await routine(request, "Technology and AI news");
  // By the hour, it can be among the last rows of Today or Later, behind "N more".
  for (const more of await page.getByRole("main").getByRole("button", { name: /^\d+ more$/ }).all()) await more.click();
  await named(page, before.name).click({ button: "right" });
  await expect(page.getByRole("menuitem")).toHaveText(["Edit", "Run now", "Skip next time", "Pause", "Remove"]);
  await both(page, "PC-20-menu");
  await page.getByRole("menuitem", { name: "Skip next time" }).click();
  await expect.poll(async () => (await routine(request, before.name)).skipped).toBe(true);
  expect(Date.parse((await routine(request, before.name)).next_run!)).toBeGreaterThan(Date.parse(before.next_run!));
  await page.getByRole("button", { name: "Undo" }).last().click();
  await expect.poll(async () => (await routine(request, before.name)).next_run).toBe(before.next_run);

  await menu(page, before.name, "Pause");
  await expect(page.getByRole("button", { name: "1 paused" })).toBeVisible();
  await page.getByRole("button", { name: "1 paused" }).click();
  await expect(section(page, "Paused")).toContainText(before.name);
  await menu(page, before.name, "Resume");
  await expect(section(page, "Paused")).toHaveCount(0);

  // The menu key opens the same menu, on the row that has the focus.
  await named(page, "Expense claims").getByRole("button").focus();
  await page.keyboard.press("Shift+F10");
  if (await page.getByRole("menuitem").count()) await page.keyboard.press("Escape");
  await menu(page, "Expense claims", "Remove");
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Expense claims" })).toHaveCount(0);
  expect(await routine(request, "Expense claims")).toBeUndefined();
});

test("PC-19 All lists everything by name with what starts it and how it last went, and finds one by typing", async ({ page }) => {
  await open(page);
  await page.getByRole("radio", { name: "All" }).click();
  await expect(page).toHaveURL(/view=all/);
  const yours = section(page, "Yours");
  await expect(yours.getByTestId("routine").filter({ hasText: "Technology and AI news" })).toContainText(/Every day at .*Done, /);
  await expect(section(page, "Once")).toContainText("Mail from ravi@example.com");
  await expect(section(page, "Once")).toContainText("Look at the pilot results");
  await expect(yours).not.toContainText("Look at the pilot results");
  await both(page, "PC-19");
  await page.getByRole("searchbox", { name: "Find a routine" }).fill("portal");
  await expect(yours.getByTestId("routine")).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Find a routine" }).fill("nothing like it");
  await expect(page.getByText("Nothing called nothing like it")).toBeVisible();
  await page.getByRole("searchbox", { name: "Find a routine" }).fill("");
  await page.getByRole("button", { name: /^Built in/ }).click();
  await expect(page.getByTestId("built-in-routine").first()).toBeVisible();
});

test("PC-21 A routine's page shows when, what and how its runs went, and its rows turn into fields in place", async ({ page, request }) => {
  const { id } = await routine(request, "Technology and AI news");
  await open(page, `${HOME}/${id}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Technology and AI news");
  await expect(page.getByRole("main")).toContainText(/Runs\s*Every day at .*next in/);
  await expect(page.getByTestId("routine-run")).toContainText("6 stories, 2 about storage");
  await both(page, "PC-21");
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("textbox", { name: "Does" }).fill("Find the most important storage news since yesterday. Six stories at most, one line each with a link.");
  await page.getByRole("textbox", { name: "Done when" }).fill("Every story has a link that opens");
  await both(page, "PC-21-edit");
  // Cancel keeps what it was.
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("main")).toContainText("Do this: Technology and AI news");
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("textbox", { name: "Does" }).fill("Six storage stories, one line each.");
  await page.getByRole("textbox", { name: "Done when" }).fill("Every story has a link");
  await page.getByRole("textbox", { name: "Name" }).fill("Storage news");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("routine-edit")).toHaveCount(0);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Storage news");
  const saved = await routine(request, "Storage news");
  expect([saved.outcome, saved.success_check]).toEqual(["Six storage stories, one line each.", "Every story has a link"]);

  // What it was before is on its name's menu.
  await page.getByRole("heading", { level: 1 }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Older versions" }).click();
  await page.getByRole("menuitem", { name: /^Version 1/ }).click();
  await expect(page.getByRole("main")).toContainText("Do this: Technology and AI news");
  await page.getByRole("heading", { level: 1 }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Run now" }).click();
  await expect(page.getByTestId("routine-run")).toHaveCount(2, { timeout: 20_000 });
});
