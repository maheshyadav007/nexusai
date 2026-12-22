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

test("PV-6 another agent is connected, narrowed to some folders, switched off and removed, and reads only what's ticked", async ({ page, request, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/settings?section=general");
  await page.getByRole("radiogroup", { name: "Theme" }).getByRole("radio", { name: "Follow system" }).click();
  await page.goto("/addons");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await page.getByRole("menuitem", { name: "Agent that uses NexusAI" }).click();
  const sheet = page.getByTestId("connect-agent");
  await sheet.getByRole("textbox", { name: "Name" }).fill("Release agent");
  await expect(sheet.getByText("Available")).toBeVisible();
  await sheet.getByRole("button", { name: "Next" }).click();

  // Only Read by Posty and tasks at first, everything folded.
  await expect(sheet.getByRole("checkbox", { name: /^Read by Posty/ })).toBeChecked();
  await expect(sheet.getByRole("checkbox", { checked: true })).toHaveCount(2);
  await expect(sheet.getByRole("checkbox", { name: "Yours and suggested" })).toBeChecked();
  await expect(sheet.getByText("Read by Posty, tasks")).toBeVisible();
  await expect(sheet.getByRole("checkbox", { name: "Suppliers" })).toHaveCount(0);
  await both(page, "PV-6-access");
  // One folder instead, which brings the one in it.
  await sheet.getByRole("checkbox", { name: /^Read by Posty/ }).click();
  await sheet.getByRole("button", { name: "Folders in Read by Posty" }).click();
  await sheet.getByRole("checkbox", { name: "Suppliers" }).click();
  await sheet.getByRole("button", { name: "Folders in Suppliers" }).click();
  await expect(sheet.getByRole("checkbox", { name: "Supplier reviews" })).toBeChecked();
  await expect(sheet.getByText("2 folders, tasks")).toBeVisible();
  await both(page, "PV-6-folders");
  await sheet.getByRole("searchbox", { name: "Find a folder" }).fill("sign");
  await expect(sheet.getByRole("checkbox", { name: "Sign-offs" })).not.toBeChecked();
  await expect(sheet.getByRole("checkbox", { name: "Suppliers" })).toHaveCount(0);
  await sheet.getByRole("searchbox", { name: "Find a folder" }).fill("");
  await sheet.getByRole("button", { name: "Connect", exact: true }).last().click();

  // The setup, with its key, shown and copied this once.
  await expect(sheet.getByText("The key is shown once")).toBeVisible();
  await both(page, "PV-6-setup");
  await sheet.getByRole("button", { name: "Copy setup" }).click();
  const setup = JSON.parse(await page.evaluate(() => navigator.clipboard.readText())) as { mcpServers: { nexusai: { env: Record<string, string> } } };
  const key = setup.mcpServers.nexusai.env.NEXUSAI_MCP_KEY ?? "";
  expect(key).toMatch(/^nxa_/);
  await sheet.getByRole("button", { name: "Done" }).click();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  const row = page.getByTestId("integration-outside").filter({ hasText: "Release agent" });
  await expect(row).toContainText("Mail, tasks · Not used yet");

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
  await expect(page.getByRole("switch", { name: "Attachments" })).not.toBeChecked();
  await page.getByRole("button", { name: /^Folders/ }).click();
  const picks = page.getByRole("dialog", { name: "Folders" });
  await picks.getByRole("button", { name: "Folders in Kept private" }).click();
  await picks.getByRole("checkbox", { name: "Sign-offs" }).click();
  await expect(picks.getByRole("checkbox", { name: "Sign-offs" })).toBeChecked();
  await both(page, "PV-6-picks");
  await page.keyboard.press("Escape");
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
  await page.getByRole("button", { name: "More for Release agent" }).click();
  await page.getByRole("menuitem", { name: "Remove" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Remove" }).click();
  await expect(page).toHaveURL(/\/addons$/);
  await expect(page.getByTestId("integration-outside")).toHaveCount(0);
  expect((await ask(request, key, "list_tasks")).status).toBe(401);
});
