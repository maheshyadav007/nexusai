// Sets each row's status in docs/CORE_FEATURES.md and docs/CORE_FEATURES_BRIEF.md from the last run of
// the core checks (test-results/core/results.json) and, for the few rows the main suite checks, its log.
//   node scripts/core-status.mjs [test-results/main-suite.log]
//
// ✅ Confirmed: you looked at it in the app (or on the real account) and said it's right. Set by hand, kept.
// ☑️ Verified: its automated check passes.
// 🟡 Unverified: in the app, but no passing check yet (no check, one that covers part of the row, or only a screenshot to judge).
// ❌ Missing: its check fails, or it isn't built.
import { readFileSync, writeFileSync, existsSync } from "node:fs";

const root = new URL("../../", import.meta.url).pathname;
const results = JSON.parse(readFileSync(new URL("../test-results/core/results.json", import.meta.url), "utf8"));
const mainLog = process.argv[2];
// Rows the main suite checks (by these test titles), not the core checks.
const MAIN = {
  "MA-1": "a mail account can be tested, and a wrong password says so",
  "MA-5": "PST imports show progress and can be paused and resumed",
  "ML-2": "the inbox stays fast and scrollable with many threads",
};

const outcome = new Map();
const walk = (suite) => {
  for (const spec of suite.specs ?? []) {
    const id = spec.title.match(/^([A-Z]{2}-\d+)/)?.[1];
    const test = spec.tests[0];
    const last = test?.results.at(-1);
    if (!id || !last) continue;
    const noted = (type) => (test.annotations ?? []).some((note) => note.type === type);
    outcome.set(id, last.status === "passed" ? (noted("partial") ? "part" : noted("review") ? "look" : "pass") : last.status === "skipped" ? "skip" : "fail");
  }
  for (const child of suite.suites ?? []) walk(child);
};
results.suites.forEach(walk);
if (mainLog && existsSync(mainLog)) {
  const log = readFileSync(mainLog, "utf8").replace(/\u001b\[[0-9;]*m/g, "");
  for (const [id, title] of Object.entries(MAIN)) {
    const lines = log.split("\n").filter((line) => line.includes(title) && /[✓✘]/.test(line));
    if (lines.length) outcome.set(id, lines.every((line) => line.includes("✓")) ? "pass" : "fail");
  }
}

const MARK = { pass: "☑️", part: "🟡", look: "🟡", skip: "🟡", fail: "❌" };
/** The new status for a row, from its check if it has one, else from what the row said before. */
function status(id, before) {
  // Your ✅ stays, however it's written.
  if (before.startsWith("✅")) return before;
  const found = outcome.get(id);
  // A note says what its check doesn't cover yet; it stays while the check passes.
  const note = before.replace(/^(✅|☑️|🟡|❌|⚠️|\?)\s*/u, "").trim();
  if (found === "pass") return `☑️${note ? ` ${note}` : ""}`;
  if (found) return `${MARK[found]}${found === "look" ? " judge the look" : found === "part" ? " partly checked" : found === "skip" ? " no check yet" : ""}`;
  if (before.startsWith("❌")) return `❌${note ? ` ${note}` : ""}`;
  return `🟡${note ? ` ${note}` : ""}`;
}

const counts = { "✅": 0, "☑️": 0, "🟡": 0, "❌": 0 };
const full = `${root}docs/CORE_FEATURES.md`;
const fullText = readFileSync(full, "utf8").replace(/^\| ([A-Z]{2}-\d+) \| (.+) \| ([^|]*) \|$/gmu, (_, id, feature, before) => {
  const now = status(id, before.trim());
  counts[[...Object.keys(counts)].find((mark) => now.startsWith(mark)) ?? "🟡"] += 1;
  return `| ${id} | ${feature} | ${now} |`;
});
writeFileSync(full, fullText);

const brief = `${root}docs/CORE_FEATURES_BRIEF.md`;
const statusOf = new Map([...fullText.matchAll(/^\| ([A-Z]{2}-\d+) \| .+ \| ([^|]*) \|$/gmu)].map((m) => [m[1], m[2].trim().split(" ")[0]]));
writeFileSync(brief, readFileSync(brief, "utf8").replace(/^- ([A-Z]{2}-\d+) (?:(?:✅|☑️|🟡|❌|⚠️)\s*)?/gmu, (_, id) => `- ${id} ${statusOf.get(id) ?? "🟡"} `));

console.log(counts);
