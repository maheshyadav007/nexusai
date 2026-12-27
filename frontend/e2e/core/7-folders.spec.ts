import { expect, test } from "@playwright/test";
import { answers, CONTROL, findRow, openCoreHome, people, post, settle, shot, threadId } from "./mailbox";

// Section 7 of docs/CORE_FEATURES.md: folders and rules.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("FO-1 make, nest, rename and delete a folder", async ({ page }) => {
  await page.goto("/mail/folders");
  await settle(page);
  const make = async (name: string, inside?: string) => {
    await page.getByRole("button", { name: "New folder" }).first().click();
    const dialog = page.getByRole("dialog", { name: "New folder" });
    // Steps: Mail › Inside › Name (FO-10).
    await dialog.getByRole("radio", { name: "Posty", exact: true }).click();
    await dialog.getByRole("textbox", { name: "What goes here" }).fill(`Mail about ${name}`);
    await dialog.getByRole("button", { name: "Next" }).click();
    if (inside) await dialog.getByRole("radio", { name: inside }).click();
    await dialog.getByRole("button", { name: "Next" }).click();
    await dialog.getByRole("textbox", { name: "Name", exact: true }).fill(name);
    await dialog.getByRole("button", { name: "Create", exact: true }).click();
    await expect(dialog).toBeHidden();
  };
  await make("Vendors");
  await expect(page.getByText("Vendors", { exact: true }).first()).toBeVisible();
  await make("Acme", "Vendors");
  await expect(page.getByText("Acme", { exact: true }).first()).toBeVisible();
  await shot(page, "FO-1");
  await page.getByText("Acme", { exact: true }).first().click({ button: "right" });
  await page.getByRole("menuitem", { name: /Edit folder/ }).click();
  const edit = page.getByRole("dialog");
  await edit.getByRole("textbox", { name: "Name", exact: true }).fill("Acme Corp");
  await edit.getByRole("button", { name: /Save/ }).click();
  await expect(page.getByText("Acme Corp", { exact: true }).first()).toBeVisible();
  await page.getByText("Acme Corp", { exact: true }).first().click({ button: "right" });
  await page.getByRole("menuitem", { name: /Remove folder/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: /Remove/ }).last().click();
  await expect(page.getByText("Acme Corp", { exact: true })).toHaveCount(0);
});

test("FO-2 move a conversation by menu, by drag onto a folder or Archive, and in bulk", async ({ page, request }) => {
  const subjects = [`${answers.filler.subjectPrefix} 20`, `${answers.filler.subjectPrefix} 21`, `${answers.filler.subjectPrefix} 22`];
  const ids = await Promise.all(subjects.map((subject) => threadId(request, subject)));
  const folderOf = async (id: number) => (await post(request, "/api/queries/thread.get", { id })).thread.category ?? null;
  await post(request, "/api/commands/categories.save", { name: "Moved here", mode: "smart", in_priority: false, description: "Moved by hand" });
  await page.goto("/mail/inbox");
  const row = await findRow(page, subjects[0]!);
  await row.click({ button: "right" });
  await expect(page.getByRole("menuitem", { name: /Move|Add to folder/ }), "move from the menu").toBeVisible();
  await page.keyboard.press("Escape");
  // Held over the page's name, its folders open, and the mail is dropped on one.
  const middle = async (locator: import("@playwright/test").Locator) => { const b = (await locator.boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2] as const; };
  const onto = async (from: import("@playwright/test").Locator) => {
    await page.mouse.move(...(await middle(from)));
    await page.mouse.down();
    await page.mouse.move(...(await middle(page.getByRole("heading", { level: 1 }).getByRole("button"))), { steps: 8 });
    const folder = page.getByRole("navigation", { name: "Folders in Read by Posty" }).getByRole("link", { name: /^Moved here/ });
    await expect(folder, "the folder to drop on").toBeVisible();
    await folder.scrollIntoViewIfNeeded();
    await page.mouse.move(...(await middle(folder)), { steps: 8 });
    await page.mouse.up();
  };
  const before = await folderOf(ids[0]!);
  await onto(row.getByRole("link").first());
  await expect.poll(() => folderOf(ids[0]!), { message: "dropped on the folder" }).toBe("Moved here");
  await shot(page, "FO-2");
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect.poll(() => folderOf(ids[0]!), { message: "Undo puts it back" }).toBe(before);
  // Ticked rows go together.
  for (const subject of subjects.slice(1)) {
    const ticked = await findRow(page, subject);
    await ticked.hover();
    await ticked.getByRole("checkbox").click();
  }
  await onto((await findRow(page, subjects[1]!)).getByRole("link").first());
  await expect.poll(async () => [await folderOf(ids[1]!), await folderOf(ids[2]!)], { message: "both ticked rows moved" }).toEqual(["Moved here", "Moved here"]);
  // Onto Archive in the sidebar: dragging over the folded More opens it on the way.
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const box = async (locator: import("@playwright/test").Locator) => { const b = (await locator.boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2] as const; };
  await page.mouse.move(...(await box((await findRow(page, subjects[0]!)).getByRole("link").first())));
  await page.mouse.down();
  await page.mouse.move(...(await box(nav.getByRole("button", { name: "More" }))), { steps: 8 });
  const archive = nav.getByRole("link", { name: "Archive", exact: true });
  await expect(archive, "More opened during the drag").toBeVisible();
  await page.mouse.move(...(await box(archive)), { steps: 8 });
  await page.mouse.up();
  await expect(page.getByText(/^Archived/).first(), "archived by drop").toBeVisible();
  await page.getByRole("button", { name: "Undo" }).first().click();
});

