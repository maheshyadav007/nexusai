import { expect, test, type Page } from "@playwright/test";
import { answers, findRow, openCoreHome, openFilter, people, post, review, settle, shot, threadId } from "./mailbox";

// Section 4 of docs/CORE_FEATURES.md: the mail list.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

const rows = (page: Page) => page.getByTestId("thread-row");
const row = (page: Page, subject: string) => rows(page).filter({ hasText: subject });

test("ML-1 rows show subject, then sender name, date, unread, attachment and star; the first line only in a search", async ({ page, request }) => {
  const id = await threadId(request, answers.vendor.subject);
  await post(request, "/api/commands/thread.setFlag", { id, flagged: true });
  await page.goto("/mail/all");
  const vendor = await findRow(page, answers.vendor.subject);
  await expect(vendor).toContainText(people.priya.name);
  await expect(vendor).toContainText(answers.vendor.subject);
  // Two lines (2026-12-14): the subject, then who it's from; no first line of the body.
  const words = (await vendor.innerText()).trim();
  expect(words.indexOf(answers.vendor.subject)).toBeLessThan(words.indexOf(people.priya.name));
  // Found by the folder's filter, a search, so the line from the message that matched shows.
  await expect(vendor).toContainText(/Message \d/);
  await expect(vendor.getByRole("img", { name: "Has attachments" })).toBeVisible();
  await expect(vendor.getByRole("img", { name: "Starred" })).toBeVisible();
  await expect(vendor).toContainText(/\d/);
  // Outside a search, no row carries a line of its body.
  await page.getByRole("searchbox", { name: "Filter this folder" }).fill("");
  await expect(page.getByTestId("thread-row").filter({ hasText: answers.vendor.subject })).not.toContainText(/Message \d/);
  const unopened = await findRow(page, `${answers.filler.subjectPrefix} 29`);
  await expect(unopened.locator("span.bg-accent-default"), "unread dot").toHaveCount(1);
  await shot(page, "ML-1");
});

test("ML-3 clicking a row opens it, and the row stays highlighted", async ({ page }) => {
  await page.goto("/mail/all");
  const target = await findRow(page, `${answers.filler.subjectPrefix} 7`);
  await target.getByText(`${answers.filler.subjectPrefix} 7`).click();
  await expect(page.getByRole("heading", { name: `${answers.filler.subjectPrefix} 7` })).toBeVisible();
  await expect(target.getByRole("link")).toHaveAttribute("aria-current", "page");
  await shot(page, "ML-3");
});

test("ML-4 select several conversations; select all takes the whole folder", async ({ page, request }) => {
  await page.goto("/mail/all");
  const checks = rows(page).getByRole("checkbox");
  await expect(checks.first(), "the tick box waits for the pointer").toBeHidden();
  await rows(page).nth(0).hover();
  await checks.nth(0).check();
  await expect(checks.nth(1), "once one is ticked, every row shows its box").toBeVisible();
  await checks.nth(2).click({ modifiers: ["Shift"] });
  await expect(page.getByText("3 selected"), "shift-click takes the rows between").toBeVisible();
  // It ticks once the whole folder has been read, a moment after the click.
  await page.getByRole("toolbar").getByRole("checkbox", { name: "Select all" }).click();
  const total = (await post(request, "/api/queries/threads.list", { folder: "all", limit: 1 })).total as number;
  await expect(page.getByText(`${total} selected`, { exact: true }), "select all takes the whole folder").toBeVisible();
  await shot(page, "ML-4");
});

test("ML-5 bulk bar: archive, delete, read, star, move", async ({ page }) => {
  await page.goto("/mail/all");
  await rows(page).first().hover();
  await rows(page).getByRole("checkbox").nth(0).check();
  for (const name of [/^Archive$/, /^Delete$/, /^Mark (un)?read$/, /^(Star|Remove star)$/, /^Move to/]) {
    await expect(page.getByRole("toolbar").getByRole("button", { name }), String(name)).toBeVisible();
  }
  await shot(page, "ML-5");
});

test("ML-6 hover actions on a row: archive, delete, read", async ({ page }) => {
  await page.goto("/mail/all");
  const first = rows(page).first();
  await first.hover();
  for (const name of [/Archive/, /Delete/, /Mark (un)?read/]) {
    await expect(first.getByRole("button", { name }), String(name)).toBeVisible();
  }
  await shot(page, "ML-6");
});

test("ML-7 right-click menu with the row's actions", async ({ page }) => {
  await page.goto("/mail/all");
  await rows(page).first().click({ button: "right" });
  const menu = page.getByRole("menu");
  for (const name of ["Archive", "Delete", /Mark (un)?read/, /Star|Unstar/]) {
    await expect(menu.getByRole("menuitem", { name })).toBeVisible();
  }
  await shot(page, "ML-7");
  await page.keyboard.press("Escape");
});

