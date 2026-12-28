import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { openCoreHome, post, settle, shot, signIn } from "../mailbox";

// Section 10 of docs/CORE_FEATURES.md, the rows about agents at work: a small company as a plugin,
// whose agents' own files tell the made-up model what each says and does.

const LEAD_RESULT = "Contoso is the best choice. It is lowest at 3,85,000, pays in 45 days and delivers in two weeks.";
const company: Record<string, { about: string; lead?: string[]; script: Record<string, unknown> }> = {
  "vendor-lead": {
    about: "Leads a vendor review with its own team.",
    lead: ["quote-finder", "terms-reader"],
    script: {
      first: "I've split this in two.",
      give: [
        { to: "@buying:quote-finder", objective: "Find every quote" },
        { to: "@buying:terms-reader", objective: "Read the payment terms" },
      ],
      needs: ["Contoso is lowest", "45 days"],
      result: LEAD_RESULT,
      again: { "Add shipping": "Shipping is 12,000 with Contoso, so it is still the best." },
    },
  },
  "quote-finder": { about: "Finds quotes.", script: { first: "Looking for the quotes.", wait: 4, result: "Contoso is lowest at 3,85,000, then Northwind.", again: { "Fabrikam too": "Fabrikam asks 4,60,000." } } },
  "terms-reader": { about: "Reads payment terms.", script: { first: "Reading the terms.", wait: 6, result: "Contoso pays in 45 days, Northwind in 30." } },
  "contract-reader": { about: "Reads contracts.", script: { first: "Opening the contract.", wait: 6, result: "The contract ends on 31 March." } },
  // Still at work whenever it is stopped, however busy the computer is.
  "archive-reader": { about: "Reads old contracts.", script: { first: "Opening the archive.", wait: 20, result: "Nothing older." } },
  "letter-writer": { about: "Writes letters.", script: { first: "Writing it.", wait: 3, result: "The letter to Contoso is ready." } },
  "price-asker": { about: "Settles prices.", script: { first: "Reading both quotes.", asks: "Fabrikam sent two quotes. Which one counts?", result: "", again: { "The new one": "Then Fabrikam is 4,60,000." } } },
  "date-checker": { about: "Checks dates.", script: { first: "Checking the dates.", wait: 2, result: "All three deliver before Holi." } },
};
const WORK = [
  { to: "@buying:vendor-lead", objective: "Compare the three vendors" },
  { to: "@buying:contract-reader", objective: "Read the signed contract" },
  { to: "@buying:letter-writer", objective: "Write to Contoso" },
  { to: "@buying:date-checker", objective: "Check the delivery dates" },
];
const RESULT: Record<string, string> = { "Compare the three vendors": LEAD_RESULT, "Read the signed contract": "The contract ends on 31 March.", "Write to Contoso": "The letter to Contoso is ready.", "Check the delivery dates": "All three deliver before Holi." };

interface Task { id: number; owner: string; objective: string; state: string; outcome: string | null; owner_session: string | null; assigner_session: string; parent: number | null }

async function hire(request: APIRequestContext): Promise<void> {
  const folder = join(process.env.E2E_HOME ?? "", "buying");
  mkdirSync(join(folder, ".claude-plugin"), { recursive: true });
  mkdirSync(join(folder, "agents"), { recursive: true });
  writeFileSync(join(folder, ".claude-plugin", "plugin.json"), JSON.stringify({ name: "buying", version: "1.0.0" }));
  for (const [name, { about, lead, script }] of Object.entries(company)) {
    const team = lead ? `nexusai:\n  mayAssignTo: ${JSON.stringify(lead)}\n` : "";
    writeFileSync(join(folder, "agents", `${name}.md`), `---\nname: ${name}\ndescription: ${about}\n${team}---\nSCRIPT ${JSON.stringify(script)}\n`);
  }
  // Kept from an earlier run on the same Home, while working on these.
  await request.post("/api/commands/plugins.remove", { data: { name: "buying" } });
  await post(request, "/api/commands/plugins.propose", { source: folder });
  await expect.poll(async () => ((await post(request, "/api/queries/agents.cards")).cards as { id: string }[]).filter((card) => card.id.startsWith("buying:")).length).toBe(Object.keys(company).length);
}

