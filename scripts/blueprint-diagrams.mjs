// Rebuilds the blueprint's diagram pictures and its click-through viewer from the Mermaid in the doc.
//   node scripts/blueprint-diagrams.mjs
// Each "![alt](diagrams/<name>.svg)" followed by a "Diagram source" mermaid block becomes
// docs/diagrams/<name>.svg; docs/diagrams/blueprint.html shows them all, overview first.
// Uses the Playwright already installed in frontend/; Mermaid itself is loaded from jsDelivr.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "../frontend/node_modules/playwright/index.mjs";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const doc = join(root, "docs/INTELLIGENCE_BLUEPRINT.md");
const out = join(root, "docs/diagrams");
// Where a click on the overview lands: the overview's `click` lines use these anchors.
const ANCHORS = {
  "blueprint-input-flow": "mail",
  "blueprint-sources-zoom": "sources",
  "blueprint-matters-zoom": "matters",
  "blueprint-mail-agent-zoom": "mail-agent",
  "blueprint-brief-flow": "brief",
  "blueprint-posty-zoom": "posty",
  "blueprint-learning-loop": "learning",
};

const text = readFileSync(doc, "utf8");
const diagrams = [...text.matchAll(/!\[([^\]]*)\]\(diagrams\/([^)]+)\.svg\)\s*<details><summary>Diagram source<\/summary>\s*```mermaid\n([\s\S]*?)```/g)].map(
  ([, alt, name, source]) => ({ alt, name, source }),
);
if (!diagrams.length) throw new Error(`No diagrams found in ${doc}`);

const browser = await chromium.launch();
const page = await browser.newPage();
await page.setContent('<!doctype html><meta charset="utf-8"><body></body>');
await page.addScriptTag({ type: "module", content: 'import m from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs"; m.initialize({ startOnLoad: false, securityLevel: "loose" }); window.mermaid = m;' });
await page.waitForFunction(() => window.mermaid);
for (const [index, diagram] of diagrams.entries()) {
  // Rendered in the page, then read back as XML, so <br> comes out as <br/> and the file opens as an image.
  diagram.svg = await page.evaluate(async ({ source, id }) => {
    const { svg } = await window.mermaid.render(id, source);
    const holder = document.createElement("div");
    holder.innerHTML = svg;
    document.body.append(holder);
    return new XMLSerializer().serializeToString(holder.querySelector("svg"));
  }, { source: diagram.source, id: `d${index}` });
  writeFileSync(join(out, `${diagram.name}.svg`), diagram.svg);
  console.log(`docs/diagrams/${diagram.name}.svg`);
}
await browser.close();

const [overview, ...rest] = diagrams;
const nav = rest.filter((d) => ANCHORS[d.name]).map((d) => `<a href="#${ANCHORS[d.name]}">${d.alt}</a>`).join(" · ");
const sections = rest
  .map((d) => `<section${ANCHORS[d.name] ? ` id="${ANCHORS[d.name]}"` : ""}><h2>${d.alt}</h2><div class="d">${d.svg}</div><p><a href="#top">↑ Overview</a></p></section>`)
  .join("\n");
writeFileSync(
  join(out, "blueprint.html"),
  `<!doctype html><html><head><meta charset="utf-8"><title>Intelligence blueprint: diagrams</title>
<style>body{font:14px -apple-system,Segoe UI,sans-serif;margin:0 auto;max-width:1100px;padding:24px;color:#222;background:#fff}
nav{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd}a{color:#0b57d0}
.d{margin:16px 0;overflow-x:auto}.d svg{max-width:100%;height:auto}section{padding-top:24px}#top+nav+p+.d svg{max-width:640px}</style></head><body>
<h1 id="top">Intelligence blueprint: diagrams</h1>
<nav>${nav}</nav>
<p>Generated from docs/INTELLIGENCE_BLUEPRINT.md by scripts/blueprint-diagrams.mjs. Click a thick box to open its zoom.</p>
<div class="d">${overview.svg}</div>
${sections}
</body></html>
`,
);
console.log("docs/diagrams/blueprint.html");
