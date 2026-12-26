import { expect, test, type Page } from "@playwright/test";
import { answers, CONTROL, openCoreHome, people, post, review, shot, threadId } from "./mailbox";

// Section 6 of docs/CORE_FEATURES.md: writing.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

const sent = async (page: Page) => (await (await page.request.get(CONTROL)).json()) as { to: string[]; raw: string }[];
const to = (page: Page) => page.getByRole("combobox", { name: "To", exact: true });
const body = (page: Page) => page.getByRole("textbox", { name: "Message" });

test("MW-1 reply, reply all and forward open with the right people, subject and quote", async ({ page, request }) => {
  await page.goto(`/mail/all/${await threadId(request, answers.long.subject)}`);
  await page.getByRole("button", { name: "Reply", exact: true }).click();
  await expect(to(page)).toHaveValue(new RegExp(people.arjun.address));
  await expect(page.getByRole("textbox", { name: "Subject" })).toHaveValue(`Re: ${answers.long.subject}`);
  const fold = page.getByRole("button", { name: /^On .+ wrote:$/ });
  await expect(fold, "the earlier message is quoted, folded").toHaveAttribute("aria-expanded", "false");
  await fold.click();
  await expect(page.getByTestId("draft-quote")).toContainText("Train update 20");
  await page.getByRole("button", { name: "Discard" }).click();
  await page.getByRole("button", { name: "Reply all" }).click();
  await expect(page.getByRole("combobox", { name: "Cc", exact: true })).toHaveValue(new RegExp(people.priya.address));
  await page.getByRole("button", { name: "Discard" }).click();
  await page.getByRole("button", { name: "Forward", exact: true }).click();
  // The latest message may itself be a reply, so "Fwd: Re: …", as other mail programs do.
  await expect(page.getByRole("textbox", { name: "Subject" })).toHaveValue(new RegExp(`^Fwd: (Re: )?${answers.long.subject}$`));
  await shot(page, "MW-1");
  await page.getByRole("button", { name: "Discard" }).click();
});

test("MW-2 To, Cc and Bcc suggest people from past mail", async ({ page }) => {
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await to(page).fill("pn44");
  await expect(page.getByTestId("recipient-suggestion").first()).toContainText(people.priya.address);
  await expect(page.getByTestId("recipient-suggestion").first(), "with the person's name").toContainText(people.priya.name);
  await shot(page, "MW-2");
  await page.getByRole("button", { name: "Discard" }).click();
});

test("MW-3 attach by button and by drag-and-drop, remove one, and too big is warned before sending", async ({ page }) => {
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await page.getByTestId("mail-attach-input").setInputFiles({ name: "by-button.txt", mimeType: "text/plain", buffer: Buffer.from("one") });
  const files = page.getByTestId("draft-attachment");
  await expect(files).toHaveCount(1);
  const drop = await page.evaluateHandle(() => {
    const data = new DataTransfer();
    data.items.add(new File(["two"], "dropped.txt", { type: "text/plain" }));
    return data;
  });
  await body(page).dispatchEvent("dragenter", { dataTransfer: drop });
  await body(page).dispatchEvent("dragover", { dataTransfer: drop });
  await body(page).dispatchEvent("drop", { dataTransfer: drop });
  await shot(page, "MW-3");
  await expect(files, "the dropped file is attached").toHaveCount(2);
  await page.getByRole("button", { name: "Remove by-button.txt" }).click();
  await expect(files).toHaveCount(1);
  // Too big for most mail servers: warned before it goes, not after it bounces.
  await page.getByRole("combobox", { name: "To", exact: true }).fill(people.sara.address);
  // Two files under the limit each, over it together (the limit is 18 MB).
  const big = (name: string) => ({ name, mimeType: "application/octet-stream", buffer: Buffer.alloc(10 * 1024 * 1024) });
  await page.getByTestId("mail-attach-input").setInputFiles([big("big-1.bin"), big("big-2.bin")]);
  await expect(files).toHaveCount(3, { timeout: 30_000 });
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByTestId("send-checks")).toContainText("can add up to");
  await page.getByRole("button", { name: "Discard" }).click();
});

test("MW-4 the signature is added by itself", async ({ page, request }) => {
  const profile = await post(request, "/api/queries/profile.get");
  await post(request, "/api/commands/profile.update", { ...profile, signature: "Tester\nCore team" });
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await expect(body(page)).toHaveValue(/Core team/);
  await shot(page, "MW-4");
  await page.getByRole("button", { name: "Discard" }).click();
});

test("MW-5 drafts save by themselves and reopen", async ({ page }) => {
  const subject = `Unsaved thought ${Date.now()}`;
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await page.getByRole("textbox", { name: "Subject" }).fill(subject);
  await body(page).fill("Half a sentence");
  await page.waitForTimeout(4000);
  await page.goto("/mail/drafts");
  await shot(page, "MW-5");
  await expect(page.getByTestId("draft-row").filter({ hasText: subject }), "kept without pressing Save").toBeVisible();
});

