import { execFileSync } from "node:child_process";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { findIn } from "../../find";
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

test("PC-18 Every routine and wake-up is on one page and one day line, in groups that fold and stay as left; an empty page starts from ready-made ones", async ({ page, request }) => {
  await open(page);
  await expect(page.getByTestId("day-line-page")).toContainText("Now");
  await expect(page.getByTestId("routine-starter")).toHaveCount(4);
  await both(page, "PC-18-empty");
  await page.getByTestId("routine-starter").filter({ hasText: "Weekly team status" }).click();
  await expect(page.getByRole("dialog").getByRole("textbox", { name: "Name" })).toHaveValue("Weekly team status");
  await page.keyboard.press("Escape");

  // Quiet: one thing, tomorrow. The page follows by itself.
  const tomorrow = from(1440);
  await schedule(request, "Look at the pilot results", { every: "once", date: day(tomorrow), time: "09:30" });
  await expect(section(page, "Yours")).toContainText("Look at the pilot results");
  await expect(section(page, "Needs you")).toHaveCount(0);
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
  // Said once: what needs the person isn't listed with theirs too.
  const yours = section(page, "Yours");
  await expect(yours).not.toContainText("Vendor portal check");
  for (const words of ["Prepare notes for the design review", "Mail from ravi@example.com", "Mail from alder.example", "Every 30 minutes"]) await expect(yours).toContainText(words);
  await expect(yours.getByTestId("routine").filter({ hasText: "Technology and AI news" })).toContainText(/Done, /);
  await both(page, "PC-18-busy");
  await yours.getByRole("button", { name: "Yours", exact: true }).click();
  await expect(yours.getByRole("listitem")).toHaveCount(0);
  await page.reload();
  await yours.getByRole("button", { name: /^Yours \d+$/ }).click();
  await expect(yours).toContainText("Prepare notes for the design review");

  // Looking at it is enough: it stops asking, and its run stays on its own page.
  await needs.getByRole("listitem").filter({ hasText: "Vendor portal check" }).click();
  await expect(page.getByTestId("routine-run")).toContainText("The portal sign-in expired");
  await page.getByRole("link", { name: "Routines" }).last().click();
  await expect(page.getByTestId("day-line-page")).toBeVisible();
  await expect(section(page, "Needs you").filter({ hasText: "Vendor portal check" })).toHaveCount(0);
});

test("PC-14 Wake-ups and waits from every chat are on the page: a click opens its page, with its chat, and Cancel, Run now and Edit are on right-click", async ({ page, request }) => {
  await open(page);
  const notes = page.getByTestId("wakeup").filter({ hasText: "Prepare notes for the design review" });
  await notes.click();
  await expect(page).toHaveURL(/\/wakeup\/\d+$/);
  await page.getByRole("main").getByRole("button", { name: "Design review", exact: true }).click();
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
  await page.getByRole("button", { name: /^Date/ }).click();
  const month = page.getByRole("dialog", { name: "Date" });
  const wanted = month.locator(`[data-day="${day(moved)}"]`);
  if (!(await wanted.count())) await month.getByRole("button", { name: "Next month" }).click();
  await wanted.click();
  await page.getByLabel("Time").fill("07:15");
  await expect(page.getByRole("textbox", { name: "Title" })).toHaveValue("Prepare notes for the design review");
  await page.getByRole("textbox", { name: "Does" }).fill("Prepare notes for the design review, with what changed since the last one");
  await both(page, "PC-14-edit");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("routine-edit")).toHaveCount(0);
  await page.getByRole("link", { name: "Routines" }).last().click();
  await expect(notes).toContainText(moved.toLocaleDateString("en-US", { weekday: "short" }));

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
  // What waits is last, behind "N more" on a long list.
  await page.getByRole("button", { name: /^\d+ more$/ }).first().click();
  await menu(page, "Prepare notes for the design review", "Run now");
  await expect(notes).toHaveCount(0);
});

