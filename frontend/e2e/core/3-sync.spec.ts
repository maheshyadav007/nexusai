import { expect, test } from "@playwright/test";
import { CONTROL, openCoreHome, post, shot } from "./mailbox";

// Section 3 of docs/CORE_FEATURES.md: mail accounts and sync. MA-1 (test connection) and MA-5
// (PST import) are proven by the main suite (e2e/mail.spec.ts); the report maps them there.

test.beforeAll(async ({ request }) => {
  await openCoreHome(request);
});

test("MA-2 new mail appears within a minute, without reloading", async ({ page, request }) => {
  await page.goto("/mail/all");
  const subject = `Fresh arrival ${Date.now()}`;
  await post(request, CONTROL, { subject, sender: "Arjun Mehta <amehta@corp.example>" });
  await expect(page.getByTestId("thread-row").filter({ hasText: subject })).toBeVisible({ timeout: 60_000 });
  await shot(page, "MA-2");
});

test("MA-3 mail sent while sync was stopped arrives once it's back, with no duplicates", async ({ page, request }) => {
  await page.goto("/connectors?connector=email");
  await page.getByTestId("mail-account").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Pause" }).click();
  await expect(page.getByTestId("mail-state")).toContainText("Paused");
  const subject = `While away ${Date.now()}`;
  await post(request, CONTROL, { subject });
  await page.getByTestId("mail-account").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Resume" }).click();
  await expect(page.getByTestId("mail-state")).toContainText("Up to date", { timeout: 30_000 });
  await page.goto("/mail/all");
  const rows = page.getByTestId("thread-row").filter({ hasText: subject });
  await expect(rows).toHaveCount(1, { timeout: 30_000 });
  await expect(rows).not.toContainText(/\s2\s/);
  await shot(page, "MA-3");
});

test("MA-4 sync status: a dot by the title says when it checked; an error shows at once with Fix", async ({ page }) => {
  await page.goto("/connectors?connector=email");
  await expect(page.getByTestId("mail-state")).toContainText(/Up to date|Syncing|Paused/);
  await shot(page, "MA-4");
  // The person shouldn't have to find Integrations to see it: the sidebar or mail page says it too.
  await page.goto("/mail/all");
  // A dot beside the list's title; pointing at it says when it last checked.
  const dot = page.getByTestId("sync-dot");
  await expect(dot, "status shown where mail is").toBeVisible();
  await dot.hover();
  await expect(page.getByRole("tooltip"), "pointing says it in words").toContainText(/Up to date · checked|Syncing/);
  await shot(page, "MA-4-dot");
  // An error shows at once, in words, with Fix that opens the account.
  await page.route("**/api/queries/mail.status", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), state: "failed", message: "Can't sign in: the password was refused." } });
  });
  await page.reload();
  const problem = page.getByTestId("sync-problem");
  await expect(problem).toContainText("the password was refused");
  await shot(page, "MA-4-error");
  await problem.getByRole("link", { name: "Fix" }).click();
  await expect(page).toHaveURL(/connectors\?connector=email/);
});

test("MA-6 archiving and deleting in NexusAI never deletes on the server", async ({ request }) => {
  // The fake server keeps every message; NexusAI moves to Archive or Trash, never expunges. Proven at
  // the protocol level by the backend tests; here only that a delete keeps the message reachable.
  const subject = `Keep on server ${Date.now()}`;
  await post(request, CONTROL, { subject });
  let id = 0;
  await expect.poll(async () => {
    id = ((await post(request, "/api/queries/threads.list", { folder: "all", limit: 500 })).threads as { id: number; subject: string }[]).find((t) => t.subject === subject)?.id ?? 0;
    return id;
  }, { timeout: 60_000 }).toBeGreaterThan(0);
  await post(request, "/api/commands/thread.move", { id, to: "trash" });
  await expect.poll(async () => ((await post(request, "/api/queries/threads.list", { folder: "trash", limit: 500 })).threads as { id: number }[]).some((t) => t.id === id)).toBe(true);
});
