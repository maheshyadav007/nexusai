import { expect, test, type Page } from "@playwright/test";

const at = "2026-12-15T09:00:00Z";
const rooms = [
  { id: 1, name: "Product & design", last_text: "Can we review the launch plan?", unread: 2, pinned: true, marks: ["mentions_me"] },
  { id: 2, name: "Engineering", last_text: "The build is ready for review", unread: 0, pinned: false, marks: [] },
].map((room) => ({ source: "knox", source_name: "Knox", source_room_id: `r${room.id}`, kind: "group", messages: 1, tagged: 0, last_at: at, ai_level: "when_i_ask", reply_where: "nexusai", can_send: false, ...room }));

async function messenger(page: Page, kind: "done" | "question" | "failed" = "done") {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  // A stable local event connection: no real backend or account is touched.
  await page.addInitScript(() => {
    class ConnectedEvents {
      onopen: ((event: Event) => unknown) | null = null;
      onmessage = null;
      onerror = null;
      readyState = 1;
      constructor() { setTimeout(() => this.onopen?.(new Event("open")), 0); }
      close() { this.readyState = 2; }
    }
    window.EventSource = ConnectedEvents as unknown as typeof EventSource;
  });
  let pinned = true;
  let postyRules = { on_posty: true, on_me: false, direct_mode: "auto", behalf_mode: "plan" };
  await page.route("**/api/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    const input = route.request().postDataJSON() ?? {};
    if (path === "/api/sessions/chat") return route.fulfill({ contentType: "text/event-stream", headers: { "x-vercel-ai-ui-message-stream": "v1" }, body: 'data: {"type":"start","messageId":"next-answer"}\n\ndata: {"type":"finish","finishReason":"stop"}\n\ndata: [DONE]\n\n' });
    if (path === "/api/events") return route.fulfill({ contentType: "text/event-stream", body: ": connected\n\n" });
    if (path === "/api/home/status") return route.fulfill({ json: { state: "ready", lead_name: "Posty" } });
    if (path === "/api/health") return route.fulfill({ json: { latest_seq: 0 } });
    const room = { ...rooms.find((row) => row.id === (input.id ?? 1)), pinned, posty: postyRules };
    const data: Record<string, unknown> = {
      "permissions.modes": { active: "auto", modes: [{ id: "auto", name: "Auto / YOLO" }, { id: "plan", name: "Plan" }, { id: "confirm", name: "Confirm actions" }, { id: "custom", name: "Custom" }] },
      "settings.get": { theme: "nexus-light", density: "comfortable", text_size: "default", accent: "default", font: "inter", letter_font: "newsreader" },
      "models.status": { connected: false }, "models.providers": { providers: [] },
      "agents.cards": { cards: [{ id: "session", name: "Posty", handle: "posty" }] },
      "messages.rooms": { rooms: rooms.map((row) => row.id === 1 ? { ...row, pinned, posty: postyRules } : row) },
      "messages.roomSessions": { items: [{ room: 2, session: "s2", running: true, status: "running" }, ...(kind === "question" ? [{ room: 1, session: "s1", running: true, status: "waiting" }] : [])] },
      "messages.roomSession": { room: input.id, session: `s${input.id}` },
      "messages.room": { room, topic: "Launch coordination", members: [{ source_person_id: "@mahesh.yadav:matrix.local", display_name: "Mahesh Yadav" }, { source_person_id: "@mahesh.kumar:matrix.local", display_name: "Mahesh Yadav" }, { source_person_id: "@ana:matrix.local", display_name: "Ana Kim" }], first: 1, total: 1, messages: [{ id: input.id, number: 1, source_message_id: "m1", sender: "Ana Kim", sender_id: "@ana:matrix.local", from_me: false, sent_at: at, edited_at: null, deleted: false, text: "Can we review the launch plan?", kind: "text", reply_to: null, thread_root: null, tags: ["mentions_me"], reactions: [], attachments: [], versions: 1, meta: {}, seen: true }] },
      "session.get": { session: { id: input.id, title: "Room chat", agent: "session", status: kind === "failed" ? "failed" : kind === "question" ? "waiting" : "done", room: Number(String(input.id).slice(1)), origin: "person", model: null, effort: null, untrusted: true }, active: false, compactions: [], messages: [{ id: "answer", role: "assistant", metadata: { time: "2026-12-15T09:01:00Z" }, parts: kind === "question" ? [{ type: "tool-ask_user", toolCallId: "ask1", state: "input-available", input: { question: "Which launch date should I use?", options: ["Monday", "Friday"] } }] : kind === "failed" ? [{ type: "data-error", data: { text: "The research service is unavailable" } }] : [{ type: "text", text: "I reviewed the launch plan.\n\nThe remaining work is to confirm the launch date and assign an owner for the release checklist." }] }] },
      "session.context": { items: [] }, "session.queue": { items: [] },
      "approvals.list": { approvals: [] }, "team.tasks": { tasks: [] },
      "channel.list": { messages: [] }, "chat.entries": { slash: [], at: [] },
      "routines.list": { routines: [] }, "documents.list": { documents: [], total: 0 },
    };
    if (path.endsWith("messages.room.set")) {
      if (input.pinned !== undefined) pinned = Boolean(input.pinned);
      if (input.posty) postyRules = input.posty;
    }
    return route.fulfill({ json: data[path.split("/").at(-1)!] ?? {} });
  });
  await page.goto("/gallery/messages?room=1");
  await expect(page.getByRole("heading", { name: "Product & design", exact: true })).toBeVisible();
  await expect(page.getByTestId("room-posty-reply")).toBeVisible();
  return errors;
}

