import { expect, test, type Page } from "@playwright/test";
import { answers, ask, connectMatrix, matrixSay, openCoreHome, post, setPreset, settle, shot, signIn, threadId } from "../mailbox";

// Section 10 of docs/CORE_FEATURES.md, the rows where Posty answers (the made-up model).

const tool = (name: string, input: Record<string, unknown>) => `use tool ${name} ${JSON.stringify(input)}`;
const say = async (page: Page, text: string) => {
  await page.getByRole("textbox", { name: "Message the agent" }).fill(text);
  await page.getByRole("button", { name: "Send", exact: true }).last().click();
};
const status = (page: Page) => page.getByTestId("session-status");
const last = (page: Page) => page.getByTestId("agent-message").last();

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test.afterAll(async ({ request }) => {
  await setPreset(request, "auto");
});

test("PC-1 the chat opens from anywhere, and stands beside what's open without covering it", async ({ page, request }) => {
  const dock = page.getByTestId("assistant-dock");
  for (const path of ["/today", "/matters", "/documents", "/planner", "/mail/all"]) {
    await page.goto(path);
    await settle(page);
    await page.getByTestId("assistant-pill").click();
    await expect(dock.getByRole("textbox").first(), path).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(dock).toHaveCount(0);
  }
  await page.goto(`/mail/all/${await threadId(request, answers.vendor.subject)}`);
  const reader = page.getByRole("heading", { name: answers.vendor.subject }).locator("xpath=ancestor::main[1]");
  await expect(reader).toBeVisible();
  await page.getByTestId("assistant-pill").click();
  await expect(dock).toBeVisible();
  await page.waitForTimeout(600);
  const mail = (await reader.boundingBox())!;
  expect(mail.x + mail.width).toBeLessThanOrEqual((await dock.boundingBox())!.x + 1);
  await shot(page, "PC-1");
  test.info().annotations.push({ type: "partial", description: "the button and standing beside the reader pass; double-tap Ctrl is the desktop app's, checked on the company PC (TODO §B)" });
});

