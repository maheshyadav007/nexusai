import { mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import appConfig from "../../app.config.json" with { type: "json" };
import { fontPairsCss, letterFontsCss, themeToCss } from "./css";
import { contrastFailures, themeSchema, type Theme } from "./schema";

const here = dirname(fileURLToPath(import.meta.url));
const themesDir = join(here, "themes");
const outDir = join(here, "generated");

/** Every theme offers the same colours, so a choice made in one still means something in the other. */
export function accentMismatches(themes: Theme[]): string[] {
  const ids = (theme: Theme) => Object.keys(theme.accents).join(",");
  const first = themes[0];
  return first ? themes.filter((t) => ids(t) !== ids(first)).map((t) => `${t.id}: accents ${ids(t)} differ from ${first.id}'s ${ids(first)}`) : [];
}

export function loadThemes(dir = themesDir): Theme[] {
  return readdirSync(dir)
    .filter((file) => file.endsWith(".json"))
    .sort()
    .map((file) => themeSchema.parse(JSON.parse(readFileSync(join(dir, file), "utf8"))));
}

function main(): void {
  const themes = loadThemes();
  const failures = [...themes.flatMap(contrastFailures), ...accentMismatches(themes)];
  if (failures.length) {
    console.error(`Theme contrast check failed:\n${failures.join("\n")}`);
    process.exit(1);
  }
  mkdirSync(outDir, { recursive: true });
  const css = [...themes.map((t) => themeToCss(t, t.id === appConfig.defaultTheme)), fontPairsCss(), letterFontsCss()].join("\n");
  writeFileSync(join(outDir, "themes.css"), css);
  const list = themes.map(({ id, name, mode }) => ({ id, name, mode }));
  const base = themes.find((t) => t.id === appConfig.defaultTheme) ?? themes[0];
  const accents = Object.entries(base?.accents ?? {}).map(([id, { name }]) => ({ id, name }));
  writeFileSync(join(outDir, "theme-list.ts"), `export const THEMES = ${JSON.stringify(list, null, 2)} as const;\n\n// The colours offered in Settings, from the theme files, in order; the first is the default.\nexport const ACCENTS = ${JSON.stringify(accents, null, 2)} as const;\n`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
