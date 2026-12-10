// One page for the person: every feature of the chosen sections of docs/CORE_FEATURES_BRIEF.md,
// with whether its check passed and its screenshot. Reads the core suite's results, and for the
// few features proven by the main suite, a saved run of it.
//   node scripts/core-report.mjs [sections=2-8] [main-suite-log]
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const [range = "2-8", mainLog = "test-results/main-suite.log"] = process.argv.slice(2);
const [low, high] = range.split("-").map(Number);
const repo = join(import.meta.dirname, "..", "..");
const shots = join(import.meta.dirname, "..", "test-results", "core", "shots");

// Features the main suite (e2e/*.spec.ts) proves, by its test titles.
const MAIN = {
  "MA-1": "a mail account can be tested, and a wrong password says so",
  "MA-5": "PST imports show progress and can be paused and resumed",
  "ML-2": "the inbox stays fast and scrollable with many threads",
};

const sections = [];
for (const line of readFileSync(join(repo, "docs", "CORE_FEATURES_BRIEF.md"), "utf8").split("\n")) {
  const head = line.match(/^## (\d+)\. (.+)/);
  if (head) sections.push({ n: Number(head[1]), title: head[2], rows: [] });
  const row = line.match(/^- ([A-Z]{2}-\d+) (?:[✅❌⚠️]+\s)?(.+)/u);
  if (row && sections.length) sections.at(-1).rows.push({ id: row[1], text: row[2].replace(/^️\s*/, "") });
}

const results = new Map();
const walk = (suite) => {
  for (const spec of suite.specs ?? []) {
    const id = spec.title.match(/^([A-Z]{2}-\d+)/)?.[1];
    const run = spec.tests?.[0]?.results?.at(-1);
    if (!id || !run) continue;
    const review = spec.tests[0].annotations?.find((a) => a.type === "review");
    const error = (run.error?.message ?? "").replace(/\u001b\[[0-9;]*m/g, "").split("\n").filter(Boolean).slice(0, 3).join(" · ");
    results.set(id, { state: run.status === "passed" ? (review ? "review" : "pass") : "fail", note: review?.description ?? error });
  }
  for (const child of suite.suites ?? []) walk(child);
};
const core = join(import.meta.dirname, "..", "test-results", "core", "results.json");
if (existsSync(core)) for (const suite of JSON.parse(readFileSync(core, "utf8")).suites) walk(suite);
if (existsSync(mainLog)) {
  const log = readFileSync(mainLog, "utf8");
  for (const [id, title] of Object.entries(MAIN)) {
    const line = log.split("\n").find((l) => l.includes(title));
    if (line) results.set(id, { state: line.includes("✓") ? "pass" : "fail", note: `Main suite: “${title}”` });
  }
}

const icon = { pass: "✅", fail: "❌", review: "👀", none: "⏳" };
const label = { pass: "Works", fail: "Missing or broken", review: "Works; judge the look", none: "No check yet" };
const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" })[c]);
const picture = (id) => {
  const file = join(shots, `${id}.png`);
  return existsSync(file) ? `<img loading="lazy" src="data:image/png;base64,${readFileSync(file).toString("base64")}" alt="${id}">` : "";
};

const counts = { pass: 0, fail: 0, review: 0, none: 0 };
let body = "";
for (const section of sections.filter((s) => s.n >= low && s.n <= high)) {
  body += `<h2>${section.n}. ${esc(section.title)}</h2>`;
  for (const row of section.rows) {
    const result = results.get(row.id) ?? { state: "none", note: "" };
    counts[result.state]++;
    body += `<details class="${result.state}"><summary><b>${icon[result.state]} ${row.id}</b> ${esc(row.text)}<span>${label[result.state]}</span></summary>${result.note ? `<p>${esc(result.note)}</p>` : ""}${picture(row.id)}</details>`;
  }
}

const html = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Core features ${range}: check report</title><style>
body{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:860px;padding:16px;color:#222;background:#faf8f4}
h1{font-size:20px;margin:0 0 4px}h2{font-size:16px;margin:24px 0 8px}
.sum{color:#555;margin-bottom:12px}details{background:#fff;border-radius:10px;margin:6px 0;padding:10px 12px}
summary{cursor:pointer;list-style:none}summary span{float:right;color:#777;font-size:13px}
details p{color:#a33;font-size:13px;margin:8px 0}details.review p{color:#555}
img{width:100%;border-radius:8px;margin-top:8px;border:1px solid #eee}
</style></head><body><h1>Core features, sections ${range}</h1>
<div class="sum">${new Date().toLocaleString()} · ✅ ${counts.pass} works · 👀 ${counts.review} to judge · ❌ ${counts.fail} missing or broken · ⏳ ${counts.none} no check yet. Tap a row for its screenshot.</div>
${body}</body></html>`;
const out = join(repo, "output", "core-report");
mkdirSync(out, { recursive: true });
writeFileSync(join(out, "index.html"), html);
console.log(`${join(out, "index.html")}: ${JSON.stringify(counts)}`);