const tasks = async (request: APIRequestContext) => (await post(request, "/api/queries/team.tasks", { open_only: false })).tasks as Task[];
const dock = (page: Page) => page.getByTestId("assistant-dock");
const work = (page: Page, title: string) => dock(page).getByTestId("work").filter({ hasText: title });
/** A question that came back from a session, under its title. */
const asked = (page: Page) => dock(page).locator('[data-testid="work-returned"][data-kind="asked"]');
const back = (page: Page) => dock(page).getByTestId("work-back");
const whose = (page: Page) => dock(page).getByTestId("chat-agent");
const send = async (place: Locator, box: string, text: string) => {
  await place.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await expect(place.getByRole("textbox", { name: "Message the agent" })).toHaveAttribute("placeholder", box);
  await place.getByRole("button", { name: "Send", exact: true }).last().click();
};
/** Posty gives this work, or the first so many of the pieces above, in a new chat beside the page. */
async function handOut(page: Page, given: number | typeof WORK): Promise<void> {
  const pieces = typeof given === "number" ? WORK.slice(0, given) : given;
  await page.goto("/today");
  await settle(page);
  if (!(await dock(page).isVisible())) await page.getByTestId("assistant-pill").click();
  await dock(page).getByRole("button", { name: "New chat", exact: true }).click();
  await dock(page).getByRole("textbox").first().fill(`Get the vendor review ready. hand out ${JSON.stringify(pieces)} then say The review is ready.`);
  await dock(page).getByRole("button", { name: "Send", exact: true }).last().click();
  await expect(dock(page).getByTestId("work")).toHaveCount(pieces.length);
}

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
  await hire(request);
});

// Nothing left working or unread, so the chat button opens a new chat in the checks after these.
test.afterAll(async ({ request }) => {
  type Chat = { id: string; title: string };
  const list = async () => (await post(request, "/api/queries/sessions.list", { query: "" })) as { running: number; sessions: Chat[] };
  await expect.poll(async () => (await list()).running, { timeout: 40_000 }).toBe(0);
  for (const chat of (await list()).sessions.filter((one) => one.title.startsWith("Get the vendor review"))) await post(request, "/api/commands/session.delete", { id: chat.id });
  await post(request, "/api/commands/plugins.remove", { name: "buying" });
});

for (const count of [2, 3, 4]) {
  test(`PC-33 ${count} agents at once: each has one line under a soft curve, one leads its own team, and every result comes back once`, async ({ page, request }) => {
    const before = (await tasks(request)).length;
    await handOut(page, count);
    // What each does now shows on its line, while it does it.
    await expect(work(page, "Read the signed contract")).toContainText("Contract reader · Searching mail");
    if (count === 4) await shot(page, "PC-33");
    // Into the lead's chat, where its own two are, into one of them, and back up, a level at a time.
    await work(page, "Compare the three vendors").getByRole("button").click();
    await expect(whose(page)).toHaveText("Vendor lead");
    await expect(dock(page).getByTestId("work")).toHaveCount(2);
    await expect(dock(page).getByTestId("work-said").first()).toContainText("Posty");
    if (count === 4) await shot(page, "PC-33-lead");
    await work(page, "Read the payment terms").getByRole("button").click();
    await expect(whose(page)).toHaveText("Terms reader");
    // Its thinking is the same block as in any chat, .
    const steps = dock(page).getByTestId("thinking").first();
    await expect(steps).toBeVisible();
    await back(page).click();
    await expect(whose(page)).toHaveText("Vendor lead");
    await back(page).click();
    await expect(whose(page)).toHaveText("Posty");
    // The others, one after the other.
    for (const { objective } of WORK.slice(1, count)) {
      await work(page, objective).getByRole("button").click();
      await expect(dock(page).getByTestId("chat-title")).toHaveText(objective);
      await expect(dock(page).getByRole("log")).toContainText(RESULT[objective]!, { timeout: 20_000 });
      await back(page).click();
      await expect(dock(page).getByTestId("work")).toHaveCount(count);
    }
    // Posty's own answer, not the words in the request.
    await expect(dock(page).getByTestId("agent-message").filter({ hasText: "The review is ready." }).first()).toBeVisible({ timeout: 30_000 });
    await expect(dock(page).locator('[data-testid="work"][data-state="done"]')).toHaveCount(count);
    // Every final message reached whoever gave the task: whole, and once.
    const made = (await tasks(request)).slice(0, -before || undefined);
    expect(made).toHaveLength(count + 2);
    for (const task of made) {
      const view = await post(request, "/api/queries/team.task", { id: task.id });
      const reports = (view.messages as { kind: string; text: string }[]).filter((message) => message.kind === "report");
      expect(reports, task.objective).toHaveLength(1);
      if (!task.parent) expect(reports[0]!.text).toBe(RESULT[task.objective]);
      const giver = async () => JSON.stringify(await post(request, "/api/queries/session.get", { id: task.assigner_session }));
      await expect.poll(giver, { message: `${task.objective} in its giver's chat`, timeout: 20_000 }).toContain(reports[0]!.text);
    }
  });
}