test("PC-1 a message sent just as other work begins in the chat isn't lost", async ({ page, request }) => {
  await page.goto("/agent/sessions/new?view=full");
  await ask(page, "Hello there");
  await expect(status(page)).toContainText("Done");
  const session = new URL(page.url()).pathname.split("/").pop()!;
  // The chat is being read again when the person presses Send, and what's read replaces what it holds.
  let release = () => {};
  const held = new Promise<void>((done) => { release = done; });
  let reading = () => {};
  const read = new Promise<void>((done) => { reading = done; });
  await page.route("**/api/queries/session.get", async (route) => { reading(); await held; await route.continue(); });
  await page.route("**/api/sessions/chat", async (route) => {
    release();
    await expect(page.getByTestId("user-message").filter({ hasText: "a slow one" })).toBeVisible();
    await route.continue();
  });
  const refused = page.waitForResponse((one) => one.url().endsWith("/api/sessions/chat"));
  await post(request, "/api/commands/session.queue.add", { session, text: "a slow one" });
  await read;
  await say(page, "And the second thing");
  expect((await refused).status()).toBe(409);
  await expect(page.getByTestId("user-message").filter({ hasText: "And the second thing" })).toBeVisible({ timeout: 20_000 });
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("PC-2 an answer about mail, files and messages cites its sources, and a source opens the item", async ({ page, request }) => {
  const id = await threadId(request, answers.search.subject);
  await ask(page, `${tool("read_thread", { thread_ids: [id] })} then say Arjun wants it signed off by Friday [mail:${id}].`);
  await expect(last(page)).toContainText("signed off by Friday");
  await expect(last(page)).not.toContainText("[mail:");
  await last(page).getByRole("link", { name: "Source 1" }).click();
  await expect(page.getByTestId("thread-preview").getByRole("heading", { name: answers.search.subject })).toBeVisible();
  await shot(page, "PC-2");

  const { documents } = await post(request, "/api/queries/documents.list", { query: "pantry" });
  await ask(page, `${tool("read_document", { key: documents[0].key })} then say One kumquat [doc:${documents[0].key}].`);
  await expect(last(page)).toContainText("One kumquat");
  await last(page).getByRole("link", { name: "Source 1" }).click();
  await expect(page.getByRole("dialog").filter({ hasText: "pantry.txt" })).toBeVisible();

  await connectMatrix(request);
  const [room] = (await post(request, "/api/queries/messages.rooms", { active: 200 })).rooms;
  await matrixSay(request, room.source_room_id, "ana.kim", "The demo is on Thursday.");
  await ask(page, `${tool("messages_recent", { room: room.id })} then say The demo is on Thursday [message:${room.id}].`);
  await expect(last(page)).toContainText("The demo is on Thursday");
  test.fail(true, "Mail and files are cited and open. An answer from Messages has no source: a message can't be cited.");
  await expect(last(page).getByRole("link", { name: "Source 1" })).toBeVisible({ timeout: 3000 });
});

test("PC-3 a chat says it's working, waiting for you, done, or failed and why", async ({ page }) => {
  await ask(page, "a slow answer please");
  await expect(status(page)).toContainText("Working");
  await expect(status(page)).toContainText("Done", { timeout: 20_000 });
  await say(page, "ask me something");
  await expect(status(page)).toContainText("Waiting for you");
  await page.getByRole("main").getByTestId("question-card").getByRole("radio", { name: "Monday" }).click();
  await expect(status(page)).toContainText("Done");
  await say(page, `${tool("list_tasks", {})} then fail`);
  await expect(status(page)).toContainText(/Failed|Stopped with|Couldn't/, { timeout: 20_000 });
  await shot(page, "PC-3");
  await expect(page.getByRole("alert").filter({ hasText: /\w+ \w+/ }).first()).toBeVisible();
});

test("PC-4 a question from Posty comes as choices to click, with something else", async ({ page }) => {
  await ask(page, "ask me something");
  const card = page.getByRole("main").getByTestId("question-card");
  await expect(card).toContainText("Which day works?");
  await expect(card.getByRole("radio")).toHaveCount(2);
  await shot(page, "PC-4");
  await card.getByRole("radio", { name: "Tuesday" }).click();
  await expect(last(page)).toContainText("They answered: Tuesday");
  await say(page, "ask me something");
  await card.getByRole("textbox", { name: /^Something else/ }).fill("Friday afternoon");
  await card.getByRole("button", { name: "Continue" }).click();
  await expect(last(page)).toContainText("They answered: Friday afternoon");
});

test("PC-5 an approval in the chat says exactly what will happen, with Approve and Decline", async ({ page, request }) => {
  await setPreset(request, "ask", { run_command: "ask" });
  await ask(page, "please run a command");
  const card = page.getByTestId("approval");
  await expect(card).toContainText("echo from-the-agent");
  await expect(status(page)).toContainText("Waiting for you");
  await shot(page, "PC-5");
  await card.getByRole("button", { name: "Allow once" }).click();
  await expect(last(page)).toContainText("Tool said: from-the-agent");
  await say(page, "send an email");
  // A mail waits where it was written, without holding up the chat (PC-29).
  const mail = page.getByTestId("prepared-message");
  await expect(mail).toContainText("sam@example.com");
  await expect(mail.getByRole("textbox", { name: "Subject" })).toHaveValue("Numbers");
  await expect(mail.getByRole("textbox", { name: /^Message to/ })).toHaveValue("Here they are.");
  await mail.getByRole("button", { name: "Don't send" }).click();
  await expect(mail).toHaveAttribute("data-state", "dropped");
  await setPreset(request, "auto");
});

test("PC-32 every card in a chat has one look: a tone darker than the page, no border, the main button first at the left", async ({ page, request }) => {
  await setPreset(request, "auto");
  await ask(page, tool("create_tasks", { tasks: [{ title: "Compare the two quotes" }] }));
  await expect(page.getByTestId("result-card")).toBeVisible();
  await say(page, "ask me something");
  await page.getByTestId("question-card").getByRole("radio", { name: "Tuesday" }).click();
  await expect(page.getByTestId("answered-question")).toBeVisible();
  await setPreset(request, "ask", { run_command: "ask" });
  await say(page, "send an email");
  const mail = page.getByTestId("prepared-message");
  await expect(mail).toBeVisible();
  // The subject is a box to change it in, not said a second time above it.
  await expect(mail.getByRole("textbox", { name: "Subject" })).toHaveValue("Numbers");
  await expect(mail.getByText("Numbers", { exact: true })).toHaveCount(0);
  await say(page, "please run a command");
  await expect(page.getByTestId("approval")).toBeVisible();
  const looks = async () => page.evaluate(() => ["result-card", "answered-question", "prepared-message", "approval"].map((id) => {
    const { backgroundColor, borderTopWidth, boxShadow, borderTopLeftRadius } = getComputedStyle(document.querySelector(`[data-testid="${id}"]`)!);
    return [backgroundColor, borderTopWidth, boxShadow, borderTopLeftRadius].join(" | ");
  }));
  for (const theme of ["nexus-dark", "nexus-light"]) {
    await page.evaluate((name) => { document.documentElement.dataset.theme = name; }, theme);
    const seen = new Set(await looks());
    expect([...seen]).toHaveLength(1);
    expect([...seen][0]).toContain("| 0px | none |");
    expect([...seen][0]).not.toContain(await page.evaluate(() => getComputedStyle(document.body).backgroundColor));
    await shot(page, `PC-32-${theme}`);
  }
  for (const [card, first] of [["prepared-message", "Send"], ["approval", "Allow once"]] as const) {
    const box = (await page.getByTestId(card).boundingBox())!;
    const button = (await page.getByTestId(card).getByRole("button", { name: first, exact: true }).boundingBox())!;
    expect(button.x - box.x).toBeLessThan(24);
  }
  await page.getByTestId("approval").getByRole("button", { name: "Deny" }).click();
  await setPreset(request, "auto");
});

test("PC-6 Stop ends a running answer, and the chat carries on", async ({ page }) => {
  await ask(page, "slow one to stop");
  await expect(last(page)).toContainText("word1", { timeout: 10_000 });
  await page.getByRole("button", { name: "Stop", exact: true }).click();
  await page.waitForTimeout(1000);
  const words = async () => (await last(page).innerText()).match(/word\d+/g)?.length;
  const kept = await words();
  await expect(status(page)).toContainText("Stopped", { timeout: 15_000 });
  expect(await words(), "nothing is added after Stop").toBe(kept);
  test.info().annotations.push({ type: "partial", description: "the text stops at once, but the status says Working until the model has finished sending" });
  expect(await last(page).innerText()).not.toContain("word29");
  await say(page, "Hello again");
  await expect(last(page)).toContainText("Hello from");

  // Sent just as a wake-up started in this chat, a message was refused and lost (2026-12-26).
  await page.route("**/api/sessions/chat", (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ code: "session.busy", message: "This session is still working. Wait for it, or stop it." }) }), { times: 1 });
  await say(page, "Sent a moment too late");
  await expect(page.getByTestId("user-message").last()).toContainText("Sent a moment too late");
  await expect(last(page)).toContainText("Hello from");
  await page.reload();
  await expect(page.getByTestId("user-message").filter({ hasText: "Sent a moment too late" })).toHaveCount(1);
});

