import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:4052";
export default defineConfig({
  testDir: "e2e", testMatch: "messages.spec.ts", workers: 1,
  use: { baseURL, reducedMotion: "reduce", trace: "retain-on-failure" },
  webServer: {
    command: "node_modules/.bin/next dev -p 4052", url: `${baseURL}/gallery/messages`,
    env: { NEXUSAI_NEXT_DIR: ".next-messages-e2e", NEXUSAI_APP_DATA: mkdtempSync(join(tmpdir(), "nexusai-messages-")) },
    reuseExistingServer: false, timeout: 120_000,
  },
});
