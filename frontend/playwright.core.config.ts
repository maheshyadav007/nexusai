import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import "./e2e/core/suite";
import base from "./playwright.config";
import { MATRIX } from "./e2e/ports";

// The core feature checks (docs/CORE_FEATURES.md), one test per feature ID, on a clean mailbox of
// their own. The same servers as the main suite, on ports of their own (e2e/ports.ts), so the two can run
// at the same time, and the person's app on 4000/4100 can stay open.
//   npx playwright test -c playwright.core.config.ts
//   node scripts/core-report.mjs   → output/core-report/index.html
//   CORE_REUSE=1 E2E_HOME=… npx playwright test -c playwright.core.config.ts -g ML-4   (servers already up)
const home = (process.env.E2E_HOME ??= mkdtempSync(join(tmpdir(), "nexusai-core-")));

export default defineConfig({
  ...base,
  testDir: "e2e/core",
  testIgnore: [],
  outputDir: "test-results/core",
  reporter: [["list"], ["json", { outputFile: "test-results/core/results.json" }]],
  // Each section's file sets up what it needs; one at a time, since they share one mailbox.
  workers: 1,
  timeout: 60_000,
  use: { ...base.use, viewport: { width: 1440, height: 900 } },
  metadata: { home },
  // CORE_REUSE=1: use servers already running (for working on the checks one at a time).
  // A Matrix server with made-up rooms, for the Messages checks (section 12), on a port of its own.
  webServer: process.env.CORE_REUSE ? undefined : [
    { command: `uv run --quiet python tests/matrix_demo.py --port ${new URL(MATRIX).port} --data ${join(home, "matrix")}`, cwd: "../backend", url: `${MATRIX}/_matrix/client/versions`, env: { VIRTUAL_ENV: "" }, reuseExistingServer: false },
    ...[base.webServer ?? []].flat(),
  ],
});