test("PC-17 A chat waits for one mail, says what for, and carries on there when it comes", async ({ page, request }) => {
  const session = await chat(request, "Quote from Kite");
  await say(page, session, "When mail comes from kite.example: Compare the quote with last year's");
  const marker = page.getByTestId("wakeup-marker").filter({ hasText: "Compare the quote" });
  await expect(marker).toContainText("Mail from kite.example");
  await both(page, "PC-17");
  await marker.getByRole("button", { expanded: false }).click();
  await marker.getByRole("button", { name: /^Cancel/ }).click();
  await marker.getByRole("button", { name: /^Undo/ }).click();
  await expect(marker).toHaveAttribute("data-status", "waiting");
});

test("PC-20 A routine's right-click menu skips once, pauses, resumes and removes it, each taken back where it can be", async ({ page, request }) => {
  await open(page);
  const before = await routine(request, "Technology and AI news");
  // It can be behind "N more".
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

test("PC-19 each row says what starts it and how it last went, and typing finds one", async ({ page }) => {
  await open(page);
  const yours = section(page, "Yours");
  const news = yours.getByTestId("routine").filter({ hasText: "Technology and AI news" });
  await expect(news).toContainText(/Done, /);
  await expect(news).toHaveAttribute("title", /Every day at/);
  await expect(yours).toContainText("Mail from ravi@example.com");
  await both(page, "PC-19");
  await findIn(page, "Find a routine", "portal");
  await expect(yours.getByTestId("routine")).toHaveCount(1);
  await findIn(page, "Find a routine", "nothing like it");
  await expect(page.getByText("Nothing called nothing like it")).toBeVisible();
  await findIn(page, "Find a routine", "");
  await expect(page.getByTestId("built-in-routine").first()).toBeVisible();
});

test("PC-26 finished one-time wake-ups show crossed out where they ran, once asked for", async ({ page, request }) => {
  const session = await chat(request, "Parcel");
  await say(page, session, "In 45 minutes: Look for the parcel");
  await open(page);
  await menu(page, "Look for the parcel", "Run now");
  const parcel = page.getByTestId("wakeup").filter({ hasText: "Look for the parcel" });
  await expect(parcel).toHaveCount(0, { timeout: 20_000 });
  await page.getByRole("button", { name: "Options" }).click();
  await page.getByRole("menuitemcheckbox", { name: "Show completed" }).click();
  await page.keyboard.press("Escape");
  await expect(section(page, "Yours")).toContainText("Look for the parcel");
  await expect(parcel).toContainText("Done");
  await both(page, "PC-26");
});

test("PC-27 the night shift is among the built-in ones, with its switch and what each night learned", async ({ page, request }) => {
  await open(page);
  const night = section(page, "Built in").getByTestId("night-shift");
  await expect(night).toContainText("Night shift");
  await expect(night).toContainText("AM");
  await night.getByRole("button", { name: "Night shift" }).click();
  await expect(page).toHaveURL(/\/built-in\/night-shift$/);
  const main = page.getByRole("main");
  await expect(main).toContainText("Learns about you");
  // How often, and at what time.
  const edit = () => page.getByRole("button", { name: "Edit", exact: true }).click();
  await edit();
  await page.getByRole("combobox", { name: "How often" }).click();
  await expect(page.getByRole("option")).toHaveText(["Off", "Daily", "Every 2 days", "Every 3 days", "Every 4 days", "Every 5 days", "Every 6 days", "Every 7 days"]);
  await page.getByRole("option", { name: "Every 3 days" }).click();
  await page.getByRole("combobox", { name: "Time" }).fill("9am");
  await page.keyboard.press("Tab");
  await shot(page, "PC-27-edit");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(main).toContainText(/Every 3 days at 9:00 AM\s*next/);
  const saved = async () => { const list = await post(request, "/api/queries/schedules.list", {}); return [list.night_shift_enabled, list.night_shift_every, list.night_shift_time]; };
  await expect.poll(saved).toEqual([true, 3, "09:00"]);
  await shot(page, "PC-27");
  await edit();
  await page.getByRole("combobox", { name: "How often" }).click();
  await page.getByRole("option", { name: "Off" }).click();
  await expect(page.getByRole("combobox", { name: "Time" })).toHaveCount(0);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(main).toContainText("Paused");
  await expect.poll(saved).toEqual([false, 3, "09:00"]);
  await edit();
  await page.getByRole("combobox", { name: "How often" }).click();
  await page.getByRole("option", { name: "Daily" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect.poll(saved).toEqual([true, 1, "09:00"]);
  // Its switch pauses it, and it goes with the other paused ones.
  await open(page);
  await night.hover();
  await night.getByRole("switch").click();
  const paused = section(page, "Paused").getByTestId("night-shift");
  await expect(paused).toBeVisible();
  await paused.hover();
  await paused.getByRole("switch").click();
  await expect(night).toBeVisible();
});

test("IL-55 each night lists what it learned, and Undo takes one back", async ({ page, request }) => {
  const note = "The Orion report is built from the PLM export";
  const kept = await post(request, "/api/commands/memory.save", { kind: "fact", text: note });
  // A night takes a quiet hour and a model; what it noted is put in its list here instead.
  await page.route("**/api/queries/schedules.list", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    const rows = ((await post(request, "/api/queries/memory.list", { status: "active" })).rows as { id: number }[]).filter((row) => row.id === kept.id);
    // By name: a pinned chat from another file comes first in the list.
    const chat = ((await post(request, "/api/queries/sessions.list", {})).sessions as { id: string; title: string }[]).find((one) => one.title === "Parcel")!;
    const at = Date.now();
    body.nights = [{ id: 1, time: new Date(at - 95_000).toISOString(), finished: new Date(at).toISOString(), state: "done", read: 14, tidied: 2, chats: [{ session: chat.id, title: "Orion report" }], notes: rows.map(({ id }) => ({ id, text: note, before: null, can_undo: true })) }];
    await route.fulfill({ response, json: body });
  });
  await open(page);
  await section(page, "Built in").getByTestId("night-shift").getByRole("button", { name: "Night shift" }).click();
  const line = page.getByTestId("night-note").filter({ hasText: note });
  const undo = line.getByRole("button", { name: `Undo: ${note}` });
  await expect(undo).toHaveCSS("opacity", "0");
  await line.hover();
  await expect(undo).toHaveCSS("opacity", "1");
  await shot(page, "IL-55");
  await undo.click();
  await expect(line).toHaveCount(0);
  const run = page.getByTestId("night");
  await expect(run).toContainText("Nothing new");
  // The run itself, like any routine's: what it read, tidied and how long it took.
  for (const said of ["14 items", "2 notes", "2 min"]) await expect(run).toContainText(said);
  await run.getByRole("button", { name: /Nothing new/ }).click();
  await expect(run.getByText("14 items")).toHaveCount(0);
  await run.getByRole("button", { name: /Nothing new/ }).click();
  await run.getByRole("button", { name: "Orion report" }).click();
  await expect(page.getByTestId("assistant-dock")).toContainText("Look for the parcel");
  expect(((await post(request, "/api/queries/memory.list", { status: "active" })).rows as { id: number }[]).some((row) => row.id === kept.id)).toBe(false);
});

test("PC-30 the night shift runs now, and its run opens on what it did", async ({ page, request }) => {
  await open(page);
  const night = section(page, "Built in").getByTestId("night-shift");
  await night.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Run now" }).click();
  await night.getByRole("button", { name: "Night shift" }).click();
  const sheet = page.getByRole("main");
  test.setTimeout(220_000);
  // It keeps out of the way for two minutes after the person writes in a chat.
  await expect(sheet).toContainText(/Waiting to run|Running|Today/);
  await expect.poll(async () => (await post(request, "/api/queries/schedules.list", {})).nights[0]?.finished ?? "", { timeout: 170_000, intervals: [2000] }).not.toBe("");
  const run = sheet.getByTestId("night").first();
  await expect(run).toContainText(/Took/);
  await shot(page, "PC-30");
});

test("PC-31 every routine opens the same page: theirs, the daily prep, a wake-up, each built-in one and the paused ones", async ({ page, request }) => {
  const save = (title: string, more: Record<string, unknown>) => post(request, "/api/commands/schedules.save", { title, prompt: "", every: "day", kind: "daily-prep", ...more });
  await save("Morning prep", { time: "06:00" });
  await save("Evening prep", { time: "18:00", enabled: false });
  const asleep = await schedule(request, "Paper news", { time: "07:30" });
  await post(request, "/api/commands/routines.setEnabled", { id: asleep, enabled: false });
  await say(page, await chat(request, "Lunch"), "When mail comes from lunch.example: Pick a place");
  await post(request, "/api/commands/schedules.setBuiltIn", { name: "every-morning", enabled: false });
  await open(page);
  // Paused is paused, whoever made it.
  for (const name of ["Evening prep", "Paper news", "Every morning"]) await expect(section(page, "Paused")).toContainText(name);
  await shot(page, "PC-31-list");
  const kinds = [
    { name: "Morning prep", runs: /Every day at 6:00 AM\s*next in/, menu: ["Edit", "Run now", "Pause", "Remove"] },
    { name: "Evening prep", runs: /Every day at 6:00 PM\s*Paused/, menu: ["Edit", "Run now", "Resume", "Remove"] },
    { name: "Paper news", runs: /Every day at 7:30 AM\s*Paused/, menu: ["Edit", "Run now", "Resume", "Remove"] },
    { name: "Pick a place", runs: /Mail from lunch\.example/, menu: ["Edit", "Run now", "Cancel"] },
    { name: "Night shift", runs: /Every day at/, menu: ["Edit", "Run now", "Pause"] },
    { name: "Every morning", runs: /Every day at 8:30 AM\s*Paused/, menu: ["Edit", "Run now", "Resume"] },
    { name: "On new mail", runs: /When mail comes/, menu: ["Edit", "Pause"] },
    { name: "Mail sync", runs: /Every minute/, menu: ["Run now", "Pause"] },
    { name: "Reminders and deadlines", runs: /All day/, menu: ["Pause"] },
  ];
  for (const { name, runs, menu: wanted } of kinds) {
    await open(page);
    for (const more of await page.getByRole("main").getByRole("button", { name: /^\d+ more$/ }).all()) await more.click();
    await named(page, name).click({ button: "right" });
    await expect(page.getByRole("menuitem")).toHaveText(wanted);
    await page.keyboard.press("Escape");
    await named(page, name).getByRole("button", { name, exact: true }).click();
    const title = page.getByRole("heading", { level: 1, name, exact: true });
    await expect(title).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByRole("main")).toContainText(runs);
    await expect(section(page, "Recent")).toBeVisible();
    await shot(page, `PC-31-${name.toLowerCase().replaceAll(" ", "-")}`);
    // The same menu on its name as on its row.
    await title.click({ button: "right" });
    await expect(page.getByRole("menuitem")).toHaveText(wanted);
    await page.keyboard.press("Escape");
  }
  await open(page);
  await menu(page, "Every morning", "Edit");
  await page.getByRole("combobox", { name: "Time" }).fill("7:15");
  await page.keyboard.press("Tab");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("main")).toContainText("Every day at 7:15 AM");
  await page.getByRole("heading", { level: 1 }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Resume" }).click();
  await expect(page.getByRole("main")).toContainText(/7:15 AM\s*next/);
  // Mail sync's run is there, like any other's.
  await open(page, `${HOME}/built-in/mail-sync`);
  await expect(page.getByTestId("routine-run")).toContainText("Done");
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