test("PC-7 the email or room you're in is attached as a chip you can remove", async ({ page, request }) => {
  await page.goto(`/mail/all/${await threadId(request, answers.vendor.subject)}`);
  await page.getByRole("main").getByRole("button", { name: "Ask agent" }).click();
  const chip = page.getByTestId("context-chip");
  await expect(chip).toContainText(answers.vendor.subject);
  await shot(page, "PC-7");
  await page.getByRole("button", { name: /^Remove (?!from )/ }).click();
  await expect(chip).toHaveCount(0);
  await connectMatrix(request);
  await page.goto("/messages");
  await page.getByTestId("messages-room").first().click();
  await expect(page.getByTestId("room-message").first()).toBeVisible();
  await shot(page, "PC-7-room");
  test.fail(true, "An email is a chip, removable. In a room the chat is the room itself: nothing says it's attached, and it can't be left out.");
  await expect(chip).toBeVisible({ timeout: 3000 });
});

test("PC-9 copy an answer; edit and resend a question", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await ask(page, "Hello first");
  await expect(last(page)).toContainText("Hello from gpt-best");
  await last(page).hover();
  await last(page).getByRole("button", { name: "Copy" }).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain("Hello from gpt-best");
  const mine = page.getByTestId("user-message").first();
  await mine.hover();
  await mine.getByRole("button", { name: "Edit" }).click();
  const box = page.getByRole("textbox", { name: "Message the agent" });
  await expect(box).toHaveValue("Hello first");
  await say(page, "Hello edited");
  await expect(page.getByTestId("user-message").last()).toContainText("Hello edited");
  await expect(page.getByTestId("agent-message")).toHaveCount(2);
});

test("PC-15 a picture attached in a chat goes with the message as a picture", async ({ page, request }) => {
  const { id } = (await post(request, "/api/commands/session.create", { title: "A picture" })) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
  await page.getByTestId("attach-input").setInputFiles({ name: "whiteboard.png", mimeType: "image/png", buffer: png });
  await expect(page.getByTestId("context-chip")).toContainText("whiteboard");
  await say(page, "What does it show?");
  await expect(last(page)).toContainText("Hello from gpt-best");
  const call = await post(request, "/api/queries/modelCall.get", { session: id });
  const sent = (call.layers as { name: string; masked: string }[]).find((layer) => layer.name === "Task content")!.masked;
  expect(sent).toContain("whiteboard.png");
  expect(sent).toContain("[picture] image/png");
  test.info().annotations.push({ type: "partial", description: "that it goes to the model; what ChatGPT, Claude and Gemini are each sent, Try again and a model that can't see are checked in test_pictures.py" });
});