test("FO-3 'always put mail from this sender here' in two clicks", async ({ page, request }) => {
  // Sara's mail: no other check leans on where her mail goes.
  await post(request, "/api/commands/categories.save", { name: "Sara", mode: "smart", in_priority: false, description: "Mail from Sara" });
  await post(request, "/api/commands/thread.setCategory", { id: await threadId(request, answers.html.subject), category: "Sara" });
  await page.goto(`/mail/all/${await threadId(request, answers.html.subject)}`);
  await page.locator("[data-reading]").getByRole("heading", { level: 2 }).first().click({ button: "right" });
  const always = page.getByRole("menuitem", { name: `Always put mail from ${people.sara.name} in Sara` });
  await expect(always).toBeVisible();
  await shot(page, "FO-3");
  await always.click();
  await expect(page.getByText(`Mail from ${people.sara.name} now goes to Sara`).first()).toBeVisible();
});

test("FO-4 rules by sender: the Sort page groups mail by sender, each with Move to", async ({ page }) => {
  await page.goto("/mail/sort");
  await expect(page.getByRole("button", { name: /^Move .+ to$/ }).first()).toBeVisible();
  await expect(page.getByText("Jenkins").first()).toBeVisible();
  await shot(page, "FO-4");
});

test("FO-5 new mail matching a rule lands in its folder, says which rule, and can be marked wrong", async ({ page, request }) => {
  await post(request, "/api/commands/categories.save", { name: "Builds", mode: "exact", subject: "[Jenkins]", in_priority: false });
  const subject = `[Jenkins] Build #999 failed ${Date.now()}`;
  await post(request, CONTROL, { subject, sender: `${people.ci.name} <${people.ci.address}>` });
  const id = await threadId(request, subject);
  await expect.poll(async () => (await post(request, "/api/queries/thread.get", { id })).thread.category, { timeout: 30_000 }).toBe("Builds");
  await page.goto(`/mail/all/${id}`);
  await expect(page.getByText(/Builds/).locator("visible=true").first()).toBeVisible();
  await expect(page.getByText(/Matched the rule/).first(), "says a rule filed it").toBeVisible();
  await shot(page, "FO-5");
  await expect(page.getByRole("button", { name: /wrong|Remove from Builds|Not Builds/i }).first(), "This was wrong").toBeVisible();
});

