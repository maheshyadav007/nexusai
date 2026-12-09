import { expect, test } from "@playwright/test";
const levels = ["minimal", "low", "medium", "high"];
test("the chat's picker lists every signed-in provider and the picked model's thinking", async ({ page }) => {
  const list = {
    providers: [
      { id: "chatgpt", state: "ready", models: [{ id: "chatgpt/gpt-5.5", name: "GPT-5.5", efforts: [] }] },
      { id: "claude-cli", state: "signed_out", models: [] },
      { id: "gemini-cli", state: "ready", direct: true, default_effort: "medium", models: [{ id: "gemini-cli", name: "gemini-3.8-flash", efforts: levels }, { id: "gemini-cli/gemini-3.1-pro-preview", name: "gemini-3.1-pro-preview", efforts: levels }] },
      { id: "litellm", state: "not_set_up", models: [] },
    ],
    default_provider: "gemini-cli",
    default_model: "gemini-cli",
    managed: false,
  };
  await page.route("**/api/queries/models.providers", (route) => route.fulfill({ json: list }));
  const created = await page.request.post("/api/commands/session.create", { data: { title: "Chat" } });
  const { id } = (await created.json()) as { id: string };
  await page.goto(`/agent/sessions/${id}?view=full`);
  const picker = page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" });
  await expect(picker).toHaveText("gemini-3.8-flash (default) · Medium");
  await picker.click();
  await expect(page.getByTestId("model-group")).toHaveCount(2);
  await page.getByRole("radio", { name: "High" }).click();
  await expect(picker).toHaveText("gemini-3.8-flash (default) · High");
  await page.screenshot({ path: "/Users/maheshyadav/Projects/nexusai/output/model-effort-picker-mockup/picker-built.png" });
  await page.getByTestId("model-option").filter({ hasText: "GPT-5.5" }).click();
  await expect(picker).toHaveText("GPT-5.5");
  await page.reload();
  await expect(page.getByTestId("model-picker").getByRole("button", { name: "Model for this chat" })).toHaveText("GPT-5.5");
});
