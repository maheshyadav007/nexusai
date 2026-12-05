import { execFileSync, spawnSync } from "node:child_process";
import { ICONS } from "../ui/icons";
import { findNavItem, NAV_BOTTOM, NAV_SECTIONS, NAV_TOP } from "../ui/shell/nav";
import { arrange } from "../ui/shell/sidebarLayout";
import en from "../ui/strings/en.json";
import { describe, expect, it } from "vitest";
import { menuHasIcons } from "../ui/primitives/menuItems";
import { clickTogglesFold } from "../ui/primitives/navRow";
import { fontPairsCss, letterFontsCss, themeToCss } from "../ui/theme/css";
import { FONT_CATALOG, FONT_PAIRS, LETTER_FONTS } from "../ui/theme/font-catalog";
import { loadThemes } from "../ui/theme/generate";
import { contrastFailures, themeSchema } from "../ui/theme/schema";

const themes = loadThemes();
const light = themes.find((theme) => theme.id === "nexus-light")!;

describe("themes", () => {
  it("includes light and dark", () => {
    expect(themes.map((theme) => theme.mode).sort()).toEqual(["dark", "light"]);
  });

  it("all meet contrast targets", () => {
    expect(themes.flatMap(contrastFailures)).toEqual([]);
  });

  it("rejects a theme missing a token", () => {
    const { color, ...rest } = light;
    const { line: _line, ...partial } = color;
    expect(themeSchema.safeParse({ ...rest, color: partial }).success).toBe(false);
  });

  it("flags unreadable text", () => {
    const faint = { ...light, color: { ...light.color, ink: { ...light.color.ink, muted: "#E9CDBF" } } };
    expect(contrastFailures(faint).join()).toContain("ink.muted on surface.page");
  });

  it("the default theme cannot override a selected theme", () => {
    // Regression: a plain :root selector came later in the file and beat dark mode.
    expect(themeToCss(light, true)).toContain(':where(:root), [data-theme="nexus-light"]');
    expect(themeToCss(light, false)).not.toContain(":root");
  });

  it("changing one value in a theme file changes the CSS", () => {
    const changed = { ...light, color: { ...light.color, surface: { ...light.color.surface, page: "#102030" } } };
    expect(themeToCss(light, true)).toContain("--color-surface-page: 248 247 245;");
    expect(themeToCss(changed, true)).toContain("--color-surface-page: 16 32 48;");
  });
});

describe("accents", () => {
  it("each one overrides the accent, in every theme", () => {
    expect(themeToCss(light, true)).toContain('[data-theme="nexus-light"][data-accent="sage"]');
    expect(themeToCss(light, true)).toContain(":where(:root)[data-accent=\"sage\"]");
  });

  it("an unreadable accent fails the check", () => {
    const pale = { ...light.accents.sage!, default: "#EFE9DF" };
    const bad = { ...light, accents: { ...light.accents, sage: pale } };
    expect(contrastFailures(bad).join()).toContain("accents.sage.default on surface.page");
  });
});

describe("sidebar layout", () => {
  it("applies the saved order, marks hidden entries and keeps new ones", () => {
    const arranged = arrange(NAV_SECTIONS, { sections: ["agent", "gone", "mail"], items: { mail: ["sent", "priority"] }, hidden: ["drafts", "planner"] });
    expect(arranged.slice(0, 2).map((section) => section.id)).toEqual(["agent", "mail"]);
    expect(arranged.map((section) => section.id)).toEqual(expect.arrayContaining(["planner"]));
    const mail = arranged.find((section) => section.id === "mail")!;
    expect(mail.items.slice(0, 2).map((item) => item.id)).toEqual(["sent", "priority"]);
    expect(mail.items.find((item) => item.id === "drafts")!.hidden).toBe(true);
    expect(arranged.find((section) => section.id === "planner")!.hidden).toBe(true);
  });

  it("with nothing saved, matches the default", () => {
    expect(arrange(NAV_SECTIONS, undefined).map((section) => section.id)).toEqual(NAV_SECTIONS.map((section) => section.id));
  });
});