test("rooms, private replies, filters and persisted room controls", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 840 });
  const errors = await messenger(page);
  const reply = page.getByTestId("room-posty-reply");
  await expect(reply.getByTestId("agent-message")).toBeVisible();
  await reply.getByRole("button", { name: "Hide details" }).click();
  await expect(reply.getByTestId("agent-message")).toBeHidden();
  await reply.getByRole("button", { name: "Show details" }).click();
  await expect(page.getByRole("button", { name: "Room settings", exact: true })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Attach to right panel", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Group details", exact: true }).click();
  await expect(page.getByText("3 participants", { exact: true }).last()).toBeVisible();
  const members = page.getByRole("list", { name: "Participants", exact: true });
  await expect(members.getByRole("listitem")).toHaveCount(3);
  await expect(members.getByText("@mahesh.yadav", { exact: true })).toBeVisible();
  await expect(members.getByText("@mahesh.kumar", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Close", exact: true }).click();
  const saved = page.waitForRequest((request) => request.url().endsWith("messages.room.set"));
  await page.getByTestId("messages-room").filter({ hasText: "Product & design" }).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Unpin room", exact: true }).click();
  expect((await saved).postDataJSON()).toEqual({ id: 1, pinned: false });
  await expect(page.getByRole("button", { name: "Pin room", exact: true })).toHaveCount(0);
  await page.getByRole("searchbox", { name: "Search rooms" }).fill("missing");
  await expect(page.getByText("No rooms match", { exact: true })).toBeVisible();
  await page.getByRole("searchbox", { name: "Search rooms" }).clear();
  await page.screenshot({ timeout: 5000, animations: "disabled", path: testInfo.outputPath("messenger-desktop.png") });
  const sent = page.waitForRequest((request) => request.url().endsWith("/api/sessions/chat"));
  await page.getByRole("textbox", { name: "Message the agent" }).fill("Research the launch risks");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  expect((await sent).postDataJSON()).toMatchObject({ id: "s1", text: "Research the launch risks" });
  expect(errors).toEqual([]);
});

