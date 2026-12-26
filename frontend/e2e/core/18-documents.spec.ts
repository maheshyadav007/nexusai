import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { answers, openCoreHome, people, post, settle, shot } from "./mailbox";
import { findIn } from "../find";

// Section 18 of docs/CORE_FEATURES.md: the Documents page.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  // What's inside the attachments is read in the background.
  await expect.poll(async () => (await list(request, answers.search.attachmentWord)).length, { timeout: 60_000 }).toBe(1);
  await expect.poll(async () => (await list(request, answers.vendor.phrase)).length, { timeout: 60_000 }).toBeGreaterThan(4);
});

const list = async (request: APIRequestContext, query = "") => (await post(request, "/api/queries/documents.list", { query })).documents as { key: string; name: string }[];
const row = (page: Page, name: string, type?: string) => {
  const rows = page.getByTestId("document-row").filter({ hasText: name });
  return type ? rows.filter({ has: page.getByText(type, { exact: true }) }) : rows;
};
const open = async (page: Page, query = "") => {
  await page.goto(`/documents/all${query}`);
  await expect(page.getByTestId("document-row").first()).toBeVisible();
  await settle(page);
};
const upload = async (page: Page, name: string, text: string) => {
  await page.getByTestId("file-input").setInputFiles({ name, mimeType: "text/plain", buffer: Buffer.from(text) });
  await expect(row(page, name.replace(/\.\w+$/, ""))).toBeVisible();
};
const find = (page: Page) => page.getByRole("searchbox", { name: "Search documents" });
const menuOf = async (page: Page, target: ReturnType<typeof row>) => {
  await target.click({ button: "right" });
  return page.getByRole("menu").first();
};

test("DC-1 recent files, one line each: name, who it's from, type and when", async ({ page }) => {
  // Twelve files of one old month, among the real ones: the first eight, and the rest behind a line.
  const old = Array.from({ length: 12 }, (_, n) => ({ key: `m:9${n}:1`, name: `Ledger ${n + 1}.pdf`, size: 10, date: `2025-03-${String(28 - n).padStart(2, "0")}T09:00:00+00:00`, source: "email", from_name: "Sara Kim", sender: "skim@partner.example", thread_id: 1, status: "ok", folder: null, tags: [], risky: false }));
  await page.route("**/api/queries/documents.list", async (route) => {
    const response = await route.fetch();
    const json = await response.json();
    await route.fulfill({ json: { ...json, documents: [...json.documents, ...old], total: json.total + old.length } });
  });
  await open(page);
  const pdf = row(page, "review", "PDF").first();
  await expect(pdf).toContainText(people.priya.name);
  await expect(pdf.locator("time")).not.toBeEmpty();
  await expect(pdf, "the type has its own column").not.toContainText("review.pdf");
  await expect(row(page, "pantry")).toContainText(people.sara.name);
  await expect(page.getByRole("heading", { name: "March 2025" })).toBeVisible();
  await expect(row(page, "Ledger")).toHaveCount(8);
  await shot(page, "DC-1");
  await page.getByRole("button", { name: "4 more" }).click();
  await expect(row(page, "Ledger")).toHaveCount(12);
});

test("DC-2 search by name, by person and by words inside, with the line they're on", async ({ page }) => {
  await open(page);
  await findIn(page, "Search documents", answers.search.attachmentWord);
  await expect(page.getByTestId("document-row")).toHaveCount(1);
  await expect(row(page, "pantry").getByTestId("document-line")).toContainText("one kumquat");
  await expect(row(page, "pantry").locator("mark")).toHaveText(answers.search.attachmentWord);
  await shot(page, "DC-2");
  await findIn(page, "Search documents", "sara");
  await expect(page.getByTestId("document-row")).toHaveCount(1);
  await expect(row(page, "pantry").locator("mark")).toHaveText("Sara");
  await findIn(page, "Search documents", "chart");
  await expect(row(page, "chart", "PNG")).toBeVisible();
  await findIn(page, "Search documents", "giraffe-nothing");
  await expect(page.getByTestId("document-row")).toHaveCount(0);
});

test("DC-3 the page of the line being looked at stands in the margin", async ({ page }) => {
  await open(page);
  const beside = page.getByTestId("page-beside").locator("svg, .paper-text").first();
  await expect(beside).toHaveCount(0);
  const target = row(page, "review", "PDF").first();
  await target.hover();
  await expect(beside).toBeVisible();
  await page.waitForTimeout(400);
  const [paper, line] = [await beside.boundingBox(), await target.boundingBox()];
  expect(paper && line && paper.x + paper.width <= line.x, "it covers nothing").toBe(true);
  await shot(page, "DC-3");
  await page.getByRole("heading", { level: 1 }).hover();
  await expect(beside).toHaveCount(0);
  await page.setViewportSize({ width: 1000, height: 800 });
  await target.hover();
  await page.waitForTimeout(500);
  await expect(page.getByTestId("page-beside"), "no margin, no page").toBeHidden();
});