test("ML-8 archive from the list shows Undo, and Undo puts it back", async ({ page, request }) => {
  const subject = `${answers.filler.subjectPrefix} 3`;
  const id = await threadId(request, subject);
  await page.goto("/mail/all");
  await (await findRow(page, subject)).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Archive" }).click();
  const undo = page.getByRole("button", { name: "Undo" });
  await expect(undo).toBeVisible();
  await shot(page, "ML-8");
  await undo.click();
  await expect.poll(async () => (await post(request, "/api/queries/threads.list", { folder: "inbox", limit: 500 })).threads.some((r: { id: number }) => r.id === id)).toBe(true);
});

test("ML-9 keyboard: j/k move, Enter opens, e archives", async ({ page }) => {
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await settle(page);
  await page.locator("body").click({ position: { x: 700, y: 10 } });
  await page.keyboard.press("j");
  await page.keyboard.press("j");
  await page.keyboard.press("k");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/mail\/all\/\d+/);
  const opened = page.url();
  const second = rows(page).nth(1).getByRole("link");
  expect(opened.endsWith(((await second.getAttribute("href")) ?? "").split("/").pop() ?? "x"), "j j k lands on the second row").toBe(true);
  await shot(page, "ML-9");
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await settle(page);
  await page.keyboard.press("j");
  await page.keyboard.press("x");
  await expect(page.getByText("1 selected"), "x ticks the row in focus").toBeVisible();
  await page.keyboard.press("x");
  await page.keyboard.press("e");
  await expect(page.getByRole("button", { name: "Undo" }), "e archives, with Undo").toBeVisible();
});

test("ML-10 filter the folder: unread, starred, has attachment, and text", async ({ page }) => {
  await page.goto("/mail/all");
  await openFilter(page);
  await page.getByRole("searchbox", { name: "Filter this folder" }).fill(answers.search.subjectWord);
  await expect(rows(page)).toHaveCount(1);
  await page.getByRole("searchbox", { name: "Filter this folder" }).fill("");
  const unread = page.getByRole("button", { name: "Unread", exact: true });
  for (const button of [unread, page.getByRole("button", { name: "Starred", exact: true }), page.getByRole("button", { name: "Attachments", exact: true })]) await expect(button).toBeVisible();
  await unread.click();
  await expect(unread).toHaveAttribute("aria-pressed", "true");
  await expect(rows(page).first()).toBeVisible();
  await expect(rows(page).locator("span.bg-accent-default"), "only unread rows").toHaveCount(await rows(page).count());
  await shot(page, "ML-10");
});

test("ML-11 opening marks read; Mark unread brings the dot back", async ({ page }) => {
  const subject = `${answers.filler.subjectPrefix} 11`;
  await page.goto("/mail/all");
  await (await findRow(page, subject)).getByText(subject).click();
  await expect(page.getByRole("heading", { name: subject })).toBeVisible();
  await expect(row(page, subject).locator("span.bg-accent-default")).toHaveCount(0);
  await row(page, subject).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Mark unread" }).click();
  await expect(row(page, subject).locator("span.bg-accent-default")).toHaveCount(1);
  await shot(page, "ML-11");
});

test("ML-13 while rows are ticked, the reading side says how many", async ({ page }) => {
  await page.goto("/mail/all");
  await rows(page).first().hover();
  await rows(page).getByRole("checkbox").first().check();
  await rows(page).getByRole("checkbox").nth(1).check();
  await expect(page.getByRole("status").filter({ hasText: "2 conversations selected" })).toBeVisible();
  await shot(page, "ML-13");
});

test("ML-12 an AI chip only on rows where it says something new", async ({ page }) => {
  // Nothing is judged by a model in this mailbox, so the chips here are the rule and privacy ones.
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await review(page, "ML-12", "Chips on rows: only where they add something (judge on the real account, where Posty has judged mail)");
});

