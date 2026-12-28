import { createServer } from "node:net";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { BACKEND } from "../ports";
import { answers, openCoreHome, post, shot } from "./mailbox";

// Section 15 of docs/CORE_FEATURES.md. Each test is one feature, named by its ID.

const FOLDERS = [
  { name: "Suppliers", conditions: [{ field: "subject", value: answers.vendor.subject }] },
  { name: "Supplier reviews", parent: "Suppliers", conditions: [{ field: "subject", value: "Nothing has this subject" }] },
  { name: "Schedules", conditions: [{ field: "subject", value: answers.long.subject }] },
  { name: "Sign-offs", ai_reads: false, conditions: [{ field: "subject", value: answers.search.subject }] },
];

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  for (const folder of FOLDERS) await post(request, "/api/commands/categories.save", { mode: "exact", description: "", in_priority: false, file_existing: true, ...folder });
});

// The other sections share this mailbox, so it's left as it was found.
test.afterAll(async ({ request }) => {
  for (const { name } of [...FOLDERS].reverse()) await post(request, "/api/commands/categories.remove", { name });
  await post(request, "/api/commands/settings.update", { theme: "nexus-light" });
});

/** A call as nexusai-mcp makes it, with the key the screen gave. */
const ask = async (request: APIRequestContext, key: string, name: string, args: unknown = {}) => {
  const response = await request.post(`${BACKEND}/api/mcp`, { headers: { authorization: `Bearer ${key}` }, data: { name, arguments: args } });
  return { status: response.status(), text: ((await response.json()) as { text?: string }).text ?? "" };
};

/** The screen in light and in dark, with Settings following the system. */
const both = async (page: Page, id: string) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", /dark/);
  await shot(page, `${id}-dark`);
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /dark/);
  await shot(page, id);
};

