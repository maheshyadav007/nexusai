import { expect, test } from "@playwright/test";
import { answers, openCoreHome, post, settle, shot, threadId } from "./mailbox";

// Section 2 of docs/CORE_FEATURES.md. Each test is one feature, named by its ID.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("SH-1 sidebar: Today, Matters, Documents, Messenger; Mail: Priority, the two groups, Starred, Sent, More (All mail last); Integrations; Settings in the account menu", async ({ page }) => {
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await shot(page, "SH-1");
  for (const name of ["Today", "Matters", "Documents", "Messenger", "Priority", "Read by Posty", "Kept private", "Starred", "Sent", "Integrations"]) {
    await expect(nav.getByRole("link", { name, exact: true }), `${name} in the sidebar`).toBeVisible();
  }
  const more = nav.getByRole("button", { name: "More" });
  if ((await more.getAttribute("aria-expanded")) !== "true") await more.click();
  const places = await nav.getByRole("link").allInnerTexts();
  const last = ["Important", "Archive", "Trash", "All mail"].map((name) => places.findIndex((text) => text.startsWith(name)));
  expect(last.every((at) => at >= 0), "Important, Archive, Trash and All mail under More").toBe(true);
  expect(Math.max(...last), "All mail last").toBe(last[3]);
  // A second click closes More, even with the page you're on inside it.
  await nav.getByRole("link", { name: /^All mail/ }).click();
  await expect(page).toHaveURL(/\/mail\/all$/);
  await more.click();
  await expect(more).toHaveAttribute("aria-expanded", "false");
  await expect(nav.getByRole("link", { name: /^All mail/ })).toHaveCount(0);
  await page.getByTestId("account-menu-trigger").click();
  await expect(page.getByRole("menuitem", { name: /Settings/ }).first()).toBeVisible();
});

test("SH-2 unread counts beside the two groups match their unread conversations", async ({ page, request }) => {
  const unreadIn = async (folder: string) => ((await post(request, "/api/queries/threads.list", { folder, limit: 500 })).threads as { unread_count: number }[]).filter((row) => row.unread_count > 0).length;
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await shot(page, "SH-2");
  await expect(nav.getByRole("link", { name: "Read by Posty", exact: true })).toContainText(String(await unreadIn("reads")));
  await expect(nav.getByRole("link", { name: "Kept private", exact: true })).toContainText(String(await unreadIn("kept")));
});

test("SH-3 sidebar collapses, expands, and remembers", async ({ page }) => {
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const collapse = page.getByRole("button", { name: "Collapse sidebar" });
  await expect(collapse.or(page.getByRole("button", { name: "Expand sidebar" }))).toBeVisible();
  await settle(page);
  if (!(await collapse.isVisible())) await page.getByRole("button", { name: "Expand sidebar" }).click();
  await page.getByRole("button", { name: "Collapse sidebar" }).click();
  await expect(nav).not.toBeInViewport();
  await page.reload();
  await expect(page.getByRole("button", { name: "Expand sidebar" })).toBeVisible();
  await expect(nav).not.toBeInViewport();
  await page.getByRole("button", { name: "Expand sidebar" }).click();
  await expect(nav).toBeInViewport();
  await shot(page, "SH-3");
});

test("SH-4 back and forward (button, ⌘[ ⌘]) return to the list at the same scroll position", async ({ page }) => {
  await page.goto("/mail/all");
  const rows = page.getByTestId("thread-row");
  await expect(rows.first()).toBeVisible();
  await settle(page);
  // The list's own scrolling box: the nearest parent of a row that scrolls.
  const scrollTop = () => rows.first().evaluate((el) => {
    let box: HTMLElement | null = el.parentElement;
    while (box && box.scrollHeight <= box.clientHeight + 1) box = box.parentElement;
    return box?.scrollTop ?? 0;
  });
  await rows.first().hover();
  await page.mouse.wheel(0, 2500);
  await expect.poll(scrollTop).toBeGreaterThan(1000);
  const before = await scrollTop();
  // A row on screen, as a person would click: the virtual list also draws rows above the view.
  const onScreen = await rows.evaluateAll((all) => all.findIndex((row) => { const box = row.getBoundingClientRect(); return box.top > 200 && box.bottom < window.innerHeight; }));
  await rows.nth(onScreen).getByRole("link").first().click();
  await expect(page).toHaveURL(/\/mail\/all\/\d+/);
  await page.getByRole("button", { name: "Back" }).first().click();
  await expect(page).toHaveURL(/\/mail\/all$/);
  await expect.poll(scrollTop, { message: "scroll position kept" }).toBeGreaterThan(before - 200);
  await shot(page, "SH-4");
  // ⌘[ and ⌘] are the desktop window's (desktop/history-keys.cjs, tested there); they step the same
  // history as the browser's own Back and Forward, used here.
  await page.getByRole("button", { name: "Go forward", exact: true }).click();
  await expect(page, "forward goes to the conversation again").toHaveURL(/\/mail\/all\/\d+/);
  await page.goBack();
  await expect(page).toHaveURL(/\/mail\/all$/);
  await expect.poll(scrollTop, { message: "scroll kept through history too" }).toBeGreaterThan(before - 200);
});