test("ML-14 a failed reload keeps the rows; a page that fails says so and retries", async ({ page, request }) => {
  test.setTimeout(60_000);
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  // Every reload fails while mail changes: the rows stay and the list never turns into an error.
  await page.route("**/api/queries/threads.list", (route) => route.fulfill({ status: 500, body: "{}" }));
  const id = await threadId(request, answers.vendor.subject);
  await post(request, "/api/commands/thread.setFlag", { id, flagged: false });
  await page.waitForTimeout(9_000);
  await expect(rows(page).first()).toBeVisible();
  await expect(page.getByText("Couldn't load your mail")).toHaveCount(0);
  await page.unroute("**/api/queries/threads.list");

  // A folder bigger than one page: the second page fails, says so, and Try again reads it again.
  let second = 0;
  await page.route("**/api/queries/threads.list", async (route) => {
    const body = route.request().postDataJSON() as { offset?: number };
    if ((body.offset ?? 0) === 0) {
      const real = await (await route.fetch()).json();
      return route.fulfill({ json: { ...real, total: 250 } });
    }
    second += 1;
    return route.fulfill({ status: 500, body: "{}" });
  });
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await page.locator("[data-under-bar]").first().evaluate((box) => box.scrollTo(0, box.scrollHeight));
  const failed = page.getByTestId("page-error");
  await expect(failed).toBeInViewport({ timeout: 20_000 });
  await shot(page, "ML-14");
  const before = second;
  await failed.getByRole("button", { name: "Try again" }).click();
  await expect.poll(() => second).toBeGreaterThan(before);
});

test("ML-15 a folder's filter has a Tags list from its subjects; ticking tags shows mail with any of them", async ({ page }) => {
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await page.getByRole("button", { name: "Filter this folder" }).click();
  const field = page.getByRole("searchbox", { name: "Filter this folder" });
  const tags = page.getByRole("button", { name: "Tags", exact: true });
  // Sized for a narrow list: the field keeps its line, every chip is the same height and stays inside.
  const box = (await field.boundingBox())!;
  const chips = await Promise.all(["Unread", "Starred", "Attachments"].map((name) => page.getByRole("button", { name, exact: true }).boundingBox()));
  for (const chip of [(await tags.boundingBox())!, ...chips.map((chip) => chip!)]) {
    expect(chip.y).toBeGreaterThanOrEqual(box.y + box.height + 4);
    expect(chip.x + chip.width).toBeLessThanOrEqual(box.x + box.width + 1);
    expect(Math.abs(chip.height - chips[0]!.height)).toBeLessThanOrEqual(1);
  }
  await tags.click();
  // "[Jenkins] Build 7" counts as the tag Jenkins, once per conversation.
  const jenkins = page.getByRole("group", { name: "Tags" }).getByRole("checkbox", { name: new RegExp(`^Jenkins\\s*${answers.ci.count}$`) });
  await jenkins.click();
  await expect(jenkins).toHaveAttribute("aria-checked", "true");
  await shot(page, "ML-15");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "Tags · 1", exact: true })).toBeVisible();
  await expect(rows(page)).toHaveCount(answers.ci.count);
  // All the chips on one line under the field, even in a narrow list.
  const ys = await Promise.all(["Tags · 1", "Unread", "Starred", "Attachments"].map(async (name) => (await page.getByRole("button", { name, exact: true }).boundingBox())!.y));
  expect(new Set(ys.map(Math.round)).size).toBe(1);
  for (const text of await rows(page).allInnerTexts()) expect(text).toContain("[Jenkins]");
  // Clearing them brings the whole folder back.
  await page.getByRole("button", { name: "Tags · 1", exact: true }).click();
  await page.getByRole("dialog", { name: "Tags" }).getByRole("button", { name: "Clear", exact: true }).click();
  await page.keyboard.press("Escape");
  await expect(rows(page).filter({ hasNotText: "[Jenkins]" }).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Tags", exact: true })).toBeVisible();
});

test("scrolling a big folder with rows of uneven height never breaks the list (React #185)", async ({ page }) => {
  // A thousand rows from the mailbox's first page, and some rows a few pixels taller, as an
  // emoji's fallback font makes them on Linux. Measuring whichever row was on top looped.
  await page.route("**/api/queries/threads.list", async (route) => {
    const body = route.request().postDataJSON() as { offset?: number };
    const real = await (await route.fetch({ postData: { ...body, offset: 0 } })).json();
    const offset = body.offset ?? 0;
    const threads = Array.from({ length: 100 }, (_, at) => ({ ...real.threads[at % real.threads.length], id: `${real.threads[at % real.threads.length].id}-${offset + at}` }));
    return route.fulfill({ json: { ...real, threads, total: 1000 } });
  });
  await page.goto("/mail/all");
  await expect(rows(page).first()).toBeVisible();
  await page.addStyleTag({ content: 'li[data-index$="7"] [data-row] { padding-bottom: 3px }' });
  const list = page.locator("[data-under-bar]").first();
  for (let step = 0; step < 60; step += 1) {
    await list.evaluate((box) => box.scrollBy(0, 700));
    await page.waitForTimeout(50);
  }
  await expect(page.getByText("This section hit a problem")).toHaveCount(0);
  await expect(rows(page).first()).toBeVisible();
});
