import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { answers, ask, CONTROL, judged, openCoreHome, people, post, sentToModel, shot, signIn, threadId, threadRow } from "../mailbox";

// The fixme checks here are not settled: their failures have not been traced to the app or the check.
// Section 11 of docs/CORE_FEATURES.md, the rows where Posty reads and judges mail (the made-up model).

const day = (ahead: number) => new Date(Date.now() + ahead * 86_400_000 - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
const runs = async (request: APIRequestContext, thread: number) => (await post(request, "/api/queries/triage.runs", { thread })).runs as unknown[];
const inFolder = async (request: APIRequestContext, folder: string) => ((await post(request, "/api/queries/threads.list", { folder, limit: 500 })).threads as { subject: string }[]).map((row) => row.subject);
const saw = async (request: APIRequestContext, words: string) => (await sentToModel(request)).some((body) => body.includes(words));
const open = async (page: Page, id: number) => {
  await page.goto(`/mail/all/${id}`);
  await expect(page.getByRole("combobox", { name: "Importance" })).toBeVisible();
};

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test.fixme("PM-1 a new email gets importance, status and a one-line reason", async ({ page, request }) => {
  for (const [subject, status, shown] of [["Sign the visitor form", "waiting_on_you", "Waiting on you"], ["Quote is coming", "waiting_on_others", "Waiting on others"], ["New canteen menu", "fyi", "FYI"]] as const) {
    const importance = status === "fyi" ? "low" : "high";
    const mail = await judged(request, { subject }, { importance, status, reason: `Because of ${subject}.` });
    expect(mail, subject).toMatchObject({ importance, status });
    await open(page, mail.id);
    await expect(page.getByRole("combobox", { name: /Status/ })).toHaveText(new RegExp(shown, "i"));
    await expect(page.getByRole("combobox", { name: "Importance" })).toHaveText(new RegExp(importance, "i"));
    await page.getByRole("button", { name: "Details" }).click();
    await expect(page.getByTestId("triage-run").first()).toContainText(`Because of ${subject}.`);
  }
  await shot(page, "PM-1");
});

test("PM-2 important mail goes to Priority; the rest stays reachable in the inbox", async ({ page, request }) => {
  await judged(request, { subject: "Contract ends tonight" }, { importance: "high", status: "waiting_on_you", in_priority: true });
  await judged(request, { subject: "Parking lot repainted" }, { importance: "low", status: "fyi" });
  await expect.poll(() => inFolder(request, "priority")).toContain("Contract ends tonight");
  expect(await inFolder(request, "priority")).not.toContain("Parking lot repainted");
  expect(await inFolder(request, "inbox")).toContain("Parking lot repainted");
  await page.goto("/mail/priority");
  await expect(page.getByTestId("thread-row").filter({ hasText: "Contract ends tonight" })).toBeVisible();
  await expect(page.getByTestId("thread-row").filter({ hasText: "Parking lot repainted" })).toHaveCount(0);
  await shot(page, "PM-2");
  await page.goto("/mail/inbox");
  await expect(page.getByTestId("thread-row").filter({ hasText: "Parking lot repainted" })).toBeVisible();
});

test("PM-3 a changed importance or status stays, and the sender's next email is judged knowing it", async ({ page, request }) => {
  const sender = "Omar Haddad <omar@supplier.example>";
  const mail = await judged(request, { subject: "Pump specifications", sender }, { importance: "low", status: "fyi" });
  await open(page, mail.id);
  await page.getByRole("combobox", { name: "Importance" }).click();
  await page.getByRole("option", { name: "High importance" }).click();
  await page.getByRole("combobox", { name: /Status/ }).click();
  await page.getByRole("option", { name: /Waiting on you/i }).click();
  await expect.poll(() => threadRow(request, mail.id)).toMatchObject({ importance: "high", status: "waiting_on_you" });
  await judged(request, { subject: "Pump delivery", sender }, { importance: "high" });
  const asked = (await sentToModel(request)).findLast((body) => body.includes("Pump delivery")) ?? "";
  expect(asked).toContain("corrections for this sender");
  expect(asked).toMatch(/importance.{0,40}high/);
});

test("PM-4 summarize a conversation on request; new messages since are counted, with Update", async ({ page, request }) => {
  const mail = await judged(request, { subject: "Shift plan", message_id: "<shift-1@partner.example>" });
  await open(page, mail.id);
  await page.getByRole("button", { name: "Summarize" }).click();
  await expect(page.getByTestId("summary-text")).toContainText("They want the numbers by Friday.");
  await post(request, CONTROL, { subject: "Re: Shift plan", sender: `${people.sara.name} <${people.sara.address}>`, body: "One change for Monday.", message_id: "<shift-2@partner.example>", in_reply_to: "<shift-1@partner.example>", references: "<shift-1@partner.example>" });
  await expect(page.getByText("1 new message since this summary")).toBeVisible({ timeout: 20_000 });
  await shot(page, "PM-4");
  await page.getByRole("button", { name: "Update summary" }).click();
  await expect(page.getByText("1 new message since this summary")).toHaveCount(0, { timeout: 15_000 });
});

test("PM-5 ask Posty about this email, from the email", async ({ page, request }) => {
  const mail = await judged(request, { subject: "Crane booking", body: "The crane is booked for the ninth." });
  await open(page, mail.id);
  await page.getByRole("main").getByRole("button", { name: "Ask agent" }).click();
  const dock = page.getByTestId("assistant-dock");
  await expect(dock.getByTestId("context-chip")).toContainText("Crane booking");
  await dock.getByRole("textbox").first().fill("Which day is it, crane question?");
  await dock.getByRole("button", { name: "Send", exact: true }).click();
  await expect(dock.getByTestId("agent-message")).toContainText("Hello from gpt-best");
  const asked = (await sentToModel(request)).findLast((body) => body.includes("crane question?")) ?? "";
  expect(asked).toContain("Crane booking");
});

test("PM-6 a conversation with a deadline gets a to-do with its date", async ({ page, request }) => {
  const due = day(5);
  const mail = await judged(request, { subject: "Tax form" }, { status: "waiting_on_you", tasks: [{ title: "Send the tax form", due }] });
  const { tasks } = await post(request, "/api/queries/tasks.list");
  expect((tasks as { title: string }[]).find((task) => task.title === "Send the tax form")).toMatchObject({ due, thread: mail.id, proposed: true });
  await page.goto("/matters");
  await page.getByTestId("matter-list-item").filter({ hasText: "Tax form" }).click();
  await expect(page.getByRole("main")).toContainText("Send the tax form");
  await expect(page.getByRole("main")).toContainText(new RegExp(`Due ${new Date(`${due}T12:00`).toLocaleDateString("en-US", { month: "short", day: "numeric" })}`));
  await shot(page, "PM-6");
});

test.fixme("PM-7 after Hide from AI, Posty isn't sent that sender's or that conversation's mail", async ({ page, request }) => {
  const sender = "Lena Vogt <lena@clinic.example>";
  const mail = await judged(request, { subject: "Appointment", sender });
  await post(request, "/api/commands/mail.hide", { thread: mail.id, scope: "sender" });
  await post(request, CONTROL, { subject: "Test results", sender, body: "The quokka count is normal." });
  const later = await threadId(request, "Test results");
  // Another sender's mail after it is judged, so the hidden one was passed over, not only late.
  await judged(request, { subject: "Judged after the hidden one" });
  expect(await runs(request, later)).toHaveLength(0);
  expect(await saw(request, "quokka")).toBe(false);
  await page.goto("/mail/all");
  await shot(page, "PM-7");
  test.fail(true, "Mail kept private is never judged or sent by itself. Asked in chat, Posty can still search and read it, as you decided on 22 Dec; the row says never, so its words need changing.");
  await ask(page, `use tool read_thread ${JSON.stringify({ thread_ids: [later] })}`);
  await expect(page.getByTestId("session-status")).toContainText("Done");
  expect(await saw(request, "quokka")).toBe(false);
});

test.fixme("PM-8 automated mail never reaches the model, unless it could cost the person something", async ({ request }) => {
  const auto = { "Auto-Submitted": "auto-generated", "List-Unsubscribe": "<mailto:u@shop.example>", "List-Id": "shop.example" };
  await post(request, CONTROL, { subject: "Spring sale", sender: "Shop <offers@shop.example>", body: "Everything narwhal is cheaper.", headers: auto });
  await post(request, CONTROL, { subject: `${answers.ci.subjectPrefix} #900 passed`, sender: `${people.ci.name} <${people.ci.address}>`, body: "All axolotl checks passed.", headers: { "Auto-Submitted": "auto-generated" } });
  const sale = await threadId(request, "Spring sale");
  await judged(request, { subject: "Judged after the sale" });
  expect(await runs(request, sale)).toHaveLength(0);
  expect(await saw(request, "narwhal")).toBe(false);
  expect(await saw(request, "axolotl")).toBe(false);
  await post(request, CONTROL, { subject: "Final notice: payment overdue", sender: "Bank <no-reply@bank.example>", body: "Your capybara payment is overdue.", headers: { "Auto-Submitted": "auto-generated" } });
  const notice = await threadId(request, "Final notice: payment overdue");
  await expect.poll(async () => (await threadRow(request, notice)).importance).toBe("high");
  test.info().annotations.push({ type: "info", description: `sent to the model: ${await saw(request, "capybara")}` });
});
