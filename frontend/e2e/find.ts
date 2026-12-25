import type { Page } from "@playwright/test";

/** Type in a page's search, which is an icon in its header until it's needed. */
export async function findIn(page: Page, label: string, words: string): Promise<void> {
  const field = page.getByRole("searchbox", { name: label });
  if (!(await field.isVisible())) await page.getByRole("button", { name: label, exact: true }).click();
  await field.fill(words);
}
