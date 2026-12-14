import { FONT_PAIRS, LETTER_FONTS } from "./font-catalog";
import type { Theme } from "./schema";

function channels(color: string): string {
  return [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)).join(" ");
}

/** Paper grain, its strength baked in, for a background layer. */
export function grainImage(strength: number): string {
  const alpha = Math.round(0.9 * strength * 1000) / 1000;
  return `url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.72' numOctaves='3' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 ${alpha} 0'/></filter><rect width='100%25' height='100%25' filter='url(%23n)'/></svg>")`;
}

// What each group layout sets; the .group-box rule in globals.css reads these and nothing else.
const GROUPS: Readonly<Record<"panel" | "aside", readonly string[]>> = {
  panel: [
    "--group-columns: minmax(0, 1fr);",
    "--group-bg: rgb(var(--color-surface-sunken));",
    "--group-padding: var(--space-5);",
    "--group-radius: var(--radius-lg);",
    "--group-rule: 0px;",
    "--group-between: var(--space-4);",
  ],
  aside: [
    "--group-columns: var(--layout-railWide) minmax(0, 1fr);",
    "--group-bg: transparent;",
    "--group-padding: var(--space-5) 0;",
    "--group-radius: 0px;",
    "--group-rule: 1px;",
    "--group-between: 0px;",
  ],
};

function typeVars(type: { size: Record<string, string>; line: Record<string, string>; reading: string }): string[] {
  return [
    ...Object.entries(type.size).map(([name, value]) => `--type-size-${name}: ${value};`),
    ...Object.entries(type.line).map(([name, value]) => `--type-line-${name}: ${value};`),
    `--type-line-reading: ${type.reading};`,
  ];
}

function spaceVars(space: Record<string, string>): string[] {
  return Object.entries(space).map(([name, value]) => `--space-${name}: ${value};`);
}

export function themeToCss(theme: Theme, isDefault: boolean): string {
  const lines: string[] = [`color-scheme: ${theme.mode};`];
  for (const [group, values] of Object.entries(theme.color)) {
    for (const [name, value] of Object.entries(values)) {
      lines.push(`--color-${group}-${name}: ${channels(value)};`);
    }
  }
  lines.push(...typeVars(theme.type));
  for (const [name, value] of Object.entries(theme.type.family)) lines.push(`--type-family-${name}: var(--font-${value});`);
  lines.push(...spaceVars(theme.space));
  for (const [name, value] of Object.entries(theme.radius)) lines.push(`--radius-${name}: ${value};`);
  for (const [name, value] of Object.entries(theme.shadow)) lines.push(`--shadow-${name}: ${value};`);
  for (const [name, value] of Object.entries(theme.motion)) lines.push(`--motion-${name}: ${value};`);
  for (const [name, value] of Object.entries(theme.layout)) lines.push(`--layout-${name}: ${value};`);
  for (const [name, value] of Object.entries(theme.layer)) lines.push(`--layer-${name}: ${value};`);
  lines.push(`--state-hover: ${theme.state.hover};`, `--state-selected: ${theme.state.selected};`);
  lines.push(`--selected-bg: ${theme.state.selectedWith === "fill" ? "rgb(var(--color-accent-fill))" : "rgb(var(--color-ink-primary) / var(--state-selected))"};`);
  lines.push(`--texture-grain: ${theme.texture.grain};`);
  // The same grain as an image with its strength inside, so the sheet can paint it as a background
  // layer that scrolls with the page (a ::before on a scrolling box covers only the first screen).
  lines.push(`--texture-grain-image: ${grainImage(Number(theme.texture.grain))};`);
  lines.push(`--texture-blend: ${theme.texture.blend};`);
  lines.push(`--glass-opacity: ${theme.glass.opacity};`);
  lines.push(`--glass-blur: ${theme.glass.blur};`);
  lines.push(`--icon-stroke: ${theme.icon.stroke};`);
  lines.push(...GROUPS[theme.template.groups]);
  // :where() has no specificity, so the default never overrides a selected theme.
  const selector = `${isDefault ? ":where(:root), " : ""}[data-theme="${theme.id}"]`;
  const body = lines.map((line) => `  ${line}`).join("\n");
  const step = (attribute: string, key: string, vars: string[]) =>
    `${selector.split(", ").map((s) => `${s}[${attribute}="${key}"]`).join(", ")} { ${vars.join(" ")} }`;
  const scales = [
    ...Object.entries(theme.scale.text).map(([key, value]) => step("data-text-size", key, typeVars(value))),
    ...Object.entries(theme.scale.density).map(([key, value]) => step("data-density", key, spaceVars(value))),
  ];
  const accents = Object.entries(theme.accents).map(([name, values]) => {
    const scoped = selector.split(", ").map((s) => `${s}[data-accent="${name}"]`).join(", ");
    const body = Object.entries(values).filter(([key]) => key !== "name").map(([key, value]) => `  --color-accent-${key}: ${channels(value)};`).join("\n");
    // What's running shows in the accent, so it follows the person's choice.
    return `${scoped} {\n${body}\n  --color-agent-running: ${channels(values.default)};\n}`;
  });
  return `${selector} {\n${body}\n}\n${scales.join("\n")}\n${accents.join("\n")}\n`;
}

/** The font pair a person picked, over whichever theme is on (:root raises it above the theme),
 *  and on any element that previews a pair, such as its tile in Appearance. */
export function fontPairsCss(): string {
  return Object.entries(FONT_PAIRS)
    .map(([id, pair]) => `:root[data-font="${id}"], [data-font-preview="${id}"] {\n  --type-family-serif: var(--font-${pair.serif});\n  --type-family-sans: var(--font-${pair.sans});\n  --type-serif-soft: ${pair.soft ? 100 : 0};\n}`)
    .join("\n");
}

/** The brief's letter font a person picked, over the page (:root raises it above the theme), and
 *  on any element that previews one, such as its option in Appearance. Playpen until settings load. */
export function letterFontsCss(): string {
  const first = LETTER_FONTS.playpen;
  const fallback = `:root {\n  --type-family-letter: var(--font-${first.font});\n  --type-letter-style: normal;\n  --type-letter-soft: 0;\n}`;
  const picks = Object.entries(LETTER_FONTS).map(
    ([id, letter]) => `:root[data-letter-font="${id}"], [data-letter-font-preview="${id}"] {\n  --type-family-letter: var(--font-${letter.font});\n  --type-letter-style: ${letter.italic ? "italic" : "normal"};\n  --type-letter-soft: ${letter.soft ? 100 : 0};\n}`,
  );
  return [fallback, ...picks].join("\n");
}
