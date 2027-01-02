import { expect, test, type APIRequestContext, type Locator, type Page } from "@playwright/test";
import { IMAP_PORT, MAIL_CONTROL, SMTP_PORT } from "./ports";

const USER = "tester@example.com";
const CONTROL = MAIL_CONTROL;
const post = async (request: APIRequestContext, path: string, data: unknown = {}) => {
  const response = await request.post(path, { data });
  expect(response.ok(), await response.text()).toBe(true);
  const text = await response.text();
  return text ? JSON.parse(text) : {};
};

test.beforeAll(async ({ request }) => {
  const selection = await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/Organization` } });
  if (!selection.ok()) expect((await selection.json()).code).toBe("home.already_open");
  await post(request, "/api/commands/onboarding.finish");
});

test("Exact filing, Important, archive Undo and Restore work together", async ({ page, request }) => {
  await post(request, "/api/commands/mail.accounts.save", { name: "organization", profile: { label: "Test mail", imap: { host: "127.0.0.1", port: IMAP_PORT, secure: false }, smtp: { host: "127.0.0.1", port: SMTP_PORT, secure: false }, auth: { user: USER } }, password: "test-password" });
  await expect.poll(async () => (await post(request, "/api/queries/mail.status")).state).toBe("live");
  await post(request, "/api/commands/categories.save", { name: "PLM", mode: "exact", subject: "[PLM]", in_priority: false });
  // PLM ships on the Kept private side, whose mail stays out of Important; this one is read by the AI.
  await post(request, "/api/commands/categories.update", { name: "PLM", ai_reads: true });
  const subject = `[PLM] Organization ${Date.now()}`;
  await post(request, CONTROL, { subject });
  let id = 0;
  await expect.poll(async () => {
    const rows = (await post(request, "/api/queries/threads.list", { folder: "all" })).threads;
    id = rows.find((row: { subject: string; id: number }) => row.subject === subject)?.id ?? 0;
    return id;
  }).toBeGreaterThan(0);
  await page.goto("/mail/priority");
  await expect(page.getByRole("link", { name: subject, exact: false })).toHaveCount(0);
  await post(request, "/api/commands/thread.setImportance", { id, importance: "high" });
  await page.goto("/mail/important");
  await expect(page.getByText(subject, { exact: true })).toBeVisible();
  await page.getByText(subject, { exact: true }).click();
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await page.getByText("Undo", { exact: true }).click();
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "inbox" })).threads.some((row: { id: number }) => row.id === id)).toBe(true);
  await page.goto(`/mail/thread/${id}`);
  await page.getByRole("button", { name: "Archive", exact: true }).click();
  await page.goto(`/mail/archive/${id}`);
  await page.getByRole("button", { name: "Restore to inbox", exact: true }).click();
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "important" })).threads.some((row: { id: number }) => row.id === id)).toBe(true);
  const restored = await post(request, "/api/queries/thread.get", { id });
  expect(restored.thread.category).toBe("PLM");
  expect(restored.thread.importance).toBe("high");
});

test("an empty Smart folder can be changed to Exact by supplying a prefix", async ({ page, request }) => {
  const name = `Mode test ${Date.now()}`;
  await post(request, "/api/commands/categories.save", { name, mode: "smart" });
  // Folders have one home: the Folders page, where Edit opens the same dialog as New folder.
  await page.goto("/mail/folders");
  const row = page.getByTestId("folder-row").filter({ hasText: name });
  await row.hover();
  await row.getByRole("button", { name: `Edit ${name}` }).click();
  const dialog = page.getByRole("dialog", { name: "Edit folder" });
  await dialog.getByRole("radio", { name: "Rule", exact: true }).click();
  await dialog.getByRole("textbox", { name: "Subject starts with" }).first().fill("[MODE]");
  await dialog.getByRole("textbox", { name: "Subject starts with" }).first().press("Enter");
  await dialog.getByRole("button", { name: "Save", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect.poll(async () => (await post(request, "/api/queries/categories.list")).categories.find((folder: { name: string }) => folder.name === name)?.mode).toBe("exact");
  await expect(row).toContainText("Subject starts with “[MODE]”");
});

test("Priority, Inbox, Important and Starred are separate views", async ({ page, request }) => {
  const rows = (await post(request, "/api/queries/threads.list", { folder: "all" })).threads;
  const target = rows[0];
  await post(request, "/api/commands/thread.setFlag", { id: target.id, flagged: true });
  await page.goto("/mail/starred");
  await expect(page.getByRole("link", { name: "Read by Posty", exact: false }).first()).toBeVisible();
  await page.getByRole("button", { name: "More" }).click();
  await expect(page.getByRole("link", { name: "Important", exact: false }).first()).toBeVisible();
  await expect(page.getByText(target.subject, { exact: true })).toBeVisible();
  await page.getByText(target.subject, { exact: true }).click();
  await page.getByRole("button", { name: "Remove star", exact: true }).click();
  // Other tests star mail too, so check this one left the view rather than that it's empty.
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "starred" })).threads.some((row: { id: number }) => row.id === target.id)).toBe(false);
});

/** A folder's row, from the menu of whichever home holds it: the sidebar shows homes, not folders. */
async function folderIn(page: Page, name: string): Promise<Locator> {
  for (const home of ["Read by Posty", "Kept private"]) {
    await page.locator("nav").getByRole("link", { name: home, exact: true }).hover();
    const link = page.getByRole("dialog", { name: `${home} and its folders` }).getByRole("link", { name, exact: false });
    if (await link.first().waitFor({ timeout: 3_000 }).then(() => true, () => false)) return link.first();
  }
  throw new Error(`No folder called ${name} in either home`);
}

test("folder and category context menus perform scoped operations", async ({ page, request }) => {
  await page.goto("/mail/all");
  // Drafts shows only when there are drafts; the rest wait under More, open here because All mail is.
  for (const href of ["priority", "inbox", "kept", "important", "starred", "all", "archive", "trash"]) {
    await page.locator(`nav a[href='/mail/${href}']`).click({ button: "right" });
    await expect(page.getByRole("menuitem", { name: "Mark all as read", exact: true })).toBeVisible();
    // A click opens it, so the menu doesn't offer Open.
    await expect(page.getByRole("menuitem", { name: "Open", exact: true })).toHaveCount(0);
    await page.keyboard.press("Escape");
  }
  // Sent has nothing to mark read or change, so no menu.
  await page.locator("nav a[href='/mail/sent']").click({ button: "right" });
  await expect(page.getByRole("menu")).toHaveCount(0);
  await page.keyboard.press("Escape");
  // Priority's side menu chooses what it shows, and stays open to tick several.
  await page.locator("nav a[href='/mail/priority']").click({ button: "right" });
  await page.getByRole("menuitem", { name: "What Priority shows", exact: true }).click();
  await expect(page.getByRole("menuitemcheckbox", { name: "Waiting on you", exact: true })).toHaveAttribute("aria-checked", "true");
  // The side menu sits just beside its menu, never over it.
  const [main, side] = await Promise.all((await page.getByRole("menu").all()).map((menu) => menu.boundingBox()));
  const gap = side!.x - (main!.x + main!.width);
  expect(gap).toBeGreaterThanOrEqual(0);
  expect(gap).toBeLessThanOrEqual(2);
  // Several can be ticked, so the tick boxes are square, not round.
  const mark = page.getByRole("menuitemcheckbox", { name: "Waiting on you", exact: true }).locator("span[aria-hidden]").first();
  const [radius, width] = await mark.evaluate((node) => [parseFloat(getComputedStyle(node).borderTopLeftRadius), node.getBoundingClientRect().width]);
  expect(radius).toBeLessThan(width! / 2);
  await page.getByRole("menuitemcheckbox", { name: "Mail not in any folder", exact: true }).click();
  await expect(page.getByRole("menuitemcheckbox", { name: "Mail not in any folder", exact: true })).toHaveAttribute("aria-checked", "true");
  await expect.poll(async () => (await post(request, "/api/queries/settings.get")).priority_shows).toEqual(["waiting_on_you", "waiting_on_others", "important", "unfiled"]);
  await page.getByRole("menuitem", { name: "Reset to default", exact: true }).click();
  await expect.poll(async () => (await post(request, "/api/queries/settings.get")).priority_shows).toEqual(["waiting_on_you", "waiting_on_others", "important"]);
  await page.locator("nav a[href='/mail/all']").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Mark all as read", exact: true }).click();
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "all" })).threads.every((row: {unread_count:number}) => row.unread_count === 0)).toBe(true);
  let name = "Context menu test";
  await post(request, "/api/commands/categories.save", { name, mode: "exact", subject: "[MENU]", in_priority: false });
  const rows = (await post(request, "/api/queries/threads.list", { folder: "all" })).threads;
  const id = rows[0].id;
  await post(request, "/api/commands/thread.setCategory", { id, category: name });
  await post(request, "/api/commands/thread.setRead", { id, read: false });
  await page.reload();
  // A folder is in its home's menu, which opens on hover (2026-12 look).
  const category = () => folderIn(page, name);
  await (await category()).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Mark all as read", exact: true }).click();
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "all", category: name })).threads[0].unread_count).toBe(0);
  await (await category()).click({ button: "right" });
  for (const gone of ["Open", "Rename folder…", "Let the AI sort it", "Folder settings…", "File older mail here…"]) await expect(page.getByRole("menuitem", { name: gone, exact: true })).toHaveCount(0);
  await expect(page.getByRole("menuitemcheckbox", { name: "Show in Priority", exact: true })).toHaveCount(0);
  // Edit folder is the New folder dialog, filled from the folder: its name, rule lines and Show in Priority.
  await page.getByRole("menuitem", { name: "Edit folder…", exact: true }).click();
  const editing = page.getByRole("dialog", { name: "Edit folder" });
  await expect(editing.getByRole("combobox", { name: "Condition" }).first()).toHaveText(/Subject starts with/);
  await expect(editing.getByRole("button", { name: "Remove [MENU]" })).toBeVisible();
  await editing.getByRole("textbox", { name: "Name", exact: true }).fill("Renamed context category");
  await editing.getByRole("checkbox", { name: "Show in Priority" }).click();
  await editing.getByRole("button", { name: "Save", exact: true }).click();
  await expect(editing).toHaveCount(0);
  name = "Renamed context category";
  await expect.poll(async () => (await post(request, "/api/queries/categories.list")).categories.find((c: { name: string }) => c.name === name)?.in_priority).toBe(true);
  await expect(await category()).toBeVisible();
  await (await category()).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove folder…", exact: true }).click();
  await expect(page.getByRole("dialog")).toContainText("move to where it was");
  await page.getByRole("dialog").getByRole("button", { name: "Close", exact: true }).click();
  await expect(await category()).toBeVisible();
  await (await category()).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove folder…", exact: true }).click();
  const removing = page.getByRole("dialog").filter({ has: page.getByRole("button", { name: "Remove folder", exact: true }) });
  await removing.getByRole("button", { name: "Remove folder", exact: true }).click();
  await expect(removing).toHaveCount(0);
  // Gone from both homes' menus.
  for (const home of ["Read by Posty", "Kept private"]) {
    await page.locator("nav").getByRole("link", { name: home, exact: true }).hover();
    const menu = page.getByRole("dialog", { name: `${home} and its folders` });
    await expect(menu).toBeVisible();
    await expect(menu.getByRole("link", { name, exact: false })).toHaveCount(0);
  }
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "all" })).threads.some((row: {id:number}) => row.id === id)).toBe(true);
});


test("failed learning retries through the recovery command and exposes retry failures", async ({ page }) => {
  let attempts = 0;
  let recovered = false;
  await page.route("**/api/queries/mail.organization", (route) => route.fulfill({ json: { state: recovered ? "done" : "failed", interview: null, groups: [], missed: [], merges: [], suggestions: [], done: 0, total: 1, metrics: {} } }));
  await page.route("**/api/commands/mailAgent.retryLearning", (route) => {
    attempts += 1;
    if (attempts === 1) return route.fulfill({ status: 503, json: { code: "retry.unavailable", message: "Recovery temporarily unavailable" } });
    recovered = true;
    return route.fulfill({ json: { ok: true } });
  });
  await page.goto("/today");
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(page.getByText("Recovery temporarily unavailable", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Try again", exact: true }).click();
  await expect(page.getByText("Learning needs attention. Retry from Mail agent settings.", { exact: true })).toHaveCount(0);
  expect(attempts).toBe(2);
});

test("Folders in Settings list both homes, mark a new folder, and hold the Senders half", async ({ page }) => {
  const name = `Page test ${Date.now()}`;
  // The old address opens Settings › Mail › Folders and rules.
  await page.goto("/mail/folders");
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
  await expect(page.getByTestId("folders-reads")).toBeVisible();
  await expect(page.getByTestId("folders-kept")).toBeVisible();
  await page.getByRole("button", { name: "New folder", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "New folder" });
  // Steps (FO-10): a rule, then where, then the name.
  await dialog.getByRole("radio", { name: "Posty", exact: true }).click();
  await dialog.getByRole("textbox", { name: "What goes here" }).fill("Notes from the page test");
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("button", { name: "Next" }).click();
  await dialog.getByRole("textbox", { name: "Name" }).fill(name);
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  // The fresh row says so, and the notice opens its mail.
  await expect(page.getByTestId("folder-row").filter({ hasText: name })).toContainText("new");
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page).toHaveURL(/\/mail\/category\//);
  // The other half is where each sender's mail goes.
  await page.goto("/mail/folders");
  await page.getByRole("button", { name: "Senders", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Sort your mail" })).toBeAttached();
});
