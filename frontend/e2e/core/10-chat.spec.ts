import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openCoreHome, post, settle, shot } from "./mailbox";

// Section 10 of docs/CORE_FEATURES.md: the chat with Posty.

const SWITCH = "Switch conversation";

const newChat = async (request: APIRequestContext, title: string) => ((await post(request, "/api/commands/session.create", { title })) as { id: string }).id;
const openChat = async (page: Page, id: string) => {
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
};
/** The chat list, opened from the chat's title. */
const list = async (page: Page) => {
  await page.getByTestId("conversation-switcher").click();
  return page.getByRole("dialog", { name: SWITCH });
};
const row = (page: Page, title: string) => page.getByTestId("session-row").filter({ hasText: title });

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("PC-8 Past chats: search, pin, rename and delete, from the list and the Sessions page", async ({ page, request }) => {
  const seoul = await newChat(request, "Flights to Seoul");
  await newChat(request, "Weekly status report");
  await newChat(request, "Reply to Ana about sign-off");
  await post(request, "/api/commands/tasks.save", { title: "Book the flight" });
  await openChat(page, seoul);

  // The list: right-click a chat, or Shift F10 on it, for what can be done. No dots, and its time stays.
  let picker = await list(page);
  const line = picker.getByRole("listitem").filter({ hasText: "Weekly status report" });
  await line.hover();
  await expect(line.getByRole("button")).toHaveCount(1);
  await line.getByTestId("conversation-option").focus();
  await page.keyboard.press("Shift+F10");
  await expect(page.getByRole("menuitem")).toHaveText(["Pin", "Rename", "Delete"]);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("menuitem")).toHaveCount(0);
  await expect(picker).toBeVisible();
  await line.click({ button: "right" });
  await expect(page.getByRole("menuitem")).toHaveText(["Pin", "Rename", "Delete"]);
  await shot(page, "PC-8-menu");
  await page.getByRole("menuitem", { name: "Pin" }).click();
  await expect(picker.getByRole("group", { name: "Pinned" }).getByTestId("conversation-option")).toContainText(["Weekly status report"]);

  // Rename, from the list.
  await picker.getByRole("listitem").filter({ hasText: "Reply to Ana" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Rename" }).click();
  await expect(picker).toHaveCount(0);
  await page.getByRole("dialog", { name: "Rename chat" }).getByRole("textbox", { name: "Name" }).fill("Ana's sign-off");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Rename chat" })).toHaveCount(0);
  picker = await list(page);
  await expect(picker.getByText("Ana's sign-off")).toBeVisible();
  await picker.getByRole("textbox", { name: "Find a chat" }).fill("seoul");
  await expect(picker.getByTestId("conversation-option")).toHaveCount(1);
  await page.keyboard.press("Escape");

  // Still on top once everything is loaded again, on the Sessions page too.
  await page.goto("/agent/sessions");
  await settle(page);
  await expect(page.getByRole("region", { name: "Pinned" }).getByTestId("session-row")).toContainText(["Weekly status report"]);
  // Its groups fold as on Tasks, and stay as left.
  const pinned = page.getByRole("region", { name: "Pinned" });
  await pinned.getByRole("button", { name: /^Pinned/ }).click();
  await expect(pinned.getByTestId("session-row")).toHaveCount(0);
  await page.reload();
  await settle(page);
  await expect(pinned.getByRole("button", { name: /^Pinned/ })).toHaveAttribute("aria-expanded", "false");
  await pinned.getByRole("button", { name: /^Pinned/ }).click();
  await row(page, "Weekly status report").click({ button: "right" });
  await expect(page.getByRole("menuitem")).toHaveText(["Unpin", "Rename", "Delete"]);
  await page.keyboard.press("Escape");

  // Delete asks once; Cancel keeps it.
  await row(page, "Flights to Seoul").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Delete" }).click();
  const ask = page.getByRole("dialog", { name: "Delete “Flights to Seoul”?" });
  await expect(ask).toContainText("Tasks, memory and saved documents stay.");
  await ask.getByRole("button", { name: "Cancel" }).click();
  await expect(row(page, "Flights to Seoul")).toBeVisible();

  // Deleting the chat on screen leaves a new one in its place.
  await openChat(page, seoul);
  picker = await list(page);
  await picker.getByRole("listitem").filter({ hasText: "Flights to Seoul" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Delete" }).click();
  await shot(page, "PC-8");
  await ask.getByRole("button", { name: "Delete" }).click();
  await expect(page).toHaveURL(/\/agent\/sessions\/new\?view=full$/);
  await expect(ask).toHaveCount(0);
  picker = await list(page);
  await expect(picker.getByText("Weekly status report")).toBeVisible();
  await expect(picker.getByText("Flights to Seoul")).toHaveCount(0);
  await picker.getByText("Weekly status report").click();
  await expect(page).toHaveURL(/\/agent\/sessions\/[0-9a-f]{32}\?view=full$/);
  await (await list(page)).getByRole("button", { name: "New chat" }).click();
  await expect(page).toHaveURL(/\/agent\/sessions\/new\?view=full$/);
  await page.goto("/agent/sessions");
  await expect(row(page, "Weekly status report")).toBeVisible();
  await expect(row(page, "Flights to Seoul")).toHaveCount(0);
  const tasks = (await post(request, "/api/queries/tasks.list")).tasks as { title: string }[];
  expect(tasks.map((task) => task.title)).toContain("Book the flight");

  // An agent's own chat can only be opened, on Agents › Work.
  await page.goto("/agents?tab=chats");
  const agents = page.getByTestId("work-row").filter({ hasText: "Mail agent" }).first();
  await agents.click({ button: "right" });
  await expect(page.getByRole("menuitem")).toHaveCount(0);
});

test("PC-11 The chat says who you're talking to, in the panel and on the full page", async ({ page, request }) => {
  const id = await newChat(request, "PLM release status");
  await openChat(page, id);
  const header = page.getByTestId("conversation-switcher");
  await expect(header.getByTestId("chat-agent")).toHaveText("Posty");
  await expect(header.getByTestId("chat-title")).toHaveText("PLM release status");
  await expect(header.locator("svg").first()).toBeVisible();
  const [agent, title] = [await header.getByTestId("chat-agent").boundingBox(), await header.getByTestId("chat-title").boundingBox()];
  expect(agent!.x).toBeLessThan(title!.x);

  // The panel, where a new chat has the name alone.
  await page.goto("/agent/sessions");
  await settle(page);
  await row(page, "PLM release status").click();
  const dock = page.getByTestId("assistant-dock");
  await expect(dock.getByTestId("chat-agent")).toHaveText("Posty");
  await expect(dock.getByTestId("chat-title")).toHaveText("PLM release status");
  await shot(page, "PC-11");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await expect(dock.getByTestId("chat-agent")).toHaveText("Posty");
  await expect(dock.getByTestId("chat-title")).toHaveCount(0);

  // Another agent's chat is that agent's.
  await page.goto("/agents?tab=chats");
  await page.getByTestId("work-row").filter({ hasText: "Mail agent" }).first().getByRole("button").click();
  await expect(dock.getByTestId("chat-agent")).toHaveText("Mail agent");
  // The title still opens the list.
  await dock.getByTestId("conversation-switcher").click();
  await expect(page.getByRole("dialog", { name: SWITCH }).getByRole("textbox", { name: "Find a chat" })).toBeVisible();
});