test("FO-7 two groups in the sidebar; pointing at one lists its folders, actions on top, never beside its right-click menu", async ({ page }) => {
  await page.goto("/mail/all");
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  const home = nav.getByRole("link", { name: "Kept private", exact: true });
  const menu = page.getByRole("dialog", { name: "Kept private and its folders" });
  await home.hover();
  // No heading: the first things in it are its two actions, then a line, then its folders.
  await expect(menu.locator("a, button").first()).toHaveText("New folder");
  await expect(menu.locator("a, button").nth(1)).toHaveText("Manage folders");
  await expect(menu.getByText("Everything the AI never sees", { exact: false })).toHaveCount(0);
  await shot(page, "FO-7");
  // Right-click: only the row's own menu, even as the pointer keeps moving over the row.
  await home.click({ button: "right" });
  await expect(menu).toBeHidden();
  const box = (await home.boundingBox())!;
  for (let step = 0; step < 6; step++) {
    await page.mouse.move(box.x + 10 + step * 4, box.y + box.height / 2);
    await page.waitForTimeout(200);
  }
  await expect(page.getByRole("menu")).toBeVisible();
  await expect(menu).toBeHidden();
  await page.keyboard.press("Escape");
});

test("FO-8 a mail page's name opens every folder of its group with its count, a folder's own a step in", async ({ page, request }) => {
  await post(request, "/api/commands/categories.save", { name: "Suppliers", mode: "smart", description: "Mail from suppliers" });
  await post(request, "/api/commands/categories.save", { name: "Initech", mode: "smart", parent: "Suppliers", description: "Mail from Initech" });
  await post(request, "/api/commands/thread.setCategory", { id: await threadId(request, answers.vendor.subject), category: "Initech" });
  await page.goto("/mail/inbox");
  const name = page.getByRole("heading", { level: 1 }).getByRole("button");
  const list = page.getByRole("navigation", { name: "Folders in Read by Posty" });
  await expect(name).toHaveText("Read by Posty");
  await name.click();
  await expect(list.getByRole("link", { name: "All", exact: true })).toHaveAttribute("aria-current", "page");
  // A second click on the name closes it.
  await name.click();
  await expect(list).toHaveCount(0);
  await name.click();
  const [outer, inner] = [list.getByRole("link", { name: /^Suppliers/ }), list.getByRole("link", { name: /^Initech/ })];
  await expect(outer).toBeVisible();
  const left = (link: typeof outer) => link.locator("span").first().evaluate((el) => el.getBoundingClientRect().left);
  expect(await left(inner), "a folder inside another starts a step in").toBeGreaterThan(await left(outer));
  await inner.click();
  await expect(page).toHaveURL(/\/mail\/category\/Initech$/);
  await expect(list).toHaveCount(0);
  await expect(name).toHaveText("Initech");
  await expect(page.getByTestId("thread-row")).toHaveCount(1);
  // Long names and big counts, on a narrow window: nothing lies over anything else.
  await page.route("**/api/queries/categories.list", async (route) => {
    const real = await (await route.fetch()).json();
    const more = Array.from({ length: 30 }, (_, n) => ({ ...real.categories.find((one: { name: string }) => one.name === "Suppliers"), id: 9000 + n, name: `A folder with quite a long name for a header ${n}`, unread: 11_700 + n, count: 11_700 + n }));
    await route.fulfill({ json: { categories: [...real.categories, ...more] } });
  });
  await page.setViewportSize({ width: 900, height: 700 });
  await page.goto(`/mail/category/${encodeURIComponent("A folder with quite a long name for a header 3")}`);
  const bar = page.getByTestId("page-bar");
  await expect(name).toContainText("quite a long name");
  const [title, end] = [(await name.boundingBox())!, (await bar.getByRole("button", { name: "Filter this folder" }).boundingBox())!];
  expect(title.x + title.width).toBeLessThanOrEqual(end.x);
  await name.click();
  await expect(list.getByRole("link", { name: /header 29/ })).toContainText("11,729");
  await expect(list.getByRole("listitem")).toHaveCount(await list.getByRole("link").count() - 1);
  await shot(page, "FO-8");
});