test("SH-5 ⌘K opens search from any page", async ({ page }) => {
  for (const path of ["/today", "/mail/all", "/settings"]) {
    await page.goto(path);
    await settle(page);
    await page.keyboard.press("ControlOrMeta+k");
    await expect(page.getByRole("dialog", { name: "Search" }).getByRole("searchbox"), path).toBeVisible();
    await page.keyboard.press("Escape");
  }
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("dialog", { name: "Search" })).toBeVisible();
  await shot(page, "SH-5");
});

test("SH-6 beside the chat an opened mail takes the list's place, with a way back; nothing lies over it", async ({ page, request }) => {
  const id = await threadId(request, answers.vendor.subject);
  await page.goto(`/mail/all/${id}`);
  const reader = page.getByRole("heading", { name: answers.vendor.subject }).locator("xpath=ancestor::main[1]");
  await expect(reader).toBeVisible();
  const list = page.getByTestId("thread-row").first();
  await expect(list).toBeVisible();
  await page.getByRole("button", { name: /Ask Posty/ }).click();
  const chat = page.getByRole("region", { name: "Chat" });
  await expect(chat).toBeVisible();
  await expect(list).toBeHidden();
  await settle(page);
  await shot(page, "SH-6");
  const mail = (await reader.boundingBox())!;
  expect(mail.x + mail.width, "the mail ends where the chat starts").toBeLessThanOrEqual((await chat.boundingBox())!.x + 1);
  await page.getByRole("button", { name: "Back to the list", exact: true }).click();
  await expect(list).toBeVisible();
  await expect(chat).toBeVisible();
});

test("SH-7 a failed load shows an error with Try again, and an empty folder says so", async ({ page }) => {
  await page.route("**/api/queries/threads.list", (route) => route.fulfill({ status: 500, body: JSON.stringify({ code: "boom", message: "Something broke" }) }));
  await page.goto("/mail/all");
  await expect(page.getByRole("button", { name: /Try again|Retry/ })).toBeVisible({ timeout: 15_000 });
  await shot(page, "SH-7");
  await page.unroute("**/api/queries/threads.list");
  await page.getByRole("button", { name: /Try again|Retry/ }).click();
  await expect(page.getByTestId("thread-row").first()).toBeVisible();
  await page.goto("/mail/drafts");
  await expect(page.getByText(/No drafts/)).toBeVisible();
});

// Needs the backend to really stop and start again, which these tests can't do yet; the reconnect
// logic itself is covered by tests/eventStream.test.ts.
test.fixme("SH-8 losing the backend shows one banner, and it goes away when it's back", async () => {});

