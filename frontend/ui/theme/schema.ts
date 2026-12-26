import { z } from "zod";
import { FONT_CATALOG } from "./font-catalog";

const hex = z.string().regex(/^#[0-9A-Fa-f]{6}$/);
const size = z.string().regex(/^\d+(\.\d+)?(px|rem)$/);
// A size in whole pixels: a fraction lands text and lines between pixels, and they blur or jitter.
const pixels = z.string().regex(/^\d+px$/, "Whole pixels only, like 13px");
const typeSizes = z.strictObject({ xs: pixels, sm: pixels, md: pixels, lg: pixels, letter: pixels, xl: pixels, title: pixels, display: pixels, hero: pixels });
// One step of type: each size with its own line, and the line long text is read on.
const typeStep = z.strictObject({ size: typeSizes, line: typeSizes, reading: pixels });
const spaceStep = z.record(z.string(), pixels).refine((space) => "heading" in space && "closing" in space && "control" in space && "row" in space && "header" in space, "A theme needs the heading, closing, control, row and header spaces");
const layer = z.string().regex(/^\d+$/);
// default: accent as text and marks. fill: buttons and other things you press, with fillOn on them.
const accent = z.strictObject({ default: hex, hover: hex, bright: hex, on: hex, fill: hex, fillHover: hex, fillOn: hex });
// A colour a person can pick in Settings: the same jobs, plus the name shown beside its swatch.
const namedAccent = accent.extend({ name: z.string().min(1).max(40) });

export const themeSchema = z
  .object({
    id: z.string().regex(/^[a-z0-9-]+$/),
    name: z.string().min(1),
    mode: z.enum(["light", "dark"]),
    color: z.strictObject({
      // desk: behind the sheet and the sidebar. page: the sheet you read on, never white. lit and
      // shade: the light falling across the sheet, top to bottom.
      surface: z.strictObject({ desk: hex, page: hex, lit: hex, shade: hex, raised: hex, sunken: hex, card: hex, inverse: hex, scrim: hex }),
      // tone: the top of large headings' ink, which deepens to primary at the bottom of each line.
      ink: z.strictObject({ primary: hex, secondary: hex, muted: hex, faint: hex, tone: hex, inverse: hex }),
      accent,
      status: z.strictObject({ success: hex, warning: hex, danger: hex }),
      agent: z.strictObject({ running: hex, waiting: hex, done: hex, failed: hex }),
      line: z.strictObject({ subtle: hex, strong: hex }),
      // The present moment and what comes next, on the Routines page's day.
      time: z.strictObject({ now: hex }),
      // Letterpress: the light under words pressed into the desk, and the edge above them.
      press: z.strictObject({ below: hex, above: hex }),
      // The colors of anything the agents do for you, so AI looks the same everywhere.
      ai: z.strictObject({ one: hex, two: hex, three: hex, four: hex }),
      // The island at the top: pure black in every theme, like a phone's, with its own ink and the
      // bright status colors that read on black. edge rings it where black meets a dark desk.
      island: z.strictObject({ bg: hex, ink: hex, muted: hex, edge: hex, running: hex, waiting: hex, done: hex, failed: hex }),
      // The postmark's ink and paper.
      stamp: z.strictObject({ ink: hex, paper: hex }),
      // The red wax seal on Today's letter: the wax, its lit lip, its shadowed edge, the dark
      // edge under its letters and the bright letters themselves, so the date reads (2026-12-05).
      seal: z.strictObject({ wax: hex, light: hex, shade: hex, cut: hex, ink: hex }),
      // A chat's people: the mark under an @name and its ink, and five steady inks for senders' names.
      chat: z.strictObject({ mention: hex, mentionInk: hex, one: hex, two: hex, three: hex, four: hex, five: hex }),
      // The small repeats on Today: water, what moves the body, and three that the rest take turns with.
      repeat: z.strictObject({ water: hex, move: hex, leaf: hex, straw: hex, plum: hex }),
    }),
    // How much ink washes over a surface: hovered, and selected. Never white, never the accent.
    // selectedWith: what a chosen row is washed with, the ink (at `selected`) or the accent's fill.
    state: z.strictObject({ hover: z.string(), selected: z.string(), selectedWith: z.enum(["ink", "fill"]).default("ink") }),
    // Paper grain over the desk and the sheet, and how it mixes with them.
    texture: z.strictObject({ grain: z.string(), blend: z.enum(["multiply", "soft-light", "overlay"]) }),
    // The colours offered in Settings, in order. Every theme lists the same ids; the first is the default.
    accents: z.record(z.string().regex(/^[a-z0-9-]+$/), namedAccent).refine((all) => Object.keys(all).length > 0, "A theme needs at least one accent"),
    // Medium text and comfortable spacing; the other steps are under scale.
    type: z.strictObject({
      size: typeSizes,
      line: typeSizes,
      reading: pixels,
      family: z.strictObject({ sans: z.enum(FONT_CATALOG.sans), serif: z.enum(FONT_CATALOG.serif), mono: z.enum(FONT_CATALOG.mono) }),
    }),
    // The scale (1–7), and named spaces reused wherever the same gap is meant (2026-12-05):
    // heading, the extra room under a page's heading before its content; closing, the room above
    // a closing note such as the brief's P.S.; control, the one height of every control (buttons,
    // fields, tabs, menus' triggers) so things on one row line up; row, a left bar row (2026-12-25); header, a page's header row:
    // a control with space-2 above and below, centred on the sidebar's Search box (2026-12-14).
    space: spaceStep,
    // Corners nest: a card's radius minus its padding is the radius of a control inside it.
    radius: z.strictObject({ xs: size, sm: size, md: size, lg: size, sheet: size, full: size }),
    shadow: z.strictObject({ raised: z.string(), overlay: z.string(), sheet: z.string() }),
    motion: z.strictObject({ fast: z.string(), normal: z.string(), slow: z.string(), generation: z.string(), press: z.string(), easing: z.string() }),
    layout: z.strictObject({ content: size, page: size, sidebar: size, brand: size, folderList: size, rail: size, guide: size, onboarding: size, railWide: size, dock: size, dockHeight: size, reading: size, mailList: size, mattersList: size, topbar: size, popover: size, menu: size, drawer: size, dialog: size, modal: size, modalHeight: size, aura: size, quick: size, quickHeight: size, wheel: size, thumb: size, beside: size, besideWide: size, thumbWide: size, day: size, timeline: size, stamp: size, seal: size, island: size, islandWidth: size, field: size, fieldNarrow: size, fieldWide: size, menuMin: size, countColumn: size, stepPane: size, chart: size}),
    // What sits over what: content raised in its page, the chat dock, dialogs and previews over
    // the dock, then menus, tooltips and toasts over everything.
    layer: z.strictObject({ raised: layer, dock: layer, dialog: layer, float: layer }),
    glass: z.strictObject({ opacity: z.string(), blur: size }),
    icon: z.strictObject({ stroke: z.string() }),
    // How a page's titled groups sit, for Settings and Back office alike. panel: each group on its
    // own soft panel with its name on top. aside: the name on the left, one line between groups.
    template: z.strictObject({ groups: z.enum(["panel", "aside"]) }),
    // The steps either side of the defaults, written out rather than multiplied (2026-12-14), so
    // every size stays a whole pixel. Medium is type, comfortable is space.
    scale: z.strictObject({
      text: z.strictObject({ small: typeStep, large: typeStep }),
      density: z.strictObject({ compact: spaceStep, spacious: spaceStep }),
    }),
  })
  .strict();

export type Theme = z.infer<typeof themeSchema>;

/** Text and background pairs that must stay readable in every theme. */
export const CONTRAST_PAIRS = [
  ["ink.primary", "surface.page"],
  ["ink.secondary", "surface.page"],
  ["ink.muted", "surface.page"],
  ["ink.primary", "surface.raised"],
  ["ink.secondary", "surface.raised"],
  ["ink.muted", "surface.raised"],
  ["ink.muted", "surface.sunken"],
  ["ink.primary", "surface.card"],
  ["ink.secondary", "surface.card"],
  ["ink.muted", "surface.card"],
  ["ink.primary", "surface.desk"],
  ["ink.secondary", "surface.desk"],
  ["ink.muted", "surface.desk"],
  ["ink.muted", "surface.shade"],
  ["ink.secondary", "surface.sunken"],
  ["accent.default", "surface.page"],
  ["accent.on", "accent.default"],
  ["accent.fillOn", "accent.fill"],
  ["status.success", "surface.page"],
  ["status.warning", "surface.page"],
  ["status.danger", "surface.page"],
  ["time.now", "surface.page"],
  ["ink.inverse", "surface.inverse"],
  ["island.ink", "island.bg"],
  ["island.muted", "island.bg"],
  ["island.running", "island.bg"],
  ["island.waiting", "island.bg"],
  ["island.done", "island.bg"],
  ["island.failed", "island.bg"],
] as const;

export const MIN_CONTRAST = 4.5;

function luminance(color: string): number {
  const channels = [1, 3, 5].map((start) => parseInt(color.slice(start, start + 2), 16) / 255);
  const [r, g, b] = channels.map((c) =>
    c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4,
  ) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}

function colorAt(theme: Theme, path: string): string {
  const [group, name] = path.split(".") as [keyof Theme["color"], string];
  return (theme.color[group] as Record<string, string>)[name] as string;
}

export function contrastFailures(theme: Theme): string[] {
  const failure = (text: string, background: string, a: string, b: string) => {
    const ratio = contrast(a, b);
    return ratio < MIN_CONTRAST ? [`${theme.id}: ${text} on ${background} is ${ratio.toFixed(2)}:1, needs ${MIN_CONTRAST}:1`] : [];
  };
  return [
    ...CONTRAST_PAIRS.flatMap(([text, background]) => failure(text, background, colorAt(theme, text), colorAt(theme, background))),
    ...Object.entries(theme.accents).flatMap(([name, values]) => [
      ...failure(`accents.${name}.default`, "surface.page", values.default, theme.color.surface.page),
      ...failure(`accents.${name}.default`, "surface.sunken", values.default, theme.color.surface.sunken),
      ...failure(`accents.${name}.on`, `accents.${name}.default`, values.on, values.default),
      ...failure(`accents.${name}.fillOn`, `accents.${name}.fill`, values.fillOn, values.fill),
    ]),
  ];
}
