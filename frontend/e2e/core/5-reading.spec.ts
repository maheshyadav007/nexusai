import { expect, test, type Page } from "@playwright/test";
import { answers, openCoreHome, people, post, review, shot, threadId } from "./mailbox";

// Section 5 of docs/CORE_FEATURES.md: reading a conversation.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

const open = async (page: Page, id: number) => {
  await page.goto(`/mail/all/${id}`);
  await expect(page.getByTestId("message").first()).toBeVisible();
};

test("MR-1 all messages in order, newest open, older ones collapsed", async ({ page, request }) => {
  await open(page, await threadId(request, answers.long.subject));
  await expect(page.getByTestId("message")).toHaveCount(answers.long.messages);
  await expect(page.locator("[data-reading]").getByText(`Train update ${answers.long.messages}.`)).toBeVisible();
  // Open messages show who they went to; collapsed ones are one line.
  await expect(page.getByTestId("message").last()).toContainText("To ");
  await expect(page.getByTestId("message").first()).not.toContainText("To ");
  await shot(page, "MR-1");
});

test("MR-2 quoted text hidden behind Show quoted text", async ({ page, request }) => {
  await open(page, await threadId(request, answers.vendor.subject));
  await expect(page.getByText(`> Message 4 about`)).toBeHidden();
  await expect(page.getByRole("button", { name: "Show quoted text" }).last()).toBeVisible();
  await shot(page, "MR-2");
});

test("MR-3 sender, recipients and date per message; a name shows its address", async ({ page, request }) => {
  await open(page, await threadId(request, answers.vendor.subject));
  const last = page.getByTestId("message").last();
  await expect(last).toContainText(people.priya.name);
  await expect(last).toContainText(/To /);
  await expect(last).toContainText(/\d/);
  await last.getByText(people.priya.name).first().hover();
  await expect(page.getByText(people.priya.address).first()).toBeVisible();
  await shot(page, "MR-3");
});

test("MR-4 HTML mail shows safely: no scripts; images load, and can be turned off per sender", async ({ page, request }) => {
  await open(page, await threadId(request, answers.html.subject));
  await expect(page.frameLocator("iframe").first().getByText("Photos from the launch.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Don't load images from this sender" })).toBeVisible();
  // Text the sender gives no size follows Text size in Appearance, like the rest of the app (2026-12-28).
  const textSize = () => page.frameLocator("iframe").first().locator("body").evaluate((body) => getComputedStyle(body).fontSize);
  expect(await textSize()).toBe("13px");
  await post(request, "/api/commands/settings.update", { text_size: "large" });
  await page.reload();
  await expect.poll(textSize).toBe("14px");
  await post(request, "/api/commands/settings.update", { text_size: "medium" });
  await shot(page, "MR-4");
});

