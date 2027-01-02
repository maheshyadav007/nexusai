import { closeSync, openSync, readdirSync, readFileSync, readSync, statSync } from "node:fs";
import { networkInterfaces } from "node:os";
import { join } from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { answers, ask, CONTROL, finished as done, openCoreHome, post, sentToModel, setPreset, shot, signIn, threadId } from "../mailbox";
import { APP, BACKEND } from "../../ports";

// Section 16 of docs/CORE_FEATURES.md: privacy and safety (called PV).

const tool = (name: string, input: Record<string, unknown>) => `use tool ${name} ${JSON.stringify(input)}`;
const mailSent = async (page: Page) => ((await (await page.request.get(CONTROL)).json()) as { raw: string }[]).filter((mail) => mail.raw.includes("Here they are.")).length;

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test.afterAll(async ({ request }) => {
  await setPreset(request, "auto");
});

test("PV-1 mail is kept on this computer in an encrypted database", async ({ request }) => {
  await post(request, "/api/queries/mail.status");
  const files: string[] = [];
  const walk = (folder: string) => {
    for (const entry of readdirSync(folder, { withFileTypes: true })) {
      const path = join(folder, entry.name);
      if (entry.isDirectory()) walk(path);
      else if (/\.(db|sqlite3?)(-wal)?$/.test(entry.name) && statSync(path).size) files.push(path);
    }
  };
  walk(join(process.env.E2E_HOME ?? "", "Core"));
  expect(files.length).toBeGreaterThan(0);
  const plain: string[] = [];
  for (const path of files) {
    const head = Buffer.alloc(16);
    const file = openSync(path, "r");
    readSync(file, head, 0, 16, 0);
    closeSync(file);
    if (head.toString().startsWith("SQLite format 3") || readFileSync(path).includes(answers.search.subject)) plain.push(path);
  }
  expect(plain, "databases anyone could read").toEqual([]);
  test.info().annotations.push({ type: "partial", description: "the databases are encrypted; that nothing but the model call leaves isn't checked (needs a network capture)" });
});

test("PV-2 Posty sends, moves and deletes nothing the setting doesn't allow", async ({ page, request }) => {
  const id = await threadId(request, `${answers.filler.subjectPrefix} 11`);
  const inbox = async () => ((await post(request, "/api/queries/threads.list", { folder: "inbox", limit: 500 })).threads as { id: number }[]).some((row) => row.id === id);
  const archive = tool("update_mail", { thread_ids: [id], move_to: "archive" });
  const before = await mailSent(page);
  expect(await inbox()).toBe(true);
  // Off, in Custom: refused. Ask: waits. Plan: never.
  await setPreset(request, "ask", { send_mail: "off", update_mail: "off" });
  for (const words of ["send an email", archive]) { await ask(page, words); await done(page); }
  expect(await inbox()).toBe(true);
  expect(await mailSent(page)).toBe(before);
  await setPreset(request, "ask", { send_mail: "ask", update_mail: "ask" });
  await ask(page, "send an email");
  await expect(page.getByTestId("prepared-message")).toHaveAttribute("data-state", "ready");
  await shot(page, "PV-2");
  await page.getByTestId("prepared-message").getByRole("button", { name: "Don't send" }).click();
  await expect(page.getByTestId("prepared-message")).toHaveAttribute("data-state", "dropped");
  await ask(page, archive);
  await expect(page.getByTestId("approval")).toBeVisible();
  await page.getByTestId("approval").getByRole("button", { name: "Deny" }).click();
  await done(page);
  await setPreset(request, "ask", { send_mail: "off", update_mail: "off" });
  for (const words of ["send an email", archive]) { await ask(page, words); await done(page); }
  expect(await inbox()).toBe(true);
  expect(await mailSent(page)).toBe(before);
  // Put back as they come, and Auto does it.
  await setPreset(request, "ask", { send_mail: "ask", update_mail: "allow" });
  await setPreset(request, "auto");
  await ask(page, archive);
  await done(page);
  expect(await inbox()).toBe(false);
});

test("PV-3 every action Posty took is listed, with Undo where possible", async ({ page, request }) => {
  const id = await threadId(request, `${answers.filler.subjectPrefix} 12`);
  const starred = async () => ((await post(request, "/api/queries/threads.list", { folder: "all", limit: 500 })).threads as { id: number; flagged: boolean }[]).find((row) => row.id === id)?.flagged;
  await ask(page, tool("update_mail", { thread_ids: [id], flagged: true }));
  await done(page);
  await expect.poll(starred).toBe(true);
  await ask(page, tool("create_tasks", { tasks: [{ title: "Listed in activity" }] }));
  await done(page);
  test.fail(true, "Activity lists file changes and commands only. What Posty does to mail or tasks isn't there, so it has no Undo there either.");
  await page.goto("/backoffice?section=activity");
  const rows = page.getByTestId("activity");
  await expect(rows.first()).toBeVisible();
  await shot(page, "PV-3");
  await expect(rows.filter({ hasText: /flag/i }).first()).toBeVisible();
  await expect(rows.filter({ hasText: /task/i }).first()).toBeVisible();
  await rows.filter({ hasText: /flag/i }).first().getByRole("button", { name: "Undo" }).click();
  await expect.poll(starred).toBe(false);
});

test("PV-4 sensitive data is masked before it goes to the model", async ({ page, request }) => {
  const mail = "ravi.k@corp.example";
  const phone = "+91 98450 12345";
  const sent = async (words: string) => (await sentToModel(request)).findLast((body) => body.includes(words)) ?? "";
  await ask(page, `Write to ${mail} or call ${phone}, masking check one`);
  await expect.poll(() => sent("masking check one")).not.toBe("");
  const one = await sent("masking check one");
  expect(one).not.toContain(mail);
  expect(one).not.toContain("98450");
  await expect(page.getByTestId("user-message")).toContainText(mail);
  await ask(page, "My password is hunter2Blue! and my Aadhaar is 2345 6789 0123, card 4111 1111 1111 1111, masking check two");
  await expect.poll(() => sent("masking check two")).not.toBe("");
  const two = await sent("masking check two");
  test.fail(true, "Email addresses, phone numbers and Samsung links are masked. Passwords, ID numbers and card numbers go to the model as they are.");
  for (const secret of ["hunter2Blue!", "2345 6789 0123", "4111 1111 1111 1111"]) expect(two).not.toContain(secret);
});

test("PV-5 the app is reachable only from this computer", async ({ request }) => {
  const addresses = Object.values(networkInterfaces()).flat().filter((one) => one && one.family === "IPv4" && !one.internal).map((one) => one!.address);
  test.skip(!addresses.length, "this computer is on no network");
  const answersOn = async (origin: string) => request.get(origin, { timeout: 3000 }).then((response) => response.status(), () => null);
  // A page of another site can't use it, and the backend listens on this computer alone.
  expect((await request.post(`${APP}/api/queries/threads.list`, { data: {}, headers: { origin: "https://evil.example" } })).status()).toBe(403);
  for (const address of addresses) expect(await answersOn(`http://${address}:${new URL(BACKEND).port}/api/health`), "the backend").toBeNull();
  for (const address of addresses) expect(await answersOn(`http://${address}:${new URL(APP).port}/today`), "the app").toBeNull();
});
