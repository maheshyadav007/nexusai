import { expect, test } from "@playwright/test";
const levels = ["minimal", "low", "medium", "high"];
test("the chat's picker lists every signed-in provider and the picked model's thinking", async ({ page }) => {
  const list = {
    providers: [
      { id: "chatgpt", state: "ready", models: [{ id: "chatgpt/gpt-5.5", name: "GPT-5.5", efforts: [] }] },
      { id: "claude-cli", state: "signed_out", models: [] },
      { id: "gemini", state: "ready", default_effort: "medium", models: [{ id: "gemini", name: "3.8 Flash", efforts: levels }, { id: "gemini/gemini-3.1-pro-preview", name: "3.1 Pro Preview", efforts: levels }] },
      { id: "litellm", state: "not_set_up", models: [] },
    ],
    default_provider: "gemini",
    default_model: "gemini",
    managed: false,
  };
  await page.route("**/api/queries/models.providers", (route) => route.fulfill({ json: list }));
  const created = await page.request.post("/api/commands/session.create", { data: { title: "Chat" } });
  const { id } = (await created.json()) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  const picker = page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" });
  await expect(picker).toHaveText("3.8 Flash (default) · Medium");
  await picker.click();
  await expect(page.getByTestId("model-group")).toHaveCount(2);
  await page.getByRole("radio", { name: "High" }).click();
  await expect(picker).toHaveText("3.8 Flash (default) · High");
  await page.screenshot({ path: "/Users/maheshyadav/Projects/nexusai/output/model-effort-picker-mockup/picker-built.png" });
  await page.getByTestId("model-option").filter({ hasText: "GPT-5.5" }).click();
  await expect(picker).toHaveText("GPT-5.5");
  await page.reload();
  await expect(page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" })).toHaveText("GPT-5.5");
  // A new chat starts on what was last picked, not on the default (2026-12-09).
  await page.goto("/today");
  await page.getByTestId("assistant-pill").click();
  const dock = page.getByTestId("assistant-dock");
  await dock.getByRole("button", { name: "New chat", exact: true }).click();
  await expect(dock.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" })).toHaveText("GPT-5.5");
});