test("DC-4 a file opens in place, growing from its line, and going back finds the list as it was", async ({ browser }) => {
  const page = await (await browser.newContext({ baseURL: test.info().project.use.baseURL as string, viewport: { width: 1440, height: 900 }, reducedMotion: "no-preference" })).newPage();
  await open(page);
  const target = row(page, "review", "PDF").first();
  await target.hover();
  await expect(page.getByTestId("page-beside").locator("svg")).toBeVisible();
  await page.evaluate(() => {
    const widths: number[] = [];
    Object.assign(window, { widths });
    const look = () => {
      const paper = document.querySelector("[data-testid=file-pages] svg");
      if (paper) widths.push(paper.getBoundingClientRect().width);
      if (widths.length < 40) requestAnimationFrame(look);
    };
    look();
  });
  await target.click();
  const view = page.getByTestId("file-view");
  await expect(view.getByRole("heading", { name: "review" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => (window as unknown as { widths: number[] }).widths.length)).toBe(40);
  const widths = await page.evaluate(() => (window as unknown as { widths: number[] }).widths);
  expect(widths[0], "it starts small").toBeLessThan((widths.at(-1) ?? 0) / 2);
  await expect(page).toHaveURL(/open=/);
  await shot(page, "DC-4");

  const first = page.url();
  await page.keyboard.press("ArrowRight");
  await expect(page).not.toHaveURL(first);
  await page.keyboard.press("ArrowLeft");
  await expect(page).toHaveURL(first);
  await page.keyboard.press("Escape");
  await expect(view).toHaveCount(0);
  await expect(target.getByRole("button").first()).toBeFocused();

  await findIn(page, "Search documents", "review");
  await expect(row(page, "pantry")).toHaveCount(0);
  await target.click();
  await expect(view).toBeVisible();
  await page.goBack();
  await expect(view).toHaveCount(0);
  await expect(find(page)).toHaveValue("review");
  await page.context().close();
});

test("DC-5 opened, it says who it's from and its folder above its pages", async ({ page, request }) => {
  await post(request, "/api/commands/documents.saveFolders", { folders: ["Vendors"] });
  await open(page);
  await row(page, "review", "PDF").first().click();
  const view = page.getByTestId("file-view");
  await expect(view.getByRole("group", { name: /review, page 1 of/ })).toBeVisible();
  await expect(view.getByTestId("file-pages")).toContainText(answers.vendor.phrase);
  await view.getByRole("combobox", { name: "Folder" }).click();
  await page.getByRole("option", { name: "Vendors" }).click();
  await expect(page.getByText("Moved to Vendors", { exact: true })).toBeVisible();
  await expect(view.getByRole("combobox", { name: "Folder" })).toHaveText(/Vendors/);
  await shot(page, "DC-5");
  await view.getByRole("button", { name: people.priya.name }).click();
  await expect(page).toHaveURL(/\/mail\//);
  await expect(page.getByText(answers.vendor.subject).first()).toBeVisible();
});

test("DC-6 right-click has every action, and Remove only for what you added", async ({ page }) => {
  await open(page);
  await upload(page, "Shopping note.txt", "Buy a stapler.");
  let menu = await menuOf(page, row(page, "pantry"));
  for (const name of ["Ask Posty", "Open its mail", "Move to folder", "Download", "Only from mail"]) await expect(menu.getByRole("menuitem", { name })).toBeVisible();
  await expect(menu.getByRole("menuitem", { name: "Remove" })).toHaveCount(0);
  await shot(page, "DC-6");
  await menu.getByRole("menuitem", { name: "Only from mail" }).click();
  await expect(row(page, "Shopping note")).toHaveCount(0);
  await page.getByRole("button", { name: /Show all files/ }).click();

  menu = await menuOf(page, row(page, "Shopping note"));
  await expect(menu.getByRole("menuitem", { name: "Open its mail" })).toHaveCount(0);
  await menu.getByRole("menuitem", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(row(page, "Shopping note")).toHaveCount(0);

  menu = await menuOf(page, row(page, "pantry"));
  await menu.getByRole("menuitem", { name: "Open its mail" }).click();
  await expect(page.getByText(answers.search.attachmentSubject).first()).toBeVisible();
});

test("DC-7 folders: move with Undo, make, rename, order and remove, and the files stay", async ({ page, request }) => {
  await post(request, "/api/commands/documents.saveFolders", { folders: ["Vendors"] });
  await open(page);
  let menu = await menuOf(page, row(page, "pantry"));
  await menu.getByRole("menuitem", { name: "Move to folder" }).hover();
  await page.getByRole("menuitem", { name: "New folder" }).click();
  await page.getByRole("textbox", { name: "Folder name" }).fill("Kitchen");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Moved to Kitchen", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect.poll(async () => ((await list(request, "pantry"))[0] as unknown as { folder: string | null }).folder).toBeNull();
  await post(request, "/api/commands/documents.update", { key: (await list(request, "pantry"))[0]?.key, folder: "Kitchen", tags: [] });

  await page.getByRole("radio", { name: "Folders" }).click();
  const heading = (name: string) => page.getByRole("heading", { name: new RegExp(`^${name}`) });
  await expect(heading("Kitchen")).toBeVisible();
  await expect(row(page, "pantry")).toBeVisible();
  await shot(page, "DC-7");
  await heading("Kitchen").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Rename" }).click();
  await page.getByRole("textbox", { name: "Folder name" }).fill("Pantry room");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(heading("Pantry room")).toBeVisible();
  await heading("Pantry room").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Move up" }).click();
  await expect.poll(async () => (await post(request, "/api/queries/documents.list")).folders).toEqual(["Pantry room", "Vendors"]);
  await heading("Pantry room").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove folder" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove folder" }).click();
  await expect(heading("Pantry room")).toHaveCount(0);
  await page.getByRole("radio", { name: "Recent" }).click();
  await expect(row(page, "pantry")).toBeVisible();
});

test("DC-8 files are added with + or dropped on the page, and a refused one says why", async ({ page }) => {
  await open(page);
  await expect(page.locator("button[aria-label=\"Add files\"]")).toBeVisible();
  const drop = async (name: string, text: string) => {
    const data = await page.evaluateHandle(([name, text]) => {
      const held = new DataTransfer();
      held.items.add(new File([text ?? ""], name ?? ""));
      return held;
    }, [name, text]);
    for (const type of ["dragenter", "dragover", "drop"]) await page.getByTestId("file-list").dispatchEvent(type, { dataTransfer: data });
  };
  await drop("Dropped here.txt", "Dropped on the page.");
  await expect(row(page, "Dropped here")).toContainText("Uploaded");
  await drop("setup.exe", "MZ");
  await expect(page.getByTestId("upload-row").filter({ hasText: "setup.exe" }).getByRole("alert")).toContainText("can run programs");
  await shot(page, "DC-8");
});

test("DC-9 with reduced motion nothing grows or slides", async ({ page }) => {
  await open(page);
  const target = row(page, "review", "PDF").first();
  await target.hover();
  await expect(page.getByTestId("page-beside").locator("svg")).toBeVisible();
  await page.evaluate(() => {
    const places: string[] = [];
    Object.assign(window, { places });
    const look = () => {
      const paper = document.querySelector("[data-testid=file-pages] svg");
      if (paper) { const { left, width } = paper.getBoundingClientRect(); places.push(`${Math.round(left)} ${Math.round(width)}`); }
      if (places.length < 20) requestAnimationFrame(look);
    };
    look();
  });
  await target.click();
  await expect.poll(() => page.evaluate(() => (window as unknown as { places: string[] }).places.length)).toBe(20);
  expect(new Set(await page.evaluate(() => (window as unknown as { places: string[] }).places)).size).toBe(1);
  await shot(page, "DC-9");
});

test("DC-10 tick several files, then drag them to Posty, ask about them or move them together", async ({ page, request }) => {
  await post(request, "/api/commands/documents.saveFolders", { folders: ["Vendors"] });
  await open(page);
  const run = Date.now();
  const [alpha, beta, gamma] = [`Alpha ${run}`, `Beta ${run}`, `Gamma ${run}`] as const;
  for (const name of [alpha, beta, gamma]) await upload(page, `${name}.txt`, `${name} words`);
  const box = (name: string) => row(page, name).getByRole("checkbox");
  await expect(box(alpha), "at rest a row is only its words").toBeHidden();
  await row(page, gamma).hover();
  await box(gamma).click();
  // Shift takes every one between.
  await box(alpha).click({ modifiers: ["Shift"] });
  const bar = page.getByRole("toolbar", { name: "Selected documents" });
  await expect(bar).toContainText("3 selected");
  await shot(page, "DC-10");
  const from = (await row(page, beta).boundingBox())!;
  const pill = (await page.getByTestId("assistant-pill").boundingBox())!;
  await page.mouse.move(from.x + 80, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(pill.x + 20, pill.y + 10, { steps: 10 });
  const dock = page.getByTestId("assistant-dock");
  await expect(dock).toBeVisible();
  const to = (await dock.boundingBox())!;
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 6 });
  await page.mouse.up();
  await expect(dock.getByTestId("context-chip")).toHaveCount(3);
  await shot(page, "DC-10-asked");

  // The same from the menu on any ticked one, and it adds nothing twice.
  let menu = await menuOf(page, row(page, beta));
  await expect(menu.getByRole("menuitem")).toHaveText(["Ask Posty", "Move to folder"]);
  await menu.getByRole("menuitem", { name: "Ask Posty" }).click();
  await expect(dock.getByTestId("context-chip")).toHaveCount(3);
  await bar.getByRole("button", { name: "Move to folder" }).click();
  await page.getByRole("menu").getByText("Vendors", { exact: true }).click();
  await expect(page.getByText("3 documents moved to Vendors", { exact: true }).first()).toBeVisible();
  await page.getByRole("button", { name: "Undo" }).click();
  await expect.poll(async () => ((await list(request, String(run))) as { folder?: string | null }[]).filter((file) => file.folder).length).toBe(0);
  await page.keyboard.press("Escape");
  await bar.getByRole("button", { name: "Clear selection" }).click();
  await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible();
});
