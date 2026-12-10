import { expect, test, type Page } from "@playwright/test";
import { answers, openCoreHome, people, settle, shot } from "./mailbox";

// Section 8 of docs/CORE_FEATURES.md: search. Messages join in iteration 2.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

const palette = async (page: Page, words: string) => {
  await page.goto("/mail/all");
  await settle(page);
  await page.keyboard.press("ControlOrMeta+k");
  await page.getByRole("dialog", { name: "Search" }).getByRole("searchbox").fill(words);
  return page.getByRole("dialog", { name: "Search" }).getByTestId("palette-result");
};
const full = async (page: Page, words: string) => {
  await page.goto(`/search?q=${encodeURIComponent(words)}`);
  return page.getByTestId("search-hit");
};

test("SR-1 results as you type in ⌘K", async ({ page }) => {
  const results = await palette(page, answers.search.subjectWord);
  await expect(results.filter({ hasText: answers.search.subject })).toBeVisible();
  await shot(page, "SR-1");
});

test("SR-2 results show names and highlighted words", async ({ page }) => {
  const hits = await full(page, answers.search.subjectWord);
  const hit = hits.filter({ hasText: answers.search.subject });
  await expect(hit).toBeVisible();
  await expect(hit.locator("mark").first()).toContainText(new RegExp(answers.search.subjectWord, "i"));
  await shot(page, "SR-2");
  await expect(hit, "the sender's name").toContainText(people.arjun.name);
  await expect(hit, "not a list of addresses").not.toContainText(people.arjun.address);
});

test("SR-3 one result per conversation", async ({ page }) => {
  const hits = await full(page, "vendor review");
  await expect(hits.first()).toBeVisible();
  await shot(page, "SR-3");
  await expect(hits.filter({ hasText: answers.vendor.subject })).toHaveCount(1);
});

test("SR-4 typed from: narrows to one sender", async ({ page }) => {
  const hits = await full(page, `status from:${people.arjun.address}`);
  await expect(hits.first()).toBeVisible();
  for (const text of await hits.allInnerTexts()) expect(text).toMatch(new RegExp(`${people.arjun.name}|${people.arjun.address}`));
  await shot(page, "SR-4");
});

test("SR-5 words inside attachments are found", async ({ page }) => {
  const hits = await full(page, answers.search.attachmentWord);
  await expect(hits.filter({ hasText: answers.search.attachmentSubject })).toBeVisible({ timeout: 30_000 });
  await shot(page, "SR-5");
});

test("SR-6 back from a result keeps the search and its filters", async ({ page }) => {
  const hits = await full(page, `${answers.search.subjectWord} from:${people.arjun.address}`);
  await hits.first().click();
  await expect(page).not.toHaveURL(/\/search\?/);
  await page.goBack();
  await expect(page.getByRole("searchbox").first()).toHaveValue(new RegExp(answers.search.subjectWord));
  await expect(page.getByRole("searchbox").first()).toHaveValue(/from:/);
  await shot(page, "SR-6");
});

test("SR-7 recent searches when the box is empty, each removable, with words to try", async ({ page }) => {
  const results = await full(page, answers.search.subjectWord);
  await expect(results.first()).toBeVisible();
  // Kept once it settles with results, not for every half-typed word.
  await page.waitForTimeout(1500);
  await page.goto("/mail/all");
  await settle(page);
  await page.keyboard.press("ControlOrMeta+k");
  const dialog = page.getByRole("dialog", { name: "Search" });
  const recent = dialog.getByRole("region", { name: "Recent" });
  await expect(recent.getByText(answers.search.subjectWord)).toBeVisible();
  await dialog.getByRole("region", { name: "Try" }).getByRole("button", { name: "is:unread" }).click();
  await expect(dialog.getByRole("searchbox")).toHaveValue("is:unread ");
  await dialog.getByRole("searchbox").fill("");
  await shot(page, "SR-7");
  await recent.getByRole("button", { name: `Remove ${answers.search.subjectWord}` }).click();
  await expect(recent.getByText(answers.search.subjectWord), "removed").toHaveCount(0);
});

test("SR-8 no results says so, and offers a looser search", async ({ page }) => {
  await full(page, "qwxyzzy is:unread");
  const none = page.getByTestId("search-none");
  await expect(none).toContainText("Nothing matches");
  await shot(page, "SR-8");
  await none.getByRole("button", { name: "Search just “qwxyzzy”" }).click();
  await expect(page).toHaveURL(/q=qwxyzzy(&|$)/);
  await page.getByTestId("search-none").getByRole("button", { name: "Search documents" }).click();
  await expect(page).toHaveURL(/in=documents/);
});

