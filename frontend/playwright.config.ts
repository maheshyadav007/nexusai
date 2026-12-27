import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { defineConfig } from "@playwright/test";
import { APP, BACKEND, IMAP_PORT, MAIL_CONTROL, MODEL, SMTP_PORT } from "./e2e/ports";

// Workers reload this file, so they must find the same folder as the servers.
if (!process.env.E2E_HOME) {
  const made = mkdtempSync(join(tmpdir(), "nexusai-e2e-"));
  process.env.E2E_HOME = made;
  // The servers have stopped by then. A folder given in E2E_HOME is the caller's, so it stays.
  process.on("exit", () => rmSync(made, { recursive: true, force: true, maxRetries: 3 }));
}
const home = process.env.E2E_HOME;

export default defineConfig({
  testDir: "e2e",
  // The core feature checks have their own config and mailbox (playwright.core.config.ts).
  testIgnore: "core/**",
  // Playwright clears this folder when it starts, so it isn't the one the core checks write in.
  outputDir: "test-results/main",
  // first-run.spec.ts runs first and sets up the Home the others use.
  workers: 1,
  // Reduced motion keeps colors from being measured halfway through a transition.
  use: { baseURL: APP, contextOptions: { reducedMotion: "reduce" } },
  webServer: [
    // A fake ChatGPT and a test secrets file, so tests never reach a real account or the Keychain.
    { command: "uv run --quiet python tests/fake_chatgpt.py", cwd: "../backend", url: `${MODEL}/docs`, env: { VIRTUAL_ENV: "", FAKE_CHATGPT_PORT: new URL(MODEL).port }, reuseExistingServer: false },
    { command: "uv run --quiet python tests/fake_mail.py", cwd: "../backend", url: MAIL_CONTROL, env: { VIRTUAL_ENV: "", FAKE_MAIL_CONTROL_PORT: new URL(MAIL_CONTROL).port, FAKE_IMAP_PORT: String(IMAP_PORT), FAKE_SMTP_PORT: String(SMTP_PORT) }, reuseExistingServer: false },
    { command: "uv run --quiet python tests/e2e_backend.py", cwd: "../backend", url: `${BACKEND}/api/health`, env: { NEXUSAI_PORT: new URL(BACKEND).port, NEXUSAI_ALLOWED_ORIGINS: APP, NEXUSAI_LEARN_EMAILS: "0", NEXUSAI_APP_DATA: join(home, "app-data"), VIRTUAL_ENV: "", NEXUSAI_MODEL_HUB: "http://127.0.0.1:9", NEXUSAI_CHATGPT_ISSUER: MODEL, NEXUSAI_CHATGPT_BASE_URL: `${MODEL}/codex`, NEXUSAI_SECRETS_TEST_FILE: join(home, "secrets.json"), NEXUSAI_CLAUDE_CLI: `python3 ${resolve("../backend/tests/fake_claude.py")}` }, reuseExistingServer: false },
    // Its own build folder too, so the person's build in .next is never overwritten.
    { command: `node_modules/.bin/next dev -H 127.0.0.1 -p ${new URL(APP).port}`, url: `${APP}/gallery`, env: { NEXUSAI_APP_DATA: join(home, "app-data"), NEXUSAI_DESKTOP_BACKEND_URL: BACKEND, NEXUSAI_ALLOWED_ORIGINS: APP, NEXUSAI_NO_DEV_CACHE: "1", NEXUSAI_NEXT_DIR: process.env.E2E_CORE ? ".next-core" : ".next-e2e" }, reuseExistingServer: false, timeout: 120_000 },
  ],
});