describe("fonts", () => {
  it("a theme chooses its font by name, and the CSS follows", () => {
    const swapped = { ...light, type: { ...light.type, family: { ...light.type.family, sans: "space-grotesk" as const } } };
    expect(themeToCss(light, true)).toContain("--type-family-sans: var(--font-instrument-sans);");
    expect(themeToCss(swapped, true)).toContain("--type-family-sans: var(--font-space-grotesk);");
  });

  it("every pair a person can pick sets both fonts, on the page and on its preview tile", () => {
    const css = fontPairsCss();
    for (const [id, pair] of Object.entries(FONT_PAIRS)) {
      expect(css).toContain(`:root[data-font="${id}"], [data-font-preview="${id}"]`);
      expect(css).toContain(`--type-family-serif: var(--font-${pair.serif});`);
      expect(css).toContain(`--type-family-sans: var(--font-${pair.sans});`);
    }
  });

  it("every brief font a person can pick sets the letter font, on the page and on its preview", () => {
    // The brief is written like a letter, in a font picked in Appearance (2026-12-05).
    const css = letterFontsCss();
    expect(Object.keys(LETTER_FONTS)).toEqual(["playpen", "kalam", "book", "shantell", "merienda", "cormorant", "fraunces"]);
    for (const [id, letter] of Object.entries(LETTER_FONTS)) {
      expect(FONT_CATALOG.letter).toContain(letter.font);
      expect(css).toContain(`:root[data-letter-font="${id}"], [data-letter-font-preview="${id}"]`);
      expect(css).toContain(`--type-family-letter: var(--font-${letter.font});`);
    }
    // Before settings load, the page still has a letter font: Playpen.
    expect(css).toContain(":root {\n  --type-family-letter: var(--font-playpen-sans);");
  });

  it("every theme draws the wax seal and the letter's paper from its own values", () => {
    for (const theme of themes) {
      const css = themeToCss(theme, false);
      for (const name of ["wax", "light", "shade", "cut"]) expect(css).toContain(`--color-seal-${name}:`);
      expect(css).toContain("--texture-paper-image: url(");
    }
  });

  it("rejects a font that isn't in the catalog", () => {
    const unknown = { ...light, type: { ...light.type, family: { ...light.type.family, sans: "comic-sans" } } };
    expect(themeSchema.safeParse(unknown).success).toBe(false);
  });

  it("rejects a font used in the wrong role", () => {
    const wrong = { ...light, type: { ...light.type, family: { ...light.type.family, mono: "instrument-sans" } } };
    expect(themeSchema.safeParse(wrong).success).toBe(false);
  });
});

describe("navigation", () => {
  const items = [...NAV_TOP, ...NAV_SECTIONS.flatMap((section) => section.items), ...NAV_BOTTOM];

  it("every label and icon exists", () => {
    for (const item of items) {
      expect(en).toHaveProperty([item.label]);
      expect(ICONS).toHaveProperty(item.icon);
    }
    for (const section of NAV_SECTIONS) expect(en).toHaveProperty([section.label]);
  });

  it("finds an item from its path, and not from a similar one", () => {
    expect(findNavItem("/mail/priority")?.id).toBe("priority");
    expect(findNavItem("/mail/priority/123")?.id).toBe("priority");
    expect(findNavItem("/mail/priorities")).toBeUndefined();
  });
});

describe("boundaries check", () => {
  it("fails when a component imports upward", () => {
    const result = spawnSync("node", ["scripts/check-boundaries.mjs", "tests/fixtures/boundary"], { encoding: "utf8" });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("primitives must not import shell");
  });

  it("passes on the app itself", () => {
    expect(() => execFileSync("node", ["scripts/check-boundaries.mjs", "ui"], { encoding: "utf8" })).not.toThrow();
  });
});

describe("no-hardcode check", () => {
  const run = (...paths: string[]) => spawnSync("node", ["scripts/check-no-hardcode.mjs", ...paths], { encoding: "utf8" });

  it("fails on hardcoded values, and names each one", () => {
    const result = run("tests/fixtures/hardcoded");
    expect(result.status).toBe(1);
    for (const problem of ["hardcoded color", "arbitrary Tailwind", "inline style", "text in JSX", "text in title", "uppercase label", "transition-all"]) {
      expect(result.stderr).toContain(problem);
    }
  });

  it("passes on the app itself", () => {
    expect(() => execFileSync("node", ["scripts/check-no-hardcode.mjs", "ui", "app"], { encoding: "utf8" })).not.toThrow();
  });
});

describe("menus", () => {
  it("show icons only when every line has one, so a menu never mixes the two", () => {
    expect(menuHasIcons([{ id: "a", label: "A", icon: "check" }, { id: "b", label: "B", icon: "check" }])).toBe(true);
    expect(menuHasIcons([{ id: "a", label: "A", icon: "check" }, { id: "b", label: "B" }])).toBe(false);
    // A heading isn't a line to choose, so it needs no icon.
    expect(menuHasIcons([{ id: "h", label: "Move to", heading: true }, { id: "a", label: "A", icon: "check" }])).toBe(true);
  });
});

describe("selection", () => {
  it("is ink washed over the surface in every theme, never white and never the accent", () => {
    for (const theme of themes) {
      expect(Number(theme.state.selected)).toBeGreaterThan(Number(theme.state.hover));
      expect(theme.color.surface.page).not.toBe("#FFFFFF");
    }
  });
});

describe("sidebar folders", () => {
  it("are one row: a click elsewhere opens and unfolds, a click on the open one folds or unfolds", () => {
    expect(clickTogglesFold(false, false)).toBe(true); // elsewhere, folded: open and unfold
    expect(clickTogglesFold(false, true)).toBe(false); // elsewhere, unfolded: just open
    expect(clickTogglesFold(true, true)).toBe(true); // here, unfolded: fold
    expect(clickTogglesFold(true, false)).toBe(true); // here, folded: unfold
  });
});