test("SH-9 keyboard: skip link first, visible focus, Esc closes the top layer", async ({ page }) => {
  await page.goto("/mail/all");
  await expect(page.getByTestId("thread-row").first()).toBeVisible();
  await settle(page);
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused();
  await page.keyboard.press("Tab");
  const outline = await page.evaluate(() => {
    const style = getComputedStyle(document.activeElement as Element);
    return style.outlineStyle !== "none" || style.boxShadow !== "none";
  });
  expect(outline, "the focused control shows focus").toBe(true);
  await page.keyboard.press("ControlOrMeta+k");
  await expect(page.getByRole("dialog", { name: "Search" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await shot(page, "SH-9");
});

test("SH-10 ? shows the keyboard shortcuts", async ({ page }) => {
  await page.goto("/mail/all");
  await page.locator("body").click({ position: { x: 5, y: 400 } });
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Shortcuts" })).toBeVisible();
  await shot(page, "SH-10");
});

test("SH-11 left bar: one row height with Today two rows tall, icons and words in line, only the page you're on is marked", async ({ page }) => {
  await page.goto("/today");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await expect(nav.getByRole("link", { name: "Kept private", exact: true })).toBeVisible();
  const rows = await nav.getByRole("link").evaluateAll((links) => links.map((link) => {
    const icon = link.querySelector("svg")!.getBoundingClientRect();
    return { name: link.textContent, height: link.getBoundingClientRect().height, icon: icon.left, solid: Boolean(link.querySelector("svg mask")), current: link.getAttribute("aria-current") === "page" };
  }));
  const [today, ...others] = rows;
  expect(new Set(others.map((row) => row.height)).size, "one height").toBe(1);
  expect(today!.height, "Today is about two rows").toBeGreaterThan(others[0]!.height * 1.6);
  expect(new Set(others.map((row) => row.icon)).size, "icons in one column").toBe(1);
  expect(rows.filter((row) => row.solid).map((row) => row.name)).toHaveLength(1);
  expect(rows.filter((row) => row.current).map((row) => row.name?.startsWith("Today"))).toEqual([true]);
  await shot(page, "SH-11");
});

test("SH-12 one frame: every page starts with the same header row, beside the sidebar's button, Back, Forward and search", async ({ page }) => {
  const pages = ["/matters", "/documents", "/messages", "/mail/all", "/mail/drafts", "/agent/sessions", "/agent/memory", "/agents", "/planner", "/agent/schedules", "/addons", "/search"];
  const rows: { path: string; top: number; height: number; name: number; size: string }[] = [];
  for (const path of pages) {
    await page.goto(path);
    const bar = page.getByTestId("page-bar").first();
    await expect(bar, path).toBeVisible();
    rows.push({ path, ...(await bar.evaluate((node) => { const box = node.getBoundingClientRect(); const name = node.querySelector("h1")!; return { top: box.top, height: box.height, name: name.getBoundingClientRect().left, size: getComputedStyle(name).fontSize }; })) });
  }
  for (const part of ["top", "height", "name", "size"] as const) expect(new Set(rows.map((row) => row[part])).size, `${part}: ${JSON.stringify(rows)}`).toBe(1);
  // What scrolls starts under the header, so its scrollbar does too, and the header stays.
  await page.setViewportSize({ width: 1280, height: 420 });
  for (const path of ["/planner", "/agent/schedules", "/documents"]) {
    await page.goto(path);
    const body = page.locator("[data-page-body]").first();
    await expect(body, path).toBeVisible();
    const bar = (await page.getByTestId("page-bar").first().boundingBox())!;
    expect((await body.boundingBox())!.y, path).toBeGreaterThanOrEqual(bar.y + bar.height);
    expect(await page.locator("#main").evaluate((main) => main.scrollHeight - main.clientHeight), `${path}: only the part under the header scrolls`).toBe(0);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  // Today has no header row: its greeting is the page's name, and the left bar says Today.
  await page.goto("/today");
  await expect(page.getByRole("heading", { level: 1, name: /^Good / })).toBeVisible();
  await expect(page.getByTestId("page-bar")).toHaveCount(0);
  // The app's name alone in the bar; under it the sidebar's button, Back, Forward, and search at the right.
  // Slid in for a look, the sidebar brings its own set over the page's.
  const button = (name: string) => page.getByRole("button", { name, exact: true }).last();
  const x = async (name: string) => (await button(name).boundingBox())!.x;
  const loom = async () => (await page.getByRole("banner").locator("[data-loom-name]").boundingBox())!.x;
  const title = async () => (await page.getByRole("heading", { level: 1, name: "Tasks" }).boundingBox())!.x;
  const edge = page.getByTestId("sidebar-edge");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await page.goto("/planner");
  await settle(page);
  await shot(page, "SH-12");
  // The mark is the woven disc in its thin ring, drawn whole beside the name.
  const mark = page.getByRole("banner").locator("[data-loom-mark]");
  await expect(mark).toBeVisible();
  await expect(mark.locator("circle[stroke]"), "the thin ring").toHaveAttribute("stroke-width", "2.8");
  await expect(page.getByRole("banner").getByRole("img", { name: "Loom", exact: true }), "the drawn name").toBeVisible();
  const places = async (first: string) => [await loom(), await x(first), await x("Back"), await x("Go forward")];
  const open = await places("Collapse sidebar");
  expect(open[1]!).toBeLessThan(open[2]!);
  expect(open[2]!).toBeLessThan(open[3]!);
  const search = (await nav.getByRole("button", { name: "Search", exact: true }).boundingBox())!;
  const row = (await button("Back").boundingBox())!;
  expect(search.y, "search is in the same row").toBe(row.y);
  expect(search.x + search.width, "at the sidebar's right end").toBeGreaterThan(245);
  await nav.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.getByRole("dialog", { name: "Search" }).getByRole("searchbox")).toBeVisible();
  await page.keyboard.press("Escape");
  // Put away, the buttons stay where they are and the page's name stands right after them.
  await button("Collapse sidebar").click();
  await page.mouse.move(800, 600);
  await settle(page);
  await expect(nav).not.toBeInViewport();
  expect(await places("Expand sidebar")).toEqual(open);
  expect(await title()).toBeGreaterThanOrEqual(open[3]! + row.width);
  expect(await title()).toBeLessThan(open[3]! + row.width + 24);
  await shot(page, "SH-12-closed");
  // Slid in for a look, from the edge or the name, nothing moves either.
  await edge.hover();
  await expect(button("Keep sidebar open")).toBeVisible();
  await settle(page);
  expect(await places("Keep sidebar open")).toEqual(open);
  await shot(page, "SH-12-peek");
  await page.mouse.move(800, 600);
  await expect(nav).not.toBeInViewport();
  await button("Loom, open the sidebar").hover();
  await expect(nav).toBeInViewport();
  await button("Loom, open the sidebar").click();
  // By keyboard alone: Enter puts it away and Enter again opens it, and so does the name.
  await button("Collapse sidebar").focus();
  await page.keyboard.press("Enter");
  await expect(button("Expand sidebar")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(button("Collapse sidebar")).toBeFocused();
  await page.keyboard.press("Enter");
  await button("Loom, open the sidebar").focus();
  await page.keyboard.press("Enter");
  await expect(button("Collapse sidebar")).toBeFocused();
  await expect(nav).toBeInViewport();
});

test.describe("by touch", () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });
  test("SH-14 on a phone-sized touch screen the sidebar goes away and comes back with a tap, and the bar's parts never lie over each other", async ({ page }) => {
    await page.goto("/planner");
    const apart = async (names: RegExp[]) => {
      const boxes = await Promise.all(names.map(async (name) => (await page.getByRole("button", { name }).first().boundingBox())!));
      for (let n = 1; n < boxes.length; n++) expect(boxes[n]!.x, String(names[n])).toBeGreaterThanOrEqual(boxes[n - 1]!.x + boxes[n - 1]!.width);
    };
    await apart([/^Collapse sidebar$/, /^Back$/, /^Go forward$/, /^Search$/]);
    await apart([/mention/i, /^Notifications/]);
    await page.getByRole("button", { name: "Collapse sidebar" }).tap();
    await expect(page.getByRole("navigation", { name: "Main navigation" })).not.toBeInViewport();
        await page.goto("/messages");
    const title = (await page.getByRole("heading", { level: 1, name: "Messenger" }).boundingBox())!;
    const back = (await page.getByRole("button", { name: "Back", exact: true }).boundingBox())!;
    expect(title.x, "the page's name is beside Back").toBeGreaterThanOrEqual(back.x + back.width);
    expect((await page.getByTestId("page-bar").getByRole("radiogroup").boundingBox())!.x, "and its views beside the name").toBeGreaterThanOrEqual(title.x + title.width);
    await apart([/^Loom, open the sidebar$/, /mention/i, /^Notifications/]);
    await page.getByRole("button", { name: "Loom, open the sidebar" }).tap();
    await expect(page.getByRole("button", { name: "Collapse sidebar" })).toBeVisible();
    await page.waitForTimeout(600);
    await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeInViewport();
  });
});

test("SH-13 a problem is behind the top bar's icon with Fix it, never in the letter, and the icon goes with it", async ({ page }) => {
  let health: unknown[] = [{ id: "mail", label: "Mail", state: "problem", detail: "Stopped coming in at 9:12 AM", link: "/settings?section=mail" }];
  await page.route("**/api/queries/cockpit.view", async (route) => route.fulfill({ json: { ...(await (await route.fetch()).json()), health } }));
  await page.goto("/today");
  await page.getByRole("button", { name: "1 problem" }).click();
  await expect(page.getByTestId("problem")).toContainText("Stopped coming in at 9:12 AM");
  await expect(page.getByTestId("problem").getByRole("link", { name: "Fix it" })).toHaveAttribute("href", "/settings?section=mail");
  await expect(page.getByRole("main")).not.toContainText("Stopped coming in");
  await shot(page, "SH-13");
  health = [];
  await page.reload();
  await expect(page.getByTestId("today-count").or(page.getByRole("heading", { name: /^Good / })).first()).toBeVisible();
  await expect(page.getByTestId("problems")).toHaveCount(0);
  // A question still on its way when the page closes isn't a failure.
  await page.unrouteAll({ behavior: "ignoreErrors" });
});
