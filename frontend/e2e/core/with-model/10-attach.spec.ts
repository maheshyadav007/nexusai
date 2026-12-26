import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { answers, connectMatrix, openCoreHome, sentToModel, settle, shot, signIn } from "../mailbox";

// Section 10 of docs/CORE_FEATURES.md: putting mail, files, rooms, pictures and links beside a question.

// Its own bytes: the same picture twice is one document, under the name it first came with.
const PICTURE = Buffer.concat([Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64"), Buffer.from("pasted")]).toString("base64");
const dock = (page: Page) => page.getByTestId("assistant-dock");
const box = (page: Page) => page.getByRole("textbox", { name: "Message the agent" });
const tiles = (page: Page) => page.getByTestId("context-chip");
const mail = (page: Page, subject: string) => page.getByTestId("thread-row").filter({ hasText: subject });
const last = (page: Page) => page.getByTestId("agent-message").last();
const newChat = async (page: Page) => {
  await page.getByTestId("assistant-pill").click();
  await dock(page).getByRole("button", { name: "New chat", exact: true }).last().click();
  await expect(tiles(page)).toHaveCount(0);
};
const tick = async (page: Page, row: ReturnType<typeof mail>) => {
  await row.hover();
  await row.getByRole("checkbox").click();
};
const send = async (page: Page, words: string) => {
  await box(page).fill(words);
  await dock(page).getByRole("button", { name: "Send", exact: true }).click();
};
/** Picks a row up, takes it to the corner, where Posty opens, and lets go over it. */
const dragToCorner = async (page: Page, row: ReturnType<typeof mail>) => {
  await row.scrollIntoViewIfNeeded();
  const from = (await row.boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(from.x + from.width / 2 + 40, from.y + from.height / 2 + 20, { steps: 5 });
  const pill = (await page.getByTestId("assistant-pill").boundingBox())!;
  await page.mouse.move(pill.x + pill.width / 2, pill.y + pill.height / 2, { steps: 10 });
  await expect(dock(page), "it opens to be dropped on").toBeVisible();
  const to = (await dock(page).boundingBox())!;
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 6 });
  await page.mouse.up();
};
/** What the model was sent for a question, whatever chat it was asked in. */
const told = async (request: APIRequestContext, words: string) => {
  const sent = (await sentToModel(request)).findLast((body) => body.includes(words));
  expect(sent, "the question reached the model").toBeTruthy();
  return sent!;
};
const paste = (page: Page, data: { text?: string; picture?: string }) =>
  box(page).evaluate((element, { text, picture }) => {
    const clipboard = new DataTransfer();
    if (text) clipboard.setData("text/plain", text);
    if (picture) clipboard.items.add(new File([Uint8Array.from(atob(picture), (letter) => letter.charCodeAt(0))], "image.png", { type: "image/png" }));
    element.dispatchEvent(new ClipboardEvent("paste", { clipboardData: clipboard, bubbles: true, cancelable: true }));
  }, data);

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
  await signIn(request);
});

test("PC-36 ticked mails are dragged onto Posty together, and asked about", async ({ page, request }) => {
  await page.goto("/mail/all");
  await settle(page);
  await newChat(page);
  await tick(page, mail(page, answers.vendor.subject));
  await tick(page, mail(page, answers.search.subject));
  await mail(page, answers.vendor.subject).scrollIntoViewIfNeeded();
  const from = (await mail(page, answers.vendor.subject).boundingBox())!;
  const to = (await dock(page).boundingBox())!;
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 3, { steps: 8 });
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 4 });
  await expect(page.getByTestId("drop-to-ask")).toHaveText("Drop to ask");
  await shot(page, "PC-36");
  await page.mouse.up();
  await expect(page.getByTestId("drop-to-ask")).toHaveCount(0);
  await expect(tiles(page)).toHaveCount(2);
  await expect(tiles(page).filter({ hasText: answers.vendor.subject })).toContainText("Priya");
  await send(page, "Which of these is due first?");
  await expect(last(page)).toContainText("Hello from gpt-best");
  const sent = await told(request, "Which of these is due first?");
  expect(sent).toContain(answers.vendor.subject);
  expect(sent).toContain(answers.search.subject);
  await connectMatrix(request);
  await page.goto("/messages");
  const room = page.getByTestId("messages-room").first();
  await dragToCorner(page, room);
  await expect(tiles(page)).toHaveCount(1);
});

test("PC-37 right-click, Ask Posty adds mail, documents and rooms to the chat that's open", async ({ page, request }) => {
  await connectMatrix(request);
  await page.goto("/mail/all");
  await settle(page);
  await newChat(page);
  const askFrom = async (row: ReturnType<typeof mail>) => {
    await row.click({ button: "right" });
    const first = page.getByRole("menu").getByRole("menuitem").first();
    await expect(first).toHaveText("Ask Posty");
    await first.click();
  };
  await askFrom(mail(page, answers.vendor.subject));
  await expect(tiles(page)).toHaveCount(1);
  await expect(box(page)).toBeFocused();
  await page.getByRole("link", { name: "Documents", exact: true }).click();
  await askFrom(page.getByTestId("document-row").filter({ hasText: "pantry" }));
  await expect(tiles(page)).toHaveCount(2);
  await page.getByRole("link", { name: /^Messenger/ }).click();
  await expect(dock(page)).toHaveCount(0);
  await askFrom(page.getByTestId("messages-room").first());
  await expect(dock(page)).toBeVisible();
  await expect(tiles(page)).toHaveCount(3);
  await shot(page, "PC-37");
  await send(page, "What do these have in common?");
  await expect(last(page)).toContainText("Hello from gpt-best");
  const sent = await told(request, "What do these have in common?");
  expect(sent).toContain("Mail conversation");
  expect(sent).toContain("pantry.txt");
  expect(sent).toContain("Message room");
});