test("pending questions and failures stay expanded", async ({ page }) => {
  await messenger(page, "question");
  await expect(page.getByTestId("room-activity")).toHaveText("Waiting for you");
  await expect(page.getByTestId("messages-room").filter({ hasText: "Product & design" })).toContainText("Posty needs you");
  await expect(page.getByText("Which launch date should I use?", { exact: true })).toBeVisible();
  await expect(page.getByTestId("room-posty-reply").getByRole("button", { name: "Show details" })).toHaveCount(0);
  await page.unroute("**/api/**");
  await messenger(page, "failed");
  await expect(page.getByText("The research service is unavailable", { exact: true })).toBeVisible();
});

test("narrow screens keep the composer and room navigation reachable", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 360, height: 780 });
  const errors = await messenger(page);
  await expect(page.getByTestId("messages")).toHaveAttribute("data-fit", "one");
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ timeout: 5000, animations: "disabled", path: testInfo.outputPath("messenger-mobile.png") });
  await page.getByRole("button", { name: "Back to rooms" }).click();
  await expect(page.getByRole("searchbox", { name: "Search rooms" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});


test("medium screens fold the room list into a navigable rail", async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 780 });
  const errors = await messenger(page);
  await expect(page.getByTestId("messages")).toHaveAttribute("data-fit", "rail");
  await page.getByRole("button", { name: "Engineering", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Engineering", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});


test("right click controls apply to the room and human message", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 840 });
  const errors = await messenger(page);
  const row = page.getByTestId("messages-room").filter({ hasText: "Product & design" });
  await row.click({ button: "right" });
  await expect(page.getByRole("menuitemcheckbox", { name: "Unpin room" }).or(page.getByRole("menuitem", { name: "Unpin room" }))).toBeVisible();
  const saved = page.waitForRequest(r => r.url().endsWith("messages.room.set"));
  await page.getByRole("menuitem", { name: "Unpin room", exact: true }).click();
  expect((await saved).postDataJSON()).toEqual({ id: 1, pinned: false });
  const message = page.getByTestId("room-message").first();
  await message.click({ button: "right" });
  await expect(page.getByRole("menuitem", { name: "Copy", exact: true })).toBeVisible();
  await page.getByRole("menuitem", { name: "Ask Posty about this", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Message the agent" })).toHaveValue(/Ana Kim: Can we review the launch plan/);
  expect(errors).toEqual([]);
});


test("room Posty settings allow independent triggers and persist their modes", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 840 });
  const errors = await messenger(page);
  await expect(page.getByRole("button", { name: "Unpin room", exact: true })).toHaveCount(0);
  const row = page.getByTestId("messages-room").filter({ hasText: "Product & design" });
  await row.click({ button: "right" });
  await page.getByRole("menuitem", { name: "Posty", exact: true }).hover();
  await expect(page.getByRole("menuitemcheckbox", { name: "On @Posty", exact: true })).toBeChecked();
  const save = page.waitForRequest(r => r.url().endsWith("messages.room.set"));
  await page.getByRole("menuitemcheckbox", { name: "On @you", exact: true }).click();
  expect((await save).postDataJSON()).toMatchObject({ posty: { on_posty: true, on_me: true, direct_mode: "auto", behalf_mode: "plan" } });
  await expect(page.getByRole("menuitemcheckbox", { name: "On @you", exact: true })).toBeChecked();
  await page.getByRole("menuitem", { name: "On your behalf", exact: true }).hover();
  await expect(page.getByRole("menuitemcheckbox", { name: "Plan", exact: true })).toBeChecked();
  await expect(page.getByRole("menuitemcheckbox", { name: "Confirm actions", exact: true })).toBeVisible();
  await expect(page.getByRole("menuitemcheckbox", { name: "Custom", exact: true })).toBeVisible();
  const modeSave = page.waitForRequest(r => r.url().endsWith("messages.room.set"));
  await page.getByRole("menuitemcheckbox", { name: "Auto / YOLO", exact: true }).click();
  expect((await modeSave).postDataJSON()).toMatchObject({ posty: { on_posty: true, on_me: true, behalf_mode: "auto" } });
  expect(errors).toEqual([]);
});
