import { readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { ASKED_BEFORE, MATRIX, connectMatrix, matrixSay, matrixUser, openCoreHome, post, sentToModel, shot, signIn } from "../mailbox";
import { findIn } from "../../find";

// Section 12 of docs/CORE_FEATURES.md: messages, on a made-up Matrix server (tests/matrix_demo.py).
// Files in with-model/ run after the others: they sign in the fake model, which judges new mail.

const ROOM = "!checks:nexus.local";
const NAME = "Launch checks";
const QUIET = "!quiet:nexus.local";
const DM = "!dm-ana:nexus.local";
const LOST = "!lost:nexus.local";
const NOTICES = "!notices:nexus.local";
const ME = "mahesh.yadav";
const ANA = "ana.kim";
const JIN = "jin.park";
const text = (body: string, mentions: string[] = [], more: Record<string, unknown> = {}) => ({ msgtype: "m.text", body, "m.mentions": { user_ids: mentions.map(matrixUser), ...more } });
const relates = (content: Record<string, unknown>, relation: Record<string, unknown>) => ({ ...content, "m.relates_to": relation });

type RoomRow = { id: number; source_room_id: string; name: string; kind: string; unread: number; read_only: boolean; posty: Rules; can_send: boolean; last_text: string };
type Rules = { messaged: string; tagged: string; posty: string };
const rooms = async (request: APIRequestContext): Promise<RoomRow[]> => (await post(request, "/api/queries/messages.rooms", { active: 200 })).rooms;
const roomId = async (request: APIRequestContext, source = ROOM) => {
  let id = 0;
  await expect.poll(async () => (id = (await rooms(request)).find((row) => row.source_room_id === source)?.id ?? 0), { timeout: 15_000 }).toBeGreaterThan(0);
  return id;
};
const makeRoom = async (request: APIRequestContext, id: string, name: string | null, people: string[], state: [string, Record<string, unknown>, string][] = []) => {
  const names: Record<string, string> = { [ME]: "Mahesh Yadav", [ANA]: "Ana Kim", [JIN]: "Jin Park" };
  if (name) await matrixSay(request, id, ME, { name }, { type: "m.room.name", state_key: "" });
  for (const who of people) await matrixSay(request, id, ME, { membership: "join", displayname: names[who] ?? who, ...(who === ANA ? { "com.nexusai.profile": { role: "Program manager", department: "Launch", email: "ana.kim@corp.example", company: "Korvia", location: "Seoul", timezone: "Asia/Seoul", user_type: "human", dept_code: "LN-4", employee_id: "E1042", nickname: "Annie" } } : {}) }, { type: "m.room.member", state_key: matrixUser(who) });
  for (const [type, content, key] of state) await matrixSay(request, id, ME, content, { type, state_key: key });
};
const open = async (page: Page, id: number) => {
  await page.goto(`/messages?room=${id}`);
  await expect(page.getByRole("log", { name: "Conversation" })).toBeVisible({ timeout: 20_000 });
};
const row = (page: Page, name: string) => page.getByTestId("messages-room").filter({ hasText: name });
const bubble = (page: Page, words: string) => page.getByTestId("room-message").filter({ hasText: words });
/** What people in the room can read, as the messenger's own server holds it. */
const inRoom = async (request: APIRequestContext, room = ROOM) =>
  ((await (await request.get(`${MATRIX}/__room/${room}`)).json()) as { type: string; sender: string; content: { body?: string } }[]).filter((event) => event.type === "m.room.message").map((event) => event.content.body ?? "");
const tool = (name: string, args: Record<string, unknown>) => `use tool ${name} ${JSON.stringify(args)}`;
const messenger = async (request: APIRequestContext, change: Record<string, unknown>) => post(request, "/api/commands/messages.messenger.set", { source: "matrix-corporate", ...change });
const DEFAULTS = { messaged: "off", tagged: "off", posty: "auto" };
const ON_TAG = { ...DEFAULTS, tagged: "ask" };
const tasks = async (request: APIRequestContext) => (await post(request, "/api/queries/tasks.list", {})).tasks as { id: number; title: string; proposed: boolean; asked_by: string | null; room_name: string | null }[];
/** How many times Posty has worked in this room, by its chat's own answers. */
const answersIn = async (request: APIRequestContext, room: number) => {
  const { session } = await post(request, "/api/commands/messages.roomSession", { id: room }).catch(() => ({ session: null }));
  if (!session) return 0;
  return ((await post(request, "/api/queries/session.get", { id: session })).messages as { role: string }[]).filter((message) => message.role === "assistant").length;
};

test.beforeAll(async ({ request }) => {
  test.setTimeout(120_000);
  await openCoreHome(request);
  await signIn(request);
  await connectMatrix(request);
  // After a failed check this runs again; the rooms are made once.
  await messenger(request, { send: false, posty_tag: true, defaults: DEFAULTS });
  if ((await rooms(request)).some((room) => room.source_room_id === ROOM)) return;
  await makeRoom(request, ROOM, NAME, [ME, ANA, JIN]);
  await makeRoom(request, QUIET, "Quiet corner", [ME, ANA, JIN]);
  await matrixSay(request, QUIET, JIN, "Nothing new here.");
  // For MG-14: something that is sent, taken, and never comes back; it takes 5 minutes to show.
  await makeRoom(request, LOST, "Lost and found", [ME, ANA]);
  const lost = await roomId(request, LOST);
  await post(request, "/api/commands/messages.room.set", { id: lost, reply_where: "source" });
  await matrixSay(request, LOST, ME, `@posty ${tool("messages_reply", { room: lost, text: "Parcel is on its way [never echoed]" })}`);
  await matrixSay(request, ROOM, ANA, "Morning all.");
  await roomId(request);
});

test("MG-1 the rooms list: name, last message, time, unread, mention mark, newest first", async ({ page, request }) => {
  await matrixSay(request, ROOM, JIN, text("Mahesh, can you look at the launch list?", [ME]));
  await matrixSay(request, ROOM, ANA, "The list is in the usual place.");
  await page.goto("/messages");
  const first = page.getByTestId("messages-room").first();
  await expect(first).toContainText(NAME);
  await expect(first).toContainText("The list is in the usual place.");
  await expect(first).toContainText(/\d{1,2}:\d{2}/);
  await expect(first.getByLabel("Mentions you")).toBeVisible();
  await expect(first).toContainText(/[1-9]\d*$/);
  await shot(page, "MG-1");
  // Newest first: a message elsewhere takes the top by itself.
  await matrixSay(request, QUIET, JIN, "Anyone for tea?");
  await expect(page.getByTestId("messages-room").first()).toContainText("Quiet corner");
  await expect(page.getByTestId("messages-room").nth(1)).toContainText(NAME);
});

test("MG-2 filter rooms by unread and mentions, and search them by name", async ({ page }) => {
  await page.goto("/messages");
  await expect(row(page, NAME)).toHaveCount(1);
  const all = await page.getByTestId("messages-room").count();
  await page.getByRole("radio", { name: "Unread" }).click();
  await expect(row(page, "Quiet corner")).toHaveCount(1);
  const unread = await page.getByTestId("messages-room").count();
  expect(unread).toBeLessThan(all);
  await page.getByRole("radio", { name: "Mentions" }).click();
  await expect(row(page, NAME)).toHaveCount(1);
  await expect(row(page, "Quiet corner")).toHaveCount(0);
  await page.getByRole("radio", { name: "All" }).click();
  await findIn(page, "Search rooms", "quiet cor");
  await expect(page.getByTestId("messages-room")).toHaveCount(1);
  await expect(page.getByTestId("messages-room")).toContainText("Quiet corner");
});

test("MG-3 a room reads in order, others on the left and you on the right, with names and times", async ({ page, request }) => {
  const order = `!order-${Date.now()}:nexus.local`;
  await makeRoom(request, order, "In order", [ME, ANA, JIN]);
  await matrixSay(request, order, ANA, "Morning all.");
  await matrixSay(request, order, JIN, "Who has the launch list?");
  await matrixSay(request, order, JIN, "Found it.");
  await matrixSay(request, order, ME, "On it, thanks.");
  await open(page, await roomId(request, order));
  const messages = page.getByTestId("room-message");
  await expect(messages).toContainText(["Morning all.", "Who has the launch list?", "Found it.", "On it, thanks."]);
  await expect(messages).toHaveCount(4);
  await expect(messages.nth(0)).toContainText("Ana Kim");
  await expect(messages.nth(1)).toContainText("Jin Park");
  for (const at of [0, 1, 2, 3]) await expect(messages.nth(at).locator("time")).toHaveText(/\d{1,2}:\d{2}/);
  const log = (await page.getByRole("log", { name: "Conversation" }).boundingBox())!;
  const side = async (at: number) => {
    const box = (await messages.nth(at).getByRole("article").or(messages.nth(at).locator("p").first()).first().boundingBox())!;
    return box.x - log.x < log.x + log.width - (box.x + box.width) ? "left" : "right";
  };
  await expect(messages.nth(3)).toHaveAttribute("data-mine", "true");
  await expect(messages.nth(0)).not.toHaveAttribute("data-mine", "true");
  expect(await side(3)).toBe("right");
  await shot(page, "MG-3");
});

test("MG-4 a reply shows the message it answers, and a thread opens in place", async ({ page, request }) => {
  const root = await matrixSay(request, ROOM, ANA, "Which venue did we pick?");
  await matrixSay(request, ROOM, JIN, relates(text("The one by the river."), { "m.in_reply_to": { event_id: root } }));
  await matrixSay(request, ROOM, JIN, relates(text("Its deposit is paid."), { rel_type: "m.thread", event_id: root, is_falling_back: true, "m.in_reply_to": { event_id: root } }));
  await open(page, await roomId(request));
  await expect(bubble(page, "The one by the river.")).toContainText("Ana Kim: Which venue did we pick?");
  await shot(page, "MG-4");
  test.fail(true, "Replies show what they answer; nothing opens a thread in place.");
  await bubble(page, "Which venue did we pick?").first().getByRole("button", { name: /repl(y|ies)|thread/i }).click({ timeout: 3000 });
});

test("MG-5 edited messages say so, deleted ones say so, and reactions show", async ({ page, request }) => {
  const wrong = await matrixSay(request, ROOM, ANA, "We meet on Tuesday.");
  const gone = await matrixSay(request, ROOM, JIN, "Wrong room, sorry.");
  await matrixSay(request, ROOM, ANA, { ...text("* We meet on Wednesday."), "m.new_content": text("We meet on Wednesday."), "m.relates_to": { rel_type: "m.replace", event_id: wrong } });
  await matrixSay(request, ROOM, JIN, { redacts: gone }, { type: "m.room.redaction" });
  await matrixSay(request, ROOM, JIN, { "m.relates_to": { rel_type: "m.annotation", event_id: wrong, key: "👍" } }, { type: "m.reaction" });
  await open(page, await roomId(request));
  await expect(bubble(page, "We meet on Wednesday.")).toBeVisible();
  await expect(bubble(page, "We meet on Tuesday.")).toHaveCount(0);
  await expect(bubble(page, "This message was deleted")).toHaveCount(1);
  await expect(bubble(page, "Wrong room, sorry.")).toHaveCount(0);
  await shot(page, "MG-5");
  test.fail(true, "The new text and “This message was deleted” show; nothing says “Edited”, and reactions aren't shown.");
  await expect(bubble(page, "We meet on Wednesday.")).toContainText(/edited/i, { timeout: 3000 });
  await expect(bubble(page, "We meet on Wednesday.")).toContainText("👍", { timeout: 3000 });
});

test("MG-6 files and images open in the app's reader", async ({ page, request }) => {
  await matrixSay(request, ROOM, ANA, { msgtype: "m.file", body: "plan.pdf", filename: "plan.pdf", url: "mxc://nexus.local/plan", info: { mimetype: "application/pdf", size: 1200 }, "m.mentions": {} });
  await open(page, await roomId(request));
  await expect(bubble(page, "plan.pdf")).toBeVisible();
  await shot(page, "MG-6");
  test.fail(true, "A file is only its name as text (“File: plan.pdf”); there's nothing to open.");
  await bubble(page, "plan.pdf").getByRole("button", { name: /plan\.pdf/ }).or(bubble(page, "plan.pdf").getByRole("link", { name: /plan\.pdf/ })).first().click({ timeout: 3000 });
});

test("MG-7 mentions of you, your team and @all are marked, and counted in the rooms list", async ({ page, request }) => {
  const named = `!named-${Date.now()}:nexus.local`;
  const all = `!all-${Date.now()}:nexus.local`;
  await makeRoom(request, named, "Named here", [ME, ANA]);
  await makeRoom(request, all, "Everyone here", [ME, ANA]);
  await matrixSay(request, named, ANA, text("Mahesh, are you in?", [ME]));
  await matrixSay(request, all, ANA, text("@room lunch is here", [], { room: true }));
  await page.goto("/messages");
  await expect(row(page, "Named here").getByLabel("Mentions you")).toBeVisible();
  await expect(row(page, "Everyone here")).toContainText("lunch is here");
  await expect(row(page, "Named here")).toContainText("1");
  await shot(page, "MG-7");
  test.fail(true, "Only mentions of you are marked. @all isn't marked in the rooms list, and on Matrix a team name counts for nothing.");
  await expect(row(page, "Everyone here")).toContainText(/@all|everyone\b(?! here)/i, { timeout: 3000 });
});

test("MG-8 opening a room marks it read, here and in the messenger", async ({ page, request }) => {
  await matrixSay(request, QUIET, JIN, "One more thing.");
  const id = await roomId(request, QUIET);
  const unread = async () => (await rooms(request)).find((room) => room.id === id)?.unread;
  await expect.poll(unread).toBeGreaterThan(0);
  await open(page, id);
  await expect.poll(unread).toBe(0);
  await page.goto("/messages");
  await expect(row(page, "Quiet corner")).not.toContainText(/\d$/);
  await expect.poll(async () => ((await (await request.get(`${MATRIX}/__room/${QUIET}`)).json()) as { type: string }[]).some((event) => event.type === "m.receipt")).toBe(true);
});

test("MG-12 a new message shows within 5 seconds, by itself", async ({ page, request }) => {
  await open(page, await roomId(request));
  await matrixSay(request, ROOM, ANA, "The van is here.");
  await expect(bubble(page, "The van is here.")).toBeVisible({ timeout: 5000 });
});

test("MG-10 Posty's answers stay in NexusAI while sending is off, which is the default", async ({ page, request }) => {
  const page_ = await post(request, "/api/queries/messages.messenger", {});
  expect(page_.messenger.send).toBe(false);
  const id = await roomId(request);
  const before = (await inRoom(request)).length;
  await matrixSay(request, ROOM, ME, "@posty what is left for the launch?");
  await open(page, id);
  await expect(page.getByTestId("agent-message").filter({ hasText: "Hello from gpt-best" }).first()).toBeVisible({ timeout: 20_000 });
  await expect(page.getByRole("log", { name: "Conversation" })).toContainText(/only in NexusAI/i);
  await shot(page, "MG-10");
  await page.waitForTimeout(3000);
  expect((await inRoom(request)).length).toBe(before + 1);
});

/** A room of its own for one check, open to Posty as asked. */
const ownRoom = async (request: APIRequestContext, name: string, set: Record<string, unknown> = {}) => {
  const source = `!${name.toLowerCase().replaceAll(" ", "-")}-${Date.now()}:nexus.local`;
  await makeRoom(request, source, name, [ME, ANA, JIN]);
  await matrixSay(request, source, JIN, "Hello all.");
  const id = await roomId(request, source);
  if (Object.keys(set).length) await post(request, "/api/commands/messages.room.set", { id, ...set });
  return { id, source };
};

test("MG-9 each chat has Off, Ask or Auto: a DM starts Off, a tag in a group asks, your @posty sends", async ({ page, request }) => {
  await messenger(request, { defaults: { messaged: "off", tagged: "ask", posty: "auto" } });
  const { id, source } = await ownRoom(request, "Levels");
  await matrixSay(request, source, ME, "@posty are we ready?");
  await expect.poll(() => answersIn(request, id), { timeout: 20_000 }).toBe(1);
  await page.goto("/messages");
  await row(page, "Levels").click({ button: "right" });
  const choice = (title: string, name: string) => page.getByRole("group", { name: title }).getByRole("menuitemradio", { name, exact: true });
  await expect(choice("When someone tags you", "Ask")).toBeChecked();
  await expect(choice("When you tag Posty", "Auto")).toBeChecked();
  await shot(page, "MG-9");
  await choice("When you tag Posty", "Off").click();
  await expect.poll(async () => (await rooms(request)).find((room) => room.id === id)?.posty.posty).toBe("off");
  await page.keyboard.press("Escape");
  await matrixSay(request, source, ME, "@posty still there?");
  await page.waitForTimeout(3000);
  expect(await answersIn(request, id)).toBe(1);
  const dm = `!levels-dm-${Date.now()}:nexus.local`;
  await makeRoom(request, dm, "Levels DM", [ME, ANA], [["com.nexusai.room_kind", { kind: "direct" }, ""]]);
  await matrixSay(request, dm, ANA, "Hello.");
  await roomId(request, dm);
  await page.goto("/messages");
  await row(page, "Levels DM").click({ button: "right" });
  await expect(choice("When someone messages you", "Off")).toBeChecked();
  await page.keyboard.press("Escape");
  await messenger(request, { defaults: DEFAULTS });
});

test("MG-13 Settings › Messenger sets every room's defaults, a room's menu overrides them, and answers go out as the mode allows", async ({ page, request }) => {
  test.setTimeout(150_000);
  await page.goto("/settings?section=messenger");
  const sheet = page.getByRole("region", { name: "Messenger" });
  for (const title of ["When someone messages you", "When someone tags you", "When you tag Posty"]) await expect(sheet.getByRole("radiogroup", { name: title })).toBeVisible();
  await sheet.getByRole("switch", { name: "Send Posty's answers to rooms" }).click();
  await expect.poll(async () => (await post(request, "/api/queries/messages.messenger", {})).messenger.send).toBe(true);
  await shot(page, "MG-13");

  // Auto sends the final answer, and only that.
  const auto = await ownRoom(request, "Auto room");
  const hello = (room: number) => `@posty ${tool("messages_reply", { room, text: "The date is Friday." })}`;
  await matrixSay(request, auto.source, ME, hello(auto.id));
  await expect.poll(() => inRoom(request, auto.source), { timeout: 20_000 }).toHaveLength(3);
  const said = (await inRoom(request, auto.source)).at(-1)!;
  expect(said).toMatch(/^Via Mahesh's Posty · .+\nThe date is Friday\.$/);

  // Ask asks first, with exactly what will go out.
  await page.goto("/settings?section=messenger");
  const tagPosty = sheet.getByRole("radiogroup", { name: "When you tag Posty" });
  await tagPosty.getByRole("radio", { name: "Ask" }).click();
  await expect(tagPosty.getByRole("radio", { name: "Ask" })).toBeChecked();
  const asks = await ownRoom(request, "Ask room");
  await matrixSay(request, asks.source, ME, hello(asks.id));
  await open(page, asks.id);
  const card = page.getByTestId("approval").first();
  await expect(card).toContainText("Send a message in Ask room", { timeout: 20_000 });
  await card.getByRole("button", { name: "View details" }).click();
  await expect(page.getByText(/Via Mahesh's Posty · .+\s*The date is Friday\./).last()).toBeVisible();
  await shot(page, "MG-13-ask");
  await page.keyboard.press("Escape");
  expect(await inRoom(request, asks.source)).toHaveLength(2);
  await card.getByRole("button", { name: "Allow once" }).click();
  await expect.poll(() => inRoom(request, asks.source), { timeout: 20_000 }).toHaveLength(3);
  await messenger(request, { defaults: DEFAULTS });

  // One the messenger refuses shows with Retry, and Retry sends it.
  const refused = await ownRoom(request, "Refused room", { reply_where: "source" });
  await matrixSay(request, refused.source, ME, `@posty ${tool("messages_reply", { room: refused.id, text: "Third time lucky [refuse once]" })}`);
  await page.goto("/settings?section=messenger");
  const failed = sheet.getByRole("listitem").filter({ hasText: "Third time lucky" });
  await expect(failed).toContainText("didn't send", { timeout: 30_000 });
  await shot(page, "MG-13-failed");
  await failed.getByRole("button", { name: "Retry" }).click();
  await expect.poll(async () => (await inRoom(request, refused.source)).some((words) => words.includes("Third time lucky")), { timeout: 20_000 }).toBe(true);
  await expect(failed).toHaveCount(0, { timeout: 20_000 });
  await messenger(request, { send: false, posty_tag: true, defaults: DEFAULTS });
});

test("MG-15 only your own @posty or posty calls your Posty, and its messages say whose it is", async ({ request }) => {
  await messenger(request, { send: true });
  const { id, source } = await ownRoom(request, "Whose Posty");
  await matrixSay(request, source, ANA, "@posty what is due today?");
  await matrixSay(request, source, ANA, "Posty, add my todo");
  await matrixSay(request, source, ME, "The postyard sale is on.");
  await expect.poll(async () => (await rooms(request)).find((room) => room.id === id)?.last_text).toContain("postyard");
  await new Promise((done) => setTimeout(done, 2500));
  expect(await answersIn(request, id)).toBe(0);
  await matrixSay(request, source, ME, `posty ${tool("messages_reply", { room: id, text: "Two things." })}`);
  await expect.poll(() => answersIn(request, id), { timeout: 20_000 }).toBe(1);
  await expect.poll(async () => (await inRoom(request, source)).at(-1), { timeout: 20_000 }).toMatch(/^Via Mahesh's Posty/);
  await matrixSay(request, source, ME, text("And tomorrow?", ["posty"]));
  await expect.poll(() => answersIn(request, id), { timeout: 20_000 }).toBe(2);
  expect((await sentToModel(request)).some((body) => body.includes(`You work only for Mahesh Yadav (${matrixUser(ME)})`))).toBe(true);
  await messenger(request, { send: false });
});

test("MG-16 a room is a DM, group or channel, and one you can't post in is read only", async ({ page, request }) => {
  await makeRoom(request, DM, "Ana Kim", [ME, ANA], [["com.nexusai.room_kind", { kind: "direct" }, ""]]);
  await matrixSay(request, DM, ANA, "Hi there.");
  await makeRoom(request, "!open:nexus.local", "Open channel", [ME, ANA, JIN], [["m.room.join_rules", { join_rule: "public" }, ""]]);
  await matrixSay(request, "!open:nexus.local", ANA, "Welcome.");
  await makeRoom(request, NOTICES, "Notices", [ME, ANA], [["m.room.power_levels", { users: { [matrixUser(ANA)]: 50 }, users_default: 0, events: { "m.room.message": 50 } }, ""]]);
  await matrixSay(request, NOTICES, ANA, "Office closed on Monday.");
  await messenger(request, { send: true });
  const notices = await roomId(request, NOTICES);
  await roomId(request, DM);
  await roomId(request, "!open:nexus.local");
  const kinds = Object.fromEntries((await rooms(request)).map((room) => [room.source_room_id, room.kind]));
  expect([kinds[DM], kinds[ROOM], kinds["!open:nexus.local"]]).toEqual(["direct", "group", "channel"]);
  await open(page, notices);
  await expect(page.getByTestId("room-read-only")).toHaveText("Read only");
  await shot(page, "MG-16");
  await row(page, "Notices").click({ button: "right" });
  await expect(page.getByRole("menuitemcheckbox", { name: "Posty reads it" })).toBeChecked();
  await page.keyboard.press("Escape");
  await page.getByRole("textbox", { name: "Message the agent" }).fill(tool("messages_reply", { room: notices, text: "Noted" }));
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByTestId("agent-message").last()).toContainText("Not done", { timeout: 20_000 });
  expect(await inRoom(request, NOTICES)).toEqual(["Office closed on Monday."]);
  await messenger(request, { send: false });
});

test("MG-18 a person's card shows what the bridge says about them", async ({ page, request }) => {
  await open(page, await roomId(request));
  await page.getByRole("button", { name: "Group details" }).click();
  await page.getByRole("list", { name: "Participants" }).getByRole("button", { name: /Ana Kim/ }).click();
  const card = page.getByTestId("person-card");
  for (const words of ["Annie", "Program manager · Launch (LN-4)", "Asia/Seoul", "Korvia · Seoul", "ana.kim@corp.example", "E1042", "@ana.kim:nexus.local"]) await expect(card).toContainText(words);
  await shot(page, "MG-18");
  await page.keyboard.press("Escape");
  await page.getByRole("list", { name: "Participants" }).getByRole("button", { name: /Jin Park/ }).click();
  await expect(page.getByTestId("person-card")).not.toContainText("Launch");
});

test("MG-19 in a DM, @ and one of your names is a mention; a plain name isn't, and a group needs the exact id", async ({ request }) => {
  const direct = `!dm-${Date.now()}:nexus.local`;
  await makeRoom(request, direct, "Jin Park", [ME, JIN], [["com.nexusai.room_kind", { kind: "direct" }, ""]]);
  const group = await ownRoom(request, "Exact ids");
  const tags = async (id: number, words: string) => {
    let found: string[] | undefined;
    await expect.poll(async () => (found = ((await post(request, "/api/queries/messages.room", { id })).messages as { text: string; tags: string[] }[]).find((message) => message.text === words)?.tags), { timeout: 10_000 }).toBeDefined();
    return found;
  };
  await matrixSay(request, direct, JIN, "thanks Mahesh");
  await matrixSay(request, direct, JIN, "@Mahesh can you check?");
  const dm = await roomId(request, direct);
  expect(await tags(dm, "@Mahesh can you check?")).toContain("mentions_me");
  expect(await tags(dm, "thanks Mahesh")).not.toContain("mentions_me");
  await matrixSay(request, group.source, JIN, "@Mahesh by name only");
  await matrixSay(request, group.source, JIN, text("by id", [ME]));
  expect(await tags(group.id, "by id")).toContain("mentions_me");
  expect(await tags(group.id, "@Mahesh by name only")).not.toContain("mentions_me");
});

test("MG-20 Posty never answers its own message, and your next ask still works", async ({ page, request }) => {
  // Sent with no Via line, its text would call Posty: "posty …" from your own account.
  await messenger(request, { send: true, posty_tag: false });
  const { id, source } = await ownRoom(request, "Echo room");
  await matrixSay(request, source, ME, `@posty ${tool("messages_reply", { room: id, text: "posty all done" })}`);
  await expect.poll(async () => (await inRoom(request, source)).filter((words) => words === "posty all done").length, { timeout: 20_000 }).toBe(1);
  await page.waitForTimeout(4000);
  expect(await answersIn(request, id)).toBe(1);
  const count = (await inRoom(request, source)).length;
  await open(page, id);
  await expect(page.getByTestId("room-message").filter({ hasText: /^posty all done|posty all done/ })).toHaveCount(2); // the ask quotes it, and the one sent
  await matrixSay(request, source, ANA, "posty all done");
  await expect(page.getByTestId("room-message").filter({ hasText: "posty all done" })).toHaveCount(3);
  await page.waitForTimeout(2500);
  expect(await answersIn(request, id)).toBe(1);
  expect((await inRoom(request, source)).length).toBe(count + 1);
  await matrixSay(request, source, ME, "posty and now?");
  await expect.poll(() => answersIn(request, id), { timeout: 20_000 }).toBe(2);
  await messenger(request, { send: false, posty_tag: true });
});

test("MG-21 a first import starts nothing, old messages don't either, and waiting mentions are one run", async ({ page, request }) => {
  expect(await answersIn(request, await roomId(request, ASKED_BEFORE))).toBe(0);
  const late = await ownRoom(request, "Late mail");
  await matrixSay(request, late.source, ME, "@posty from two days ago", { timestamp: Date.now() - 2 * 86_400_000 });
  await expect.poll(async () => ((await post(request, "/api/queries/messages.room", { id: late.id })).messages as { text: string }[]).some((message) => message.text.includes("two days ago")), { timeout: 10_000 }).toBe(true);
  await page.waitForTimeout(2500);
  expect(await answersIn(request, late.id)).toBe(0);

  const busy = await ownRoom(request, "Busy room", { posty: ON_TAG });
  await matrixSay(request, busy.source, ANA, text("Mahesh, this is slow going, any news?", [ME]));
  await expect.poll(async () => (await post(request, "/api/queries/messages.roomSessions", {})).items.some((item: { room: number; running: boolean }) => item.room === busy.id && item.running), { timeout: 20_000 }).toBe(true);
  for (const words of ["Mahesh, the date?", "Mahesh, the place?", "Mahesh, the price?"]) await matrixSay(request, busy.source, ANA, text(words, [ME]));
  await expect.poll(() => answersIn(request, busy.id), { timeout: 40_000 }).toBe(2);
  await page.waitForTimeout(3000);
  expect(await answersIn(request, busy.id)).toBe(2);
});

test("MG-22 someone naming you makes one suggestion that says who and where; a thank-you makes none", async ({ page, request }) => {
  const { id, source } = await ownRoom(request, "Asks for you", { posty: ON_TAG });
  await matrixSay(request, source, ANA, text(`Mahesh, share the test plan please. ${tool("propose_task", { title: "Share the test plan with Ana" })}`, [ME]));
  await expect.poll(async () => (await tasks(request)).filter((task) => task.title === "Share the test plan with Ana").length, { timeout: 20_000 }).toBe(1);
  const [made] = (await tasks(request)).filter((task) => task.title === "Share the test plan with Ana");
  expect(made).toMatchObject({ proposed: true, asked_by: "Ana Kim", room_name: "Asks for you" });
  await expect.poll(() => answersIn(request, id), { timeout: 20_000 }).toBe(1);
  expect(await inRoom(request, source)).toHaveLength(2);
  const thanks = await ownRoom(request, "Thanks room", { posty: ON_TAG });
  const before = (await tasks(request)).length;
  await matrixSay(request, thanks.source, ANA, text("Mahesh, thank you!", [ME]));
  await expect.poll(() => answersIn(request, thanks.id), { timeout: 20_000 }).toBe(1);
  expect((await tasks(request)).length).toBe(before);
  await page.goto("/planner");
  await page.getByRole("radio", { name: /^Suggested/ }).click();
  const suggested = page.getByRole("main");
  // Past the first few, the rest are a click away.
  const more = suggested.getByRole("button", { name: /more$/ });
  if (await more.count()) await more.click();
  await expect(suggested.getByTestId("todo").filter({ hasText: "Share the test plan with Ana" })).toBeVisible();
  await shot(page, "MG-22");
});

test("MG-23 what someone else asks for is suggested, never made, and the suggestion outlives a failure", async ({ request }) => {
  const change = await ownRoom(request, "Asks to make", { posty: ON_TAG });
  await matrixSay(request, change.source, ANA, text(`Mahesh, do it. ${tool("create_tasks", { tasks: [{ title: "Made directly" }] })}`, [ME]));
  await expect.poll(() => answersIn(request, change.id), { timeout: 20_000 }).toBe(1);
  expect((await tasks(request)).filter((task) => task.title === "Made directly")).toEqual([]);
  const suggest = await ownRoom(request, "Suggests", { posty: ON_TAG });
  await matrixSay(request, suggest.source, ANA, text(`Mahesh, the budget? ${tool("propose_task", { title: "Send the budget" })} then fail`, [ME]));
  await expect.poll(async () => (await tasks(request)).filter((task) => task.title === "Send the budget").length, { timeout: 20_000 }).toBe(1);
  const session = (await post(request, "/api/commands/messages.roomSession", { id: suggest.id })).session;
  await expect.poll(async () => (await post(request, "/api/queries/session.get", { id: session })).session.status, { timeout: 30_000 }).toBe("failed");
  expect((await tasks(request)).filter((task) => task.title === "Send the budget")).toHaveLength(1);
});

test("MG-25 right-click a message to reply or forward it, as yourself", async ({ page, request }) => {
  const from = await ownRoom(request, "Reply here");
  const to = await ownRoom(request, "Forward there");
  await matrixSay(request, from.source, ANA, "Which day suits?");
  await open(page, from.id);
  await bubble(page, "Which day suits?").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Reply" }).click();
  await expect(page.getByTestId("room-writing")).toContainText("Replying to Ana Kim");
  const box = page.getByRole("textbox", { name: "Message the agent" });
  await box.fill("Friday works.");
  await box.press("Enter");
  await expect.poll(async () => (await inRoom(request, from.source)).at(-1), { timeout: 20_000 }).toBe("Friday works.");
  await expect(page.getByTestId("approval")).toHaveCount(0);
  await shot(page, "MG-25");
  await bubble(page, "Which day suits?").first().click({ button: "right" });
  await page.getByRole("menuitem", { name: "Forward" }).click();
  const dialog = page.getByRole("dialog", { name: "Forward" });
  await dialog.getByRole("button", { name: "Forward there" }).click();
  await dialog.getByRole("button", { name: "Forward", exact: true }).click();
  await expect.poll(async () => (await inRoom(request, to.source)).at(-1), { timeout: 20_000 }).toBe("Forwarded from Ana Kim\nWhich day suits?");
});

test("MG-26 right-click your own message to edit or delete it; deleting asks first", async ({ page, request }) => {
  const { id, source } = await ownRoom(request, "Mine to change");
  await matrixSay(request, source, ME, "We meet Tuesday.");
  await open(page, id);
  await bubble(page, "We meet Tuesday.").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Edit" }).click();
  const box = page.getByRole("textbox", { name: "Message the agent" });
  await expect(box).toHaveValue("We meet Tuesday.");
  await box.fill("We meet Wednesday.");
  await box.press("Enter");
  await expect(bubble(page, "We meet Wednesday.")).toBeVisible({ timeout: 20_000 });
  await bubble(page, "We meet Wednesday.").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Delete" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await expect(bubble(page, "This message was deleted")).toHaveCount(1, { timeout: 20_000 });
  await shot(page, "MG-26");
});

test("MG-27 Always allow holds for that chat until you ask to be asked again", async ({ page, request }) => {
  await messenger(request, { send: true });
  const { id, source } = await ownRoom(request, "Trusted chat", { posty: { ...DEFAULTS, posty: "ask" } });
  const send = (words: string) => matrixSay(request, source, ME, `@posty ${tool("messages_reply", { room: id, text: words })}`);
  // Counted, not matched by words: the fake model repeats the first tool request it's shown.
  const sent = async () => (await inRoom(request, source)).filter((body) => body.startsWith("Via")).length;
  await send("One.");
  await open(page, id);
  const card = page.getByTestId("approval").first();
  await card.getByRole("button", { name: "Other choice" }).click({ timeout: 20_000 });
  await page.getByRole("menuitem", { name: "Always allow" }).click();
  await card.getByRole("button", { name: "Always allow" }).click();
  await expect.poll(sent, { timeout: 20_000 }).toBe(1);
  await send("Two.");
  await expect.poll(sent, { timeout: 20_000 }).toBe(2);
  await page.goto("/messages");
  await row(page, "Trusted chat").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Ask before sending again" }).click();
  await send("Three.");
  await open(page, id);
  await expect(page.getByTestId("approval").first()).toBeVisible({ timeout: 20_000 });
  expect(await sent()).toBe(2);
  await shot(page, "MG-27");
  await messenger(request, { send: false });
});

test("MG-14 a message taken but never echoed back shows as failed after 5 minutes, with Retry", async ({ page }) => {
  test.setTimeout(6 * 60_000);
  await page.goto("/settings?section=messenger");
  const failed = page.getByRole("listitem").filter({ hasText: "Parcel is on its way" });
  await expect(failed).toContainText("not confirmed in 5 min", { timeout: 5.6 * 60_000 });
  await expect(failed.getByRole("button", { name: "Retry" })).toBeVisible();
  await shot(page, "MG-14");
});

// Last: the second bridge brings every room again under its own name.
test("MG-17 a handoff file connects a bridge, changes it and disconnects it, at once", async ({ request }) => {
  const folder = join(process.env.E2E_HOME ?? "", "Core", "messengers");
  const base = JSON.parse(readFileSync(join(folder, "matrix.json"), "utf8"));
  const second = join(folder, "second.json");
  const mine = async () => (await rooms(request)).filter((room) => (room as unknown as { source: string }).source === "matrix-second");
  writeFileSync(second, JSON.stringify({ ...base, source_id: "matrix-second", source_name: "Second office" }));
  await expect.poll(async () => (await mine()).length, { timeout: 30_000 }).toBeGreaterThan(5);
  writeFileSync(second, JSON.stringify({ ...base, source_id: "matrix-second", source_name: "Third office" }));
  await expect.poll(async () => (await mine()).map((room) => (room as unknown as { source_name: string }).source_name).at(0), { timeout: 30_000 }).toBe("Third office");
  rmSync(second);
  await new Promise((done) => setTimeout(done, 12_000));
  await matrixSay(request, QUIET, ANA, "Said later.");
  const here = async (source: string) => (await rooms(request)).find((room) => room.source_room_id === QUIET && (room as unknown as { source: string }).source === source)?.last_text ?? "";
  await expect.poll(() => here("matrix-corporate")).toContain("Said later.");
  await new Promise((done) => setTimeout(done, 3000));
  expect(await here("matrix-second")).not.toContain("Said later.");
  // Right after removing it, not only later.
  writeFileSync(second, JSON.stringify({ ...base, source_id: "matrix-second", source_name: "Third office" }));
  await expect.poll(() => here("matrix-second"), { timeout: 30_000 }).toContain("Said later.");
  await new Promise((done) => setTimeout(done, 1500));
  rmSync(second);
  await new Promise((done) => setTimeout(done, 1500));
  await matrixSay(request, QUIET, JIN, "Said after the second bridge left.");
  await expect.poll(() => here("matrix-corporate")).toContain("second bridge left");
  test.fail(true, "Adding and changing work at once. A removed bridge still takes in what arrives in its last sync, for up to 10 seconds.");
  expect(await here("matrix-second")).not.toContain("second bridge left");
});