test("PC-34 what you write in an agent's chat goes to that agent, Posty is told, and its new result goes up again", async ({ page, request }) => {
  await handOut(page, 1);
  await expect(work(page, "Compare the three vendors")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  await work(page, "Compare the three vendors").getByRole("button").click();
  await expect(whose(page)).toHaveText("Vendor lead");
  await send(dock(page), "Message Vendor lead", "Add shipping costs too.");
  await expect(dock(page).getByTestId("message-note")).toHaveText("Posty has been told");
  await expect(dock(page).getByRole("log")).toContainText("Shipping is 12,000 with Contoso");
  await shot(page, "PC-34-told");
  const task = (await tasks(request)).find((one) => one.objective === "Compare the three vendors")!;
  await expect.poll(async () => (await tasks(request)).find((one) => one.id === task.id)!.outcome).toContain("Shipping is 12,000");
  await back(page).click();
  // Up again in Posty's chat: a box under its title, over what Posty says about it.
  await expect(dock(page).getByTestId("work-returned").last()).toContainText("Compare the three vendors");
});

test("PC-34 a link pasted in an agent's chat goes with the message to that agent", async ({ page }) => {
  await handOut(page, [{ to: "@buying:vendor-lead", objective: "Compare the three vendors" }]);
  await expect(work(page, "Compare the three vendors")).toHaveAttribute("data-state", "done", { timeout: 30_000 });
  await work(page, "Compare the three vendors").getByRole("button").click();
  await expect(whose(page)).toHaveText("Vendor lead");
  const box = dock(page).getByRole("textbox", { name: "Message the agent" });
  await box.evaluate((element, link) => {
    const clipboard = new DataTransfer();
    clipboard.setData("text/plain", link);
    element.dispatchEvent(new ClipboardEvent("paste", { clipboardData: clipboard, bubbles: true, cancelable: true }));
  }, "http://127.0.0.1:9/shipping");
  await expect(dock(page).getByTestId("context-chip")).toContainText("Couldn't open");
  await shot(page, "PC-34-attached");
  await send(dock(page), "Message Vendor lead", "Add shipping costs too.");
  await expect(dock(page).getByTestId("context-chip")).toHaveCount(0);
  await expect(dock(page).getByTestId("sent-thing")).toHaveCount(1);
  await expect(dock(page).getByRole("log")).toContainText("Shipping is 12,000 with Contoso");
});

test("PC-34 a question an agent asks can be answered in its own chat", async ({ page, request }) => {
  await handOut(page, [{ to: "@buying:price-asker", objective: "Settle the Fabrikam price" }]);
  await expect(asked(page)).toContainText("Price asker asks");
  await expect(asked(page)).toContainText("Which one counts?");
  await work(page, "Settle the Fabrikam price").getByRole("button").click();
  await expect(dock(page).getByTestId("work-said").last()).toContainText("Which one counts?");
  await expect(dock(page).getByTestId("work-needs-answer")).toBeVisible();
  await shot(page, "PC-34");
  await send(dock(page), "Answer Price asker", "The new one");
  await expect(dock(page).getByRole("log")).toContainText("Then Fabrikam is 4,60,000.");
  await expect(dock(page).getByTestId("work-needs-answer")).toHaveCount(0);
  const outcome = async () => (await tasks(request)).find((one) => one.objective === "Settle the Fabrikam price")!.outcome;
  await expect.poll(outcome).toBe("Then Fabrikam is 4,60,000.");
  await back(page).click();
  await expect(work(page, "Settle the Fabrikam price")).toHaveAttribute("data-state", "done");
});

test("PC-35 Agents › Work lists every piece by what it needs, and a click opens that agent's chat beside it", async ({ page }) => {
  await handOut(page, 2);
  await page.goto("/agents");
  await settle(page);
  const list = page.getByTestId("work-list");
  const row = list.getByTestId("work-row").filter({ hasText: "Compare the three vendors" }).first();
  await expect(row.getByTestId("work-team")).toContainText("of 2 done");
  await row.getByRole("button").click();
  await expect(whose(page)).toHaveText("Vendor lead");
  await expect(list).toBeVisible();
  await shot(page, "PC-35");
  await row.click({ button: "right" });
  await expect(page.getByRole("menuitem", { name: "Details" })).toBeVisible();
  await page.getByRole("menuitem", { name: "Details" }).click();
  await expect(page.getByRole("dialog", { name: "Compare the three vendors" })).toContainText("Done when");
  await page.keyboard.press("Escape");
  // The parts of a team aren't pieces of their own here.
  await expect(list.getByTestId("work-row").filter({ hasText: "Find every quote" })).toHaveCount(0);
});

const returned = (page: Page) => dock(page).getByTestId("work-returned");
// Who answered is only known once it's read back, and only shows on hover.
const words = async (page: Page) => (await dock(page).getByRole("log").innerText()).replace(/\n+Posty · .*/g, "").trim();
/** The chat as it was, after the app is opened again. */
const reopen = async (page: Page) => {
  await page.reload();
  await settle(page);
  if (!(await dock(page).isVisible())) await page.getByTestId("assistant-pill").click();
  await expect(dock(page).getByTestId("work").first()).toBeVisible();
};

test("PC-45 several that come back together each have their own box and name, and nothing changes after a reload", async ({ page }) => {
  const long = `Check the delivery dates of ${"every single vendor on the list ".repeat(8)}`.trim();
  await handOut(page, [WORK[1]!, WORK[2]!, { to: "@buying:date-checker", objective: long }]);
  await expect(dock(page).getByTestId("agent-message").filter({ hasText: "The review is ready." }).first()).toBeVisible({ timeout: 30_000 });
  await expect(returned(page)).toHaveCount(3);
  await expect(returned(page).filter({ hasText: "Write to Contoso" })).toHaveCount(1);
  // A long title is cut, and never widens the chat.
  const log = dock(page).getByRole("log");
  expect(await log.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  await shot(page, "PC-45");
  const before = await words(page);
  await returned(page).filter({ hasText: "Write to Contoso" }).getByRole("button").click();
  await expect(dock(page).getByTestId("chat-title")).toHaveText("Write to Contoso");
  // It made no plan, so there are no steps to open.
  await expect(dock(page).getByTestId("session-steps")).toHaveCount(0);
  await back(page).click();
  await reopen(page);
  await expect(returned(page)).toHaveCount(3);
  // The agents' names come a moment after the page.
  await expect.poll(() => words(page)).toBe(before);
});

test("PC-47 a message between sessions is a box with the other session's name at its corner: below it going out, above it coming in", async ({ page }) => {
  await handOut(page, [{ ...WORK[1]!, title: "Signed contract" } as (typeof WORK)[number]]);
  const log = dock(page).getByRole("log");
  const place = async (one: Locator) => (await one.boundingBox())!;
  // Out: what was asked, on one line, over the name of the session it went to.
  const out = work(page, "Signed contract").getByTestId("session-message");
  await expect(out).toHaveAttribute("data-way", "out");
  await expect(out.getByTestId("message-line")).toHaveText("Read the signed contract");
  await expect(out.getByTestId("message-session")).toContainText("Signed contract");
  // In: the reply on one line, under the name of the session it came from, with the time alone.
  const box = returned(page).getByTestId("session-message");
  await expect(box.getByTestId("message-session")).toHaveText(/^Signed contract\s*\D*\d+:\d\d/, { timeout: 30_000 });
  await expect(box).toHaveAttribute("data-way", "in");
  await expect(box).not.toContainText("replied");
  // How it ended is told by the reply, never beside where it was sent.
  await expect(out.getByTestId("message-session")).toHaveText("Signed contractContract reader");
  const [went, wentTo, came, cameFrom] = await Promise.all([out.getByTestId("message-line"), out.getByTestId("message-session"), box.getByTestId("message-line"), box.getByTestId("message-session")].map(place));
  expect(wentTo!.y).toBeGreaterThanOrEqual(went!.y + went!.height);
  expect(came!.y).toBeGreaterThanOrEqual(cameFrom!.y + cameFrom!.height);
  expect(came!.height).toBeLessThan(44);
  const typed = await place(dock(page).getByTestId("user-message").locator("div").first());
  const room = await place(log);
  expect(came!.x - room.x).toBeLessThan(24);
  expect(room.x + room.width - (typed.x + typed.width)).toBeLessThan(40);
  await shot(page, "PC-47");
  // A press goes into its session, where what Posty sent comes in from Posty's, whole.
  await box.getByRole("button").click();
  await expect(whose(page)).toHaveText("Contract reader");
  const given = dock(page).getByTestId("work-said").first().getByTestId("session-message");
  await expect(given).toHaveAttribute("data-way", "in");
  await expect(given.getByTestId("message-session")).toContainText("Get the vendor review ready");
  await expect(given).toContainText("Read the signed contract");
  // Its own words are never in a box. What it sent to Posty's session has only the arc under it.
  const sent = dock(page).locator('[data-testid="session-message"][data-way="out"]');
  await expect(sent).toHaveCount(1);
  await expect(sent).not.toContainText("The contract ends on 31 March.");
  await expect(sent.getByTestId("message-line")).toHaveCount(0);
  const answer = dock(page).getByRole("log").getByText("The contract ends on 31 March.", { exact: true });
  await expect(answer).toHaveCount(1);
  expect((await place(sent)).y).toBeGreaterThanOrEqual((await place(answer)).y + (await place(answer)).height);
  await expect(sent.getByTestId("message-session")).toContainText("Get the vendor review ready");
  await shot(page, "PC-47-agent");
  // And that name leads back to Posty's.
  await given.getByRole("button").click();
  await expect(whose(page)).toHaveText("Posty");
});

test("PC-45 a question is answered late, after a reload, while you write in the chat it came to", async ({ page }) => {
  await handOut(page, [{ to: "@buying:price-asker", objective: "Settle the Fabrikam price" }]);
  await expect(asked(page)).toContainText("Price asker asks");
  await expect(asked(page)).toContainText("Which one counts?");
  await reopen(page);
  await dock(page).getByRole("textbox", { name: "Message the agent" }).fill("What time is it?");
  await dock(page).getByRole("button", { name: "Send", exact: true }).last().click();
  await expect(dock(page).getByTestId("user-message")).toHaveCount(2);
  await work(page, "Settle the Fabrikam price").getByRole("button").click();
  await send(dock(page), "Answer Price asker", "The new one");
  await expect(dock(page).getByTestId("work-needs-answer")).toHaveCount(0);
  await expect(dock(page).getByRole("log")).toContainText("Then Fabrikam is 4,60,000.");
  await back(page).click();
  await expect(work(page, "Settle the Fabrikam price")).toHaveAttribute("data-state", "done");
  await expect(dock(page).locator('[data-testid="work-returned"][data-kind="finished"]')).toHaveCount(1, { timeout: 20_000 });
  // The question stays where it was asked, settled.
  await expect(asked(page)).toHaveCount(1);
  await shot(page, "PC-45-late");
});

test("PC-45 work you stop says so where it was given, and stays after a reload", async ({ page }) => {
  await handOut(page, [{ to: "@buying:archive-reader", objective: "Read the signed contract" }]);
  await work(page, "Read the signed contract").getByRole("button").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Stop" }).click();
  await expect(work(page, "Read the signed contract")).toHaveAttribute("data-state", "canceled");
  await expect(work(page, "Read the signed contract")).toContainText("Canceled");
  await reopen(page);
  await expect(work(page, "Read the signed contract")).toContainText("Canceled");
  await expect(dock(page).getByTestId("work")).toHaveCount(1);
  await shot(page, "PC-45-stopped");
});
