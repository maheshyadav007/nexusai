// Runs the main browser suite and the core checks side by side, each with its own servers and mailbox.
//   npm run test:e2e:all        logs: test-results/logs/main.log and core.log
import { spawn } from "node:child_process";
import { createWriteStream, mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const frontend = fileURLToPath(new URL("..", import.meta.url));
const logs = fileURLToPath(new URL("../test-results/logs/", import.meta.url));
const cli = fileURLToPath(new URL("../node_modules/@playwright/test/cli.js", import.meta.url));
mkdirSync(logs, { recursive: true });

function suite(name, args) {
  const started = Date.now();
  return new Promise((done) => {
    const log = createWriteStream(`${logs}${name}.log`);
    const child = spawn(process.execPath, [cli, "test", ...args], { cwd: frontend, stdio: ["ignore", "pipe", "pipe"] });
    let tail = "";
    for (const stream of [child.stdout, child.stderr]) {
      stream.on("data", (chunk) => {
        log.write(chunk);
        tail = (tail + chunk).slice(-4000);
      });
    }
    child.once("close", (code) => {
      log.end();
      const counts = tail.split("\n").filter((line) => /^\s+\d+ (passed|failed|skipped|flaky|did not run)/.test(line)).map((line) => line.trim());
      console.log(`${name}: ${code === 0 ? "passed" : "FAILED"} in ${Math.round((Date.now() - started) / 1000)}s (${counts.join(", ")})  test-results/logs/${name}.log`);
      done(code ?? 1);
    });
  });
}

const codes = await Promise.all([
  suite("main", ["--reporter=list", ...process.argv.slice(2)]),
  suite("core", ["-c", "playwright.core.config.ts", ...process.argv.slice(2)]),
]);
process.exitCode = codes.some(Boolean) ? 1 : 0;