test("PC-38 a screenshot or a link pasted in the box becomes a tile", async ({ page }) => {
  await page.route("**/api/commands/chat.readLink", async (route) => {
    const { url } = route.request().postDataJSON() as { url: string };
    await route.fulfill({ json: url.includes("closed") ? { url, title: "closed.example", problem: "The page needs a sign-in." } : { url, title: "Support plans", problem: null } });
  });
  await page.goto("/today");
  await settle(page);
  await newChat(page);
  await paste(page, { picture: PICTURE });
  await expect(tiles(page).first()).toContainText("Screenshot");
  await expect(tiles(page).first()).toContainText("Pasted");
  await paste(page, { text: "https://www.contoso.example/support" });
  await expect(tiles(page).nth(1)).toContainText("Support plans");
  await expect(tiles(page).nth(1)).toContainText("contoso.example");
  await paste(page, { text: "https://closed.example/page" });
  await expect(tiles(page).nth(2)).toContainText("Couldn't open");
  await expect(box(page), "a link becomes a tile, not words").toHaveValue("");
  await shot(page, "PC-38");
});

test("PC-39 what's attached is a tile in the box, gone from it once sent, and stands with the question", async ({ page, request }) => {
  await page.goto("/mail/all");
  await settle(page);
  await newChat(page);
  await mail(page, answers.vendor.subject).click({ button: "right" });
  await page.getByRole("menuitem", { name: "Ask Posty" }).click();
  await page.getByTestId("attach-input").setInputFiles([{ name: "Budget 2027.csv", mimeType: "text/csv", buffer: Buffer.from("item,cost\ndesk,120") }, { name: "extra.txt", mimeType: "text/plain", buffer: Buffer.from("extra words") }]);
  await expect(tiles(page)).toHaveCount(3);
  await expect(tiles(page).filter({ hasText: "Budget 2027" })).toContainText("CSV, uploaded");
  const extra = tiles(page).filter({ hasText: "extra" });
  await extra.hover();
  await extra.getByRole("button", { name: "Remove extra" }).click();
  await expect(tiles(page)).toHaveCount(2);
  await shot(page, "PC-39");
  await send(page, "Does the quote fit the budget?");
  await expect(tiles(page)).toHaveCount(0);
  const sent = page.getByTestId("user-message").first().getByTestId("sent-thing");
  await expect(sent).toHaveCount(2);
  await expect(last(page)).toContainText("Hello from gpt-best");
  await shot(page, "PC-39-sent");
  await page.reload();
  await expect(sent, "it still stands there later").toHaveCount(2);
  await expect(tiles(page)).toHaveCount(0);
  await send(page, "And next year?");
  await expect(page.getByTestId("agent-message")).toHaveCount(2);
  await expect(last(page)).toContainText("Hello from gpt-best");
  expect(await told(request, "And next year?"), "the first question's things are still known").toContain("Budget 2027");
  await sent.first().getByRole("button").click();
  await expect(page.getByTestId("thread-preview")).toBeVisible();
});

test("PC-40 + lists files, Mail, Documents and Messenger, and several are picked at once", async ({ page, request }) => {
  await connectMatrix(request);
  await page.goto("/today");
  await settle(page);
  await newChat(page);
  const pick = async (from: string) => {
    await dock(page).getByTestId("attach").click();
    await page.getByRole("menuitem", { name: from }).click();
    return page.getByRole("dialog");
  };
  await dock(page).getByTestId("attach").click();
  await expect(page.getByRole("menuitem")).toHaveText(["Upload a file", "Mail", "Documents", "Messenger"]);
  await page.keyboard.press("Escape");
  let picker = await pick("Mail");
  await picker.getByTestId("attach-row").nth(0).click();
  await picker.getByTestId("attach-row").nth(1).click();
  await shot(page, "PC-40");
  await picker.getByRole("button", { name: "Attach 2" }).click();
  await expect(tiles(page)).toHaveCount(2);
  picker = await pick("Documents");
  await picker.getByRole("textbox").fill("pantry");
  await expect(picker.getByTestId("attach-row")).toHaveCount(1);
  await picker.getByTestId("attach-row").click();
  await picker.getByRole("button", { name: "Attach", exact: true }).click();
  picker = await pick("Messenger");
  await picker.getByTestId("attach-row").first().click();
  await picker.getByRole("button", { name: "Attach", exact: true }).click();
  await expect(tiles(page)).toHaveCount(4);
});

test("PC-41 a file from the computer dropped on Posty is attached, and the button in the corner takes a drop too", async ({ page }) => {
  await page.goto("/mail/all");
  await settle(page);
  await newChat(page);
  const files = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(new File(["Dropped words"], "Dropped note.txt", { type: "text/plain" }));
    return data;
  });
  await dock(page).getByRole("textbox").dispatchEvent("dragover", { dataTransfer: files });
  await expect(page.getByTestId("drop-to-ask")).toBeVisible();
  await dock(page).getByRole("textbox").dispatchEvent("drop", { dataTransfer: files });
  await expect(tiles(page)).toContainText("Dropped note");
  await page.keyboard.press("Escape");
  await expect(dock(page)).toHaveCount(0);
  await dragToCorner(page, mail(page, answers.vendor.subject));
  await expect(tiles(page).filter({ hasText: answers.vendor.subject })).toHaveCount(1);
});