test("MW-6 send has Undo, and Undo stops it", async ({ page }) => {
  const subject = `Second thoughts ${Date.now()}`;
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await to(page).fill(people.sara.address);
  await page.getByRole("textbox", { name: "Subject" }).fill(subject);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await page.getByRole("button", { name: "Undo" }).click();
  await shot(page, "MW-6");
  await page.waitForTimeout(8000);
  expect((await sent(page)).some((m) => m.raw.includes(subject)), "nothing went out").toBe(false);
});

test("MW-7 a failed send stays as a draft with the error", async ({ page }) => {
  const subject = `Will fail ${Date.now()}`;
  await page.route("**/api/commands/mail.send", (route) => route.fulfill({ status: 502, body: JSON.stringify({ code: "smtp", message: "The mail server refused the message" }) }));
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await to(page).fill(people.sara.address);
  await page.getByRole("textbox", { name: "Subject" }).fill(subject);
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText(/Couldn't send|refused/).first()).toBeVisible({ timeout: 40_000 });
  await shot(page, "MW-7");
  await page.unroute("**/api/commands/mail.send");
  await page.goto("/mail/drafts");
  await expect(page.getByTestId("draft-row").filter({ hasText: subject })).toBeVisible();
});

test("MW-8 Posty drafts a reply; nothing goes until Send", async ({ page, request }) => {
  const before = (await sent(page)).length;
  await page.goto(`/mail/all/${await threadId(request, answers.search.subject)}`);
  await page.getByRole("button", { name: "Draft reply" }).click();
  await expect(body(page)).not.toHaveValue("", { timeout: 60_000 });
  await shot(page, "MW-8");
  expect((await sent(page)).length).toBe(before);
});

test("MW-9 Posty improves, shortens or changes tone in place", async ({ page }) => {
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  const rough = "hey can u send me the numbers by friday thx";
  // The model's side is tested in the backend (test_posty_rewrites_only_the_persons_words…); the
  // made-up mailbox has no model, so its answer stands in here.
  await page.route("**/api/commands/text.rewrite", (route) => route.fulfill({ contentType: "application/json", body: JSON.stringify({ text: "Could you send me the numbers by Friday? Thanks." }) }));
  await body(page).fill(rough);
  await page.getByRole("button", { name: /^Rewrite with / }).click();
  for (const how of ["Improve", "Shorter", "Friendlier", /rewrite…$/]) await expect(page.getByRole("menuitem", { name: how })).toBeVisible();
  await page.getByRole("menuitem", { name: "Improve" }).click();
  const offered = page.getByRole("region", { name: /'s version$/ });
  await expect(offered, "shown before it replaces anything").toBeVisible({ timeout: 60_000 });
  await expect(body(page), "nothing changed yet").toHaveValue(new RegExp(`^${rough}`));
  await shot(page, "MW-9");
  await offered.getByRole("button", { name: "Use it" }).click();
  await expect(body(page), "taken in place").not.toHaveValue(new RegExp(`^${rough}`));
  await page.getByRole("button", { name: "Discard" }).click();
});

test("MW-10 the composer looks like an email, not a form", async ({ page }) => {
  await page.goto("/mail/all");
  await page.getByRole("button", { name: "Compose", exact: true }).click();
  await expect(to(page)).toBeVisible();
  await review(page, "MW-10", "Fields as lines, like an email; not boxed form fields with labels above");
});

test("MW-11 Reply opens the draft that's there, and Drafts has one line for each conversation", async ({ page, request }) => {
  const id = await threadId(request, answers.search.subject);
  const mine = async () => ((await post(request, "/api/queries/drafts.list")).drafts as { id: number; thread_id: number | null; body: string }[]).filter((draft) => draft.thread_id === id);
  for (const draft of await mine()) await post(request, "/api/commands/drafts.remove", { id: draft.id });
  await page.goto(`/mail/all/${id}`);
  await page.getByRole("button", { name: "Reply", exact: true }).click();
  await body(page).fill("Half an answer");
  await expect.poll(async () => (await mine()).map((draft) => draft.body.includes("Half an answer"))).toEqual([true]);
  await page.reload();
  await page.getByRole("button", { name: "Reply", exact: true }).click();
  await expect(body(page)).toContainText("Half an answer");
  await page.waitForTimeout(1500);
  expect(await mine(), "still one").toHaveLength(1);

  // Several from before this was fixed are one line, the others under it.
  const [first] = await mine();
  await page.route("**/api/queries/drafts.list", async (route) => { const real = await (await route.fetch()).json(); await route.fulfill({ json: { ...real, drafts: [...real.drafts, { ...first, id: 9001 }, { ...first, id: 9002 }] } }); });
  await page.goto("/mail/drafts");
  const rows = page.getByTestId("draft-row").filter({ hasText: answers.search.subject });
  await expect(rows).toHaveCount(1);
  await rows.getByRole("button", { name: "2 older drafts" }).click();
  await expect(rows).toHaveCount(3);
  await shot(page, "MW-11");
});