test("FO-9 move a folder between Read by Posty and Kept private, with Undo", async ({ page, request }) => {
  await post(request, "/api/commands/categories.save", { name: "Side trip", mode: "smart", in_priority: false, description: "Trips" });
  await post(request, "/api/commands/categories.save", { name: "Side inner", mode: "smart", parent: "Side trip", in_priority: false, description: "Inner trips" });
  const side = async (name: string) => ((await post(request, "/api/queries/categories.list", {})).categories as { name: string; ai_reads?: boolean }[]).find((item) => item.name === name)?.ai_reads !== false;
  await page.goto("/mail/folders");
  const row = page.getByTestId("folder-row").filter({ hasText: /^Side trip/ }).first();
  await row.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Move to Kept private" }).click();
  await expect(page.getByText(/^Side trip is in Kept private now/).first()).toBeVisible();
  await shot(page, "FO-9");
  await expect.poll(() => side("Side trip"), { message: "kept from Posty" }).toBe(false);
  expect(await side("Side inner"), "its own folders go with it").toBe(false);
  await page.getByRole("button", { name: "Undo" }).first().click();
  await expect.poll(() => side("Side trip"), { message: "Undo puts it back" }).toBe(true);
  // And the other way, from Kept private.
  await post(request, "/api/commands/categories.update", { name: "Side trip", parent: "", ai_reads: false });
  await page.reload();
  await page.getByTestId("folder-row").filter({ hasText: /^Side trip/ }).first().click({ button: "right" });
  await page.getByRole("menuitem", { name: "Move to Read by Posty" }).click();
  await expect.poll(() => side("Side trip")).toBe(true);
  expect(await side("Side inner")).toBe(true);
});


test("FO-10 New folder is one fixed-size sheet of steps, opened where it was asked for", async ({ page, request }) => {
  // A folder in Read by Posty, so Inside has a group to fold.
  await post(request, "/api/commands/categories.save", { name: "Folded here", mode: "smart", in_priority: false, description: "Kept folded" });
  await page.goto("/mail/priority");
  await settle(page);
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  await nav.getByRole("link", { name: "Kept private", exact: true }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "New folder" }).click();
  const dialog = page.getByRole("dialog", { name: "New folder" });
  const height = async () => (await dialog.boundingBox())?.height ?? 0;
  // Mail: Posty can't file what it doesn't read, so only a rule here.
  await expect(dialog.getByRole("radio", { name: "Posty", exact: true })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "Next" })).toBeDisabled();
  const start = await height();
  await dialog.getByRole("textbox", { name: "Subject starts with" }).first().fill(answers.news.subjectPrefix);
  await dialog.getByRole("textbox", { name: "Subject starts with" }).first().press("Enter");
  await dialog.getByRole("button", { name: "Next" }).click();
  // Inside starts on the group it was opened from; the footer says how many move.
  await expect(dialog.getByRole("radio", { name: /^Kept private/ })).toBeChecked();
  // Folded but the group holding the pick: the other one is a line with its folder count.
  await expect(dialog.getByRole("button", { name: "Folders in Read by Posty" })).toHaveAttribute("aria-expanded", "false");
  await expect(dialog.getByRole("radio", { name: /^Read by Posty \d+ folders?$/ })).toBeVisible();
  await expect(dialog.getByRole("checkbox", { name: /^Move \d+ now$/ })).toBeChecked();
  expect(await height()).toBe(start);
  await dialog.getByRole("button", { name: "Next" }).click();
  const field = dialog.getByRole("textbox", { name: "Name", exact: true });
  // The step is called Name, so the field says it once, as its placeholder.
  await expect(field).toHaveAttribute("placeholder", "Folder name");
  await field.fill("Digests");
  // The field's focus ring (2px out, 2px off) has room inside the step and isn't cut at its edges.
  const pane = (await dialog.getByRole("region", { name: "Name" }).boundingBox())!;
  const box = (await field.boundingBox())!;
  expect(box.x - pane.x).toBeGreaterThanOrEqual(4);
  expect(pane.x + pane.width - (box.x + box.width)).toBeGreaterThanOrEqual(4);
  expect(await height()).toBe(start);
  await shot(page, "FO-10");
  // A finished step's name goes back to it.
  await dialog.getByRole("button", { name: /Mail$/ }).click();
  await expect(dialog.getByRole("textbox", { name: "Subject starts with" }).first()).toBeVisible();
  await dialog.getByRole("button", { name: /Name$/ }).click();
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("status").filter({ hasText: "Digests" }).first()).toBeVisible();
});