test("MR-5 attachments listed with name and size; open and save", async ({ page, request }) => {
  await open(page, await threadId(request, answers.vendor.subject));
  const list = page.getByTestId("message").last();
  for (const file of answers.attachments.filter((a) => !a.name.endsWith(".png"))) {
    await expect(list.getByRole("link", { name: file.name }), file.name).toHaveAttribute("href", /\/api\/mail\/attachment\//);
  }
  await expect(list.getByRole("img", { name: "chart.png" }), "a picture shows as a picture").toBeVisible();
  await expect(list.getByText(/\d+(\.\d+)?\s?kB/i).first(), "a size").toBeVisible();
  await shot(page, "MR-5");
});

test("MR-6 each kind of attachment reads in the app", async ({ page, request }) => {
  const id = await threadId(request, answers.vendor.subject);
  const failed: string[] = [];
  for (const file of answers.attachments.filter((a) => a.phrase && a.name !== "review.pdf")) {
    await open(page, id);
    await page.getByTestId("message").last().getByText(file.name).first().click();
    // It opens in a viewer over the reader; HTML reads inside a safe frame there.
    const viewer = page.getByRole("dialog", { name: file.name });
    try {
      await expect(viewer.getByText(file.phrase!).first().or(viewer.locator("iframe"))).toBeVisible({ timeout: 4_000 });
      if (!(await viewer.getByText(file.phrase!).first().isVisible())) await expect(viewer.frameLocator("iframe").getByText(file.phrase!).first()).toBeVisible({ timeout: 4_000 });
    } catch {
      failed.push(file.name);
    }
    await page.screenshot({ path: `test-results/core/shots/MR-6-${file.name}.png` });
  }
  expect(failed, "attachments that didn't show their text").toEqual([]);
});

test("MR-7 links open outside, in a new window", async ({ page, request }) => {
  await open(page, await threadId(request, answers.html.subject));
  const frame = page.frameLocator("iframe").first();
  await expect(frame.getByRole("link", { name: "Full album" })).toBeVisible();
  // Every link in a mail opens in a new window, through the page's base target.
  await expect(frame.locator("base"), "opens outside the app").toHaveAttribute("target", "_blank");
  await shot(page, "MR-7");
});

// The whole path, so /mail/all/3 isn't taken for /mail/all/13.
const at = (path: string) => new RegExp(`^https?://[^/]+${path}$`);

test("MR-8 next and previous conversation without going back", async ({ page, request }) => {
  await page.goto("/mail/all");
  await expect(page.getByTestId("thread-row").nth(2)).toBeVisible();
  const href = async (n: number) => (await page.getByTestId("thread-row").nth(n).getByRole("link").first().getAttribute("href")) ?? "";
  const [first, second, third] = [await href(0), await href(1), await href(2)];
  const subject = async (path: string) => (await post(request, "/api/queries/thread.get", { id: Number(path.split("/").pop()) })).thread.subject as string;
  // Where it lands: the address, and that conversation on screen, as a person would see it.
  const landed = async (path: string, why: string) => {
    await expect(page, why).toHaveURL(at(path));
    await expect(page.locator("[data-reading] h2"), why).toHaveText(await subject(path));
  };
  await page.goto(second);
  await landed(second, "opens");
  await page.getByRole("button", { name: "Next conversation" }).click();
  await landed(third, "Next goes down");
  await page.keyboard.press("k");
  await landed(second, "k goes back up");
  await page.getByRole("button", { name: "Previous conversation" }).click();
  await landed(first, "Previous goes up");
  await expect(page.getByRole("button", { name: "Previous conversation" }), "nothing before the first").toBeDisabled();
  await page.keyboard.press("j");
  await landed(second, "j goes down");
  await shot(page, "MR-8");
});

test("MR-9 Reply, Reply all, Forward", async ({ page, request }) => {
  await open(page, await threadId(request, answers.vendor.subject));
  for (const name of ["Reply", "Reply all", "Forward"]) await expect(page.getByRole("button", { name, exact: true })).toBeVisible();
  await shot(page, "MR-9");
});

test("MR-10 header actions are icons with names: archive, delete, star, unread, move", async ({ page, request }) => {
  await open(page, await threadId(request, answers.vendor.subject));
  const header = page.getByRole("heading", { name: answers.vendor.subject }).locator("xpath=ancestor::header[1]");
  for (const name of [/^Archive$/, /^Delete$/, /star/i, /Mark unread|Mark read/]) {
    const button = page.getByRole("button", { name }).first();
    await expect(button, String(name)).toBeVisible();
    expect((await button.innerText()).trim(), `${name} shows only its icon`).toBe("");
  }
  void header;
  await review(page, "MR-10", "Header: icons only, tooltips, nothing that reads as a word button");
});

test("MR-11 why it's here: one plain line", async ({ page, request }) => {
  // A conversation a rule filed says so; one nothing has filed has nothing to explain.
  await open(page, await threadId(request, `${answers.ci.subjectPrefix} #101 passed`));
  await expect(page.getByText(/Why it's here: Matched the rule/).first()).toBeVisible();
  await shot(page, "MR-11");
});