test("PV-6 an agent is ready to connect, renamed, narrowed to some folders, switched off and removed, and reads only what's ticked", async ({ page, request, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/settings?section=general");
  const followSystem = page.getByRole("radiogroup", { name: "Theme" }).getByRole("radio", { name: "Follow system" });
  await followSystem.click();
  // Picked only once it's saved; leaving sooner drops the save.
  await expect(followSystem).toBeChecked();
  await page.goto("/addons");
  // One is there from the start, not connected; Add makes another the same way.
  const mine = page.getByTestId("integration-outside").filter({ hasText: "My agent" });
  await expect(mine).toContainText("Read by Posty, tasks · Not connected yet");
  await expect(mine.getByRole("switch")).toHaveCount(0);
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("menuitem", { name: "Agent that uses NexusAI" }).click();
  await expect(page.getByRole("heading", { name: "Agent 2" })).toBeVisible();
  await page.getByRole("heading", { name: "Agent 2" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page).toHaveURL(/\/addons$/);

  // Its name is changed by clicking it; Escape keeps the old one.
  await mine.getByRole("link").click();
  await page.getByRole("button", { name: "My agent", exact: true }).click();
  await page.getByRole("textbox", { name: "Rename" }).fill("Nope");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "My agent", exact: true }).click();
  await page.getByRole("textbox", { name: "Rename" }).fill("Release agent");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Release agent" })).toBeVisible();

  // Its folders open beside each home, as in the sidebar. One folder instead of all brings the one in it.
  await page.getByRole("button", { name: /^Folders/ }).click();
  const picks = page.getByRole("dialog", { name: "Folders", exact: true });
  await expect(picks.getByRole("checkbox", { name: /^Read by Posty/ })).toBeChecked();
  await expect(picks.getByRole("checkbox", { checked: true })).toHaveCount(1);
  await picks.getByRole("checkbox", { name: /^Read by Posty/ }).click();
  await picks.getByRole("checkbox", { name: /^Read by Posty/ }).hover();
  const read = page.getByRole("dialog", { name: "Folders in Read by Posty" });
  await read.getByRole("checkbox", { name: "Suppliers" }).click();
  await read.getByRole("button", { name: "Folders in Suppliers" }).click();
  await expect(read.getByRole("checkbox", { name: "Supplier reviews" })).toBeChecked();
  await expect(picks.getByRole("checkbox", { name: /^Read by Posty/ })).toHaveAttribute("aria-checked", "mixed");
  await both(page, "PV-6-folders");
  await read.getByRole("searchbox", { name: "Find a folder" }).fill("sched");
  await expect(read.getByRole("checkbox", { name: "Schedules" })).not.toBeChecked();
  await expect(read.getByRole("checkbox", { name: "Suppliers" })).toHaveCount(0);
  // One Escape for the menu beside, one for the list.
  await page.keyboard.press("Escape");
  await expect(read).toHaveCount(0);
  await expect(picks).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(picks).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Folders 2 folders" })).toBeVisible();

  // The setup is always there, its key in dots. The first copy makes the key.
  const lines = page.getByLabel("Setup for the other agent");
  await expect(lines).toContainText("NEXUSAI_MCP_KEY");
  await expect(page.getByRole("switch", { name: "Use Release agent" })).toHaveCount(0);
  await page.getByRole("button", { name: "Copy setup" }).click();
  await expect(page.getByRole("switch", { name: "Use Release agent" })).toBeChecked();
  type Copied = { mcpServers: { "front-desk": { env: Record<string, string>; url: string; headers: Record<string, string> } } };
  const copied = async () => (JSON.parse(await page.evaluate(() => navigator.clipboard.readText())) as Copied).mcpServers["front-desk"];
  // The switch can be there a moment before the lines are copied.
  await expect(page.getByText("Setup copied").first()).toBeVisible();
  const key = (await copied()).env.NEXUSAI_MCP_KEY ?? "";
  expect(key).toMatch(/^nxa_\w/);
  await expect(lines).toContainText("nxa_••••••••");
  await expect(lines).not.toContainText(key);
  await both(page, "PV-6-setup");
  // Still there after a reload, for HTTP with the same key, and those lines work as they are.
  await page.reload();
  await page.getByRole("radio", { name: "Streamable HTTP" }).click();
  await expect(lines).toContainText("/mcp");
  await both(page, "PV-6-setup-http");
  await page.getByRole("button", { name: "Copy setup" }).click();
  await expect.poll(async () => (await copied()).headers?.Authorization).toBe(`Bearer ${key}`);
  const { url, headers } = await copied();
  const listed = await request.post(url, { headers: { ...headers, accept: "application/json, text/event-stream" }, data: { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} } });
  expect(await listed.text()).toContain("list_mail");
  // Any machine: the setup then has this computer's network address, and only the Front desk is there.
  await page.getByRole("radio", { name: "Any machine" }).click();
  await expect(page.getByText("Not encrypted")).toBeVisible();
  await expect(lines).not.toContainText("127.0.0.1");
  await both(page, "PV-6-any-machine");
  await page.getByRole("button", { name: "Copy setup" }).click();
  await expect.poll(async () => (await copied()).url).not.toContain("127.0.0.1");
  const far = (await copied()).url;
  const there = await request.post(far, { headers: { ...headers, accept: "application/json, text/event-stream" }, data: { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} } });
  expect(await there.text()).toContain("list_mail");
  expect((await request.get(new URL("/api/health", far).href)).status()).toBe(404);
  // Its port taken by another program: said on its page and its row, with what to do.
  const use = page.getByRole("switch", { name: "Use Release agent" });
  await use.click();
  await expect(use).not.toBeChecked();
  // Switched off, it lets go of the port a moment later.
  await expect.poll(() => request.get(far).then(() => true, () => false)).toBe(false);
  const other = createServer();
  await new Promise<void>((done) => { other.listen(Number(new URL(far).port), "127.0.0.1", done); });
  await use.click();
  const taken = "is taken by another program. Close it, then switch off and on.";
  await expect(page.getByRole("alert").filter({ hasText: taken })).toBeVisible();
  await page.goto("/addons");
  await expect(page.getByTestId("integration-outside")).toContainText(taken);
  await both(page, "PV-6-port-taken");
  await new Promise((done) => { other.close(done); });
  const again = page.getByTestId("integration-outside").getByRole("switch");
  await again.click();
  await expect(again).not.toBeChecked();
  await again.click();
  await expect(page.getByTestId("integration-outside")).not.toContainText(taken);
  await page.getByTestId("integration-outside").getByRole("link").click();
  await page.getByRole("radio", { name: "This computer only" }).click();
  await expect(lines).toContainText("127.0.0.1");
  // And from its row.
  await page.goto("/addons");
  await page.getByTestId("integration-outside").getByRole("button", { name: "Copy setup" }).click();
  await expect(page.getByRole("dialog", { name: "Setup for the other agent" }).getByRole("button", { name: "Copy setup" })).toBeVisible();
  await page.keyboard.press("Escape");
  const row = page.getByTestId("integration-outside").filter({ hasText: "Release agent" });
  await expect(row).toContainText("2 folders, tasks · Not used yet");

  // Its key reads the ticked folder and nothing else.
  const found = await ask(request, key, "list_mail");
  expect(found.text).toContain(answers.vendor.subject);
  expect(found.text).not.toContain(answers.long.subject);
  const thread = Number(/\[(\d+)\]/.exec(found.text)?.[1]);
  await ask(request, key, "read_thread", { thread_id: thread });
  expect((await ask(request, key, "search_mail", { query: answers.search.subjectWord })).text).toContain("Nothing found");
  await expect(row, "without a reload").toContainText(/Used \d/);
  await both(page, "PV-6-list");

  // Its page: what it did, and its limits, each holding from the next call.
  await row.getByRole("link").click();
  await expect(page.getByRole("heading", { name: "Release agent" })).toBeVisible();
  await expect(page.getByTestId("outside-call")).toHaveText([/^Searched “zephyr” · 0 found/, new RegExp(`^Opened “(Re: )?${answers.vendor.subject}”`), /^Listed mail · 1/]);
  await expect(page.getByRole("switch", { name: "Attachments and documents" })).not.toBeChecked();
  await page.getByRole("button", { name: /^Folders/ }).click();
  // By keyboard: the right arrow opens what's beside a row.
  await picks.getByRole("checkbox", { name: /^Kept private/ }).focus();
  await page.keyboard.press("ArrowRight");
  const kept = page.getByRole("dialog", { name: "Folders in Kept private" });
  await kept.getByRole("checkbox", { name: "Sign-offs" }).click();
  await expect(kept.getByRole("checkbox", { name: "Sign-offs" })).toBeChecked();
  await both(page, "PV-6-picks");
  // One Escape for the menu beside, one for the list.
  await page.keyboard.press("Escape");
  await expect(kept).toHaveCount(0);
  await expect(picks).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(picks).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Folders 3 folders" })).toBeVisible();
  await expect.poll(async () => (await post(request, "/api/queries/mcp.connections")).connections[0].kept_folders).toEqual(["Sign-offs"]);
  expect((await ask(request, key, "search_mail", { query: answers.search.subjectWord })).text).toContain(answers.search.subject);
  await page.getByRole("combobox", { name: "How far back" }).click();
  await page.getByRole("option", { name: "90 days" }).click();
  await expect.poll(async () => (await post(request, "/api/queries/mcp.connections")).connections[0].days).toBe(90);
  await both(page, "PV-6");
  await page.getByRole("switch", { name: "Mail", exact: true }).click();
  await expect.poll(async () => (await ask(request, key, "list_mail")).text).toContain("no tool");

  await page.getByRole("switch", { name: "Use Release agent" }).click();
  await expect.poll(async () => (await ask(request, key, "list_tasks")).status).toBe(403);
  await page.getByRole("heading", { name: "Release agent" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page).toHaveURL(/\/addons$/);
  await expect(page.getByTestId("integration-outside")).toHaveCount(0);
  expect((await ask(request, key, "list_tasks")).status).toBe(401);
});