test("PC-23 a file Posty can't read says why, before it's sent and to Posty", async ({ page, request }) => {
  const { id } = (await post(request, "/api/commands/session.create", { title: "A locked file" })) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
  await page.getByTestId("attach-input").setInputFiles("e2e/fixtures/core/locked.pdf");
  await expect(page.getByTestId("attached-unread")).toHaveText("Password protected");
  await shot(page, "PC-23");
  await say(page, "What does it say?");
  await expect(last(page)).toContainText("Hello from gpt-best");
  const call = await post(request, "/api/queries/modelCall.get", { session: id });
  const sent = (call.layers as { name: string; masked: string }[]).find((layer) => layer.name === "Task content")!.masked;
  expect(sent).toContain("locked.pdf couldn't be read: This PDF has a password");
  test.info().annotations.push({ type: "partial", description: "a locked file passes; scans, HEIC, long files, slides and Word are checked in test_read_files.py" });
});

test("PC-24 Posty is shown the pages of a file that are pictures, and is told which", async ({ page, request }) => {
  const { id } = (await post(request, "/api/commands/session.create", { title: "A signed agreement" })) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
  await page.getByTestId("attach-input").setInputFiles("e2e/fixtures/core/agreement.pdf");
  await expect(page.getByTestId("context-chip")).toContainText("agreement");
  await expect(page.getByTestId("attached-unread")).toHaveCount(0);
  await say(page, "Who signed it?");
  await expect(last(page)).toContainText("Hello from gpt-best");
  const call = await post(request, "/api/queries/modelCall.get", { session: id });
  const sent = (call.layers as { name: string; masked: string }[]).find((layer) => layer.name === "Task content")!.masked;
  expect(sent).toContain("Page 3 of 3");
  expect(sent).toContain("[picture] image/jpeg");
  test.info().annotations.push({ type: "partial", description: "an attached file passes; attachments and pasted pictures in mail are checked in test_read_files.py. Not yet tried on a real model" });
});

test("PC-25 pointing at a source number shows the exact lines, and a click opens its page", async ({ page, request }) => {
  const { documents } = await post(request, "/api/queries/documents.list", { query: "agreement.pdf" });
  const key = documents[0].key;
  await ask(page, `When can the supplier raise the price? ${tool("read_document", { key })} then say Once a year after the first 12 months, by no more than 4%, with 60 days notice [doc:${key}#p2 \u201cAfter that the Supplier may raise prices once a year, by no more than 4%, with 60 days notice in writing\u201d]. Dana Moss signed it [doc:${key}#p3].`);
  await expect(last(page)).toContainText("Dana Moss signed it");
  await expect(last(page)).not.toContainText("[doc:");
  const [lines, signed] = [last(page).getByRole("link", { name: "Source 1" }).first(), last(page).getByRole("link", { name: "Source 1" }).nth(1)];
  await lines.hover();
  const proof = page.getByTestId("citation-proof").first();
  await expect(proof.locator("mark")).toHaveText("After that the Supplier may raise prices once a year, by no more than 4%, with 60 days notice in writing");
  await expect(proof).toContainText("agreement.pdf · page 2");
  await shot(page, "PC-25");
  await page.mouse.move(0, 0);
  // A scan has no words to show, so only its page is named.
  await signed.hover();
  await expect(page.getByRole("tooltip")).toHaveText("agreement.pdf · page 3");
  await expect(page.getByTestId("citation-proof")).toHaveCount(0);
  await signed.click();
  await expect(page.getByTestId("pdf-frame")).toHaveAttribute("src", /#page=3$/);
});

test("IL-53 what Posty finds is Noted in the chat, with Undo", async ({ page, request }) => {
  const fact = "The Apollo files are in the team drive, under Final";
  const { id } = (await post(request, "/api/commands/session.create", { title: "Apollo files" })) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  await settle(page);
  await say(page, tool("write_memory", { text: fact, kind: "fact", topic: "found" }));
  const line = page.getByRole("note").filter({ hasText: "Noted:" });
  await expect(line).toContainText(fact);
  await shot(page, "IL-53");
  const active = async () => ((await post(request, "/api/queries/memory.list", { status: "active" })).rows as { text: string }[]).some((row) => row.text === fact);
  expect(await active()).toBe(true);
  await line.getByRole("button", { name: "Undo" }).click();
  await expect(page.getByRole("note").filter({ hasText: "Undone:" })).toContainText(fact);
  expect(await active()).toBe(false);
});
