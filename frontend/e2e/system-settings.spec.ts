import { expect, test } from "@playwright/test";

// The servers themselves are proven against fake ones in backend/tests/test_system_settings.py.
const presets = [
  { domain: "gmail.com", label: "Gmail", imap_host: "imap.gmail.com", imap_port: 993, smtp_host: "smtp.gmail.com", smtp_port: 465, secure: true, protocol: "imap", system: false },
  { domain: "*", label: "Company mail", imap_host: "10.0.0.2", imap_port: 995, smtp_host: "10.0.0.2", smtp_port: 25, secure: true, protocol: "pop3", system: true, address_domain: "corp.example" },
];
const noAccount = { active: null, accounts: [] };
const tested = { ok: true, total: 0, counts: [], suggested_pull: 0, results: [] };

test.beforeAll(async ({ request }) => {
  // So this file also works alone: a Home and a finished setup. Harmless if they already exist.
  await request.post("/api/home/choose", { data: { path: `${process.env.E2E_HOME}/NexusAI` } });
  await request.post("/api/commands/onboarding.finish", { data: {} });
});

test("with system settings, a mail account only asks for a username and password", async ({ page }) => {
  await page.route("**/api/queries/mail.presets", (route) => route.fulfill({ json: { presets } }));
  await page.route("**/api/queries/mail.accounts", (route) => route.fulfill({ json: noAccount }));
  const sent: Array<{ profile: Record<string, unknown> }> = [];
  await page.route("**/api/commands/mail.accounts.test", (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: tested });
  });
  await page.goto("/connectors?connector=email");
  await expect(page.getByRole("textbox", { name: "Username" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Password" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Server" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Server details" })).toHaveCount(0);

  await page.getByRole("textbox", { name: "Username" }).fill("priya");
  await page.getByRole("textbox", { name: "Password" }).fill("secret");
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect.poll(() => sent.length).toBe(1);
  expect(sent[0]?.profile).toMatchObject({ system: true, protocol: "pop3", address: "priya@corp.example" });

  // Gmail still goes to Gmail, however the company's server is set.
  await page.getByRole("textbox", { name: "Username" }).fill("priya@gmail.com");
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect.poll(() => sent.length).toBe(2);
  expect(sent[1]?.profile).toMatchObject({ system: false, protocol: "imap", imap: { host: "imap.gmail.com" } });
});

test("with system settings, the company server is one row and the other models still show", async ({ page }) => {
  const list = {
    providers: [
      { id: "chatgpt", state: "signed_out", models: [] },
      { id: "claude-cli", state: "ready", detail: "team", models: [{ id: "claude-cli/opus", name: "Opus" }] },
      { id: "gemini-cli", state: "installed", detail: "0.9.0", models: [{ id: "gemini-cli", name: "Gemini CLI's default" }] },
      { id: "litellm", state: "ready", models: [{ id: "litellm/model-a", name: "model-a" }, { id: "litellm/model-b", name: "model-b" }] },
    ],
    default_provider: "litellm",
    default_model: "litellm/model-a",
    managed: true,
  };
  await page.route("**/api/queries/models.status", (route) => route.fulfill({ json: { connected: true, selected_model: "model-a", login: { state: "idle" }, managed: true } }));
  await page.route("**/api/queries/models.providers", (route) => route.fulfill({ json: list }));
  await page.goto("/settings?section=models");
  const company = page.getByTestId("provider-litellm");
  await expect(company).toContainText("Set up by your company");
  await expect(company.getByTestId("provider-default")).toBeVisible();
  await expect(company.getByRole("button", { name: /Change|Set up/ })).toHaveCount(0);
  await expect(page.getByTestId("provider-claude-cli").getByRole("button", { name: "Make default" })).toBeVisible();
  await expect(page.getByTestId("provider-gemini-cli")).toBeVisible();
  await expect(page.getByText(/address|API key/i)).toHaveCount(0);
});
