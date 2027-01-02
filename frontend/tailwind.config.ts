import type { Config } from "tailwindcss";
import light from "./ui/theme/themes/nexus-light.json";

// Maps Tailwind names to CSS variables. Values live only in ui/theme/themes.
// Replacing these scales removes Tailwind's defaults, so only theme tokens can be used.
const vars = (prefix: string, values: object) =>
  Object.fromEntries(Object.keys(values).map((key) => [key, `var(--${prefix}-${key})`]));
const kebab = (key: string) => key.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
const layout = Object.fromEntries(Object.keys(light.layout).map((key) => [kebab(key), `var(--layout-${key})`]));

const colors = Object.fromEntries(
  Object.entries(light.color).map(([group, values]) => [
    group,
    Object.fromEntries(
      Object.keys(values).map((name) => [name, `rgb(var(--color-${group}-${name}) / <alpha-value>)`]),
    ),
  ]),
);

// The easing curve is one value, not a duration.
const { easing: _easing, press: _press, ...durations } = light.motion;

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./ui/**/*.{ts,tsx}"],
  theme: {
    colors: { ...colors, transparent: "transparent", current: "currentColor" },
    // Each size carries its own line, in whole pixels; leading-reading is the line for long text.
    fontSize: Object.fromEntries(Object.keys(light.type.size).map((name) => [name, [`var(--type-size-${name})`, { lineHeight: `var(--type-line-${name})` }]])),
    lineHeight: { none: "1", reading: "var(--type-line-reading)" },
    fontFamily: vars("type-family", light.type.family),
    spacing: { 0: "0", px: "1px", ...vars("space", light.space), "dialog-top": "12vh" },
    borderRadius: { none: "0", ...vars("radius", light.radius) },
    boxShadow: { none: "none", ...vars("shadow", light.shadow) },
    transitionDuration: vars("motion", durations),
    transitionTimingFunction: { DEFAULT: "var(--motion-easing)" },
    maxWidth: { none: "none", full: "100%", ...layout },
    zIndex: { auto: "auto", ...vars("layer", light.layer) },
    extend: {
      // Column layouts built from the theme's own sizes, named for what they lay out.
      // Ink washed over whatever is behind: hovered and selected. Never white, never the accent.
      backgroundColor: {
        hover: "rgb(var(--color-ink-primary) / var(--state-hover))",
        selected: "var(--selected-bg)",
      },
      gridTemplateColumns: {
        change: "var(--layout-guide) var(--space-4) minmax(0, 1fr)",
        timeline: "var(--layout-guide) var(--space-4) minmax(0, 1fr)",
        lane: "var(--layout-sidebar) minmax(0, 1fr)",
        week: "repeat(7, minmax(0, 1fr))",
        matters: "var(--layout-mailList) minmax(0, 1fr)",
        // Routines on one day: names, the day, the last run. A row starts a step in, so its name gives that up.
        dayline: "minmax(0, var(--layout-fieldWide)) minmax(0, 1fr) var(--layout-fieldNarrow)",
        "dayline-in": "minmax(0, calc(var(--layout-fieldWide) - var(--space-5))) minmax(0, 1fr) var(--layout-fieldNarrow)",
        // What a chat waits for: when (as wide as the longest), what for, and its cross.
        waiting: "minmax(var(--layout-guide), max-content) minmax(0, 1fr) auto",
        // One profile line: what it is, its value, and room for Edit.
        profile: "var(--layout-folderList) minmax(0, 1fr) auto",
        // One email in a folder's window: who, what, when.
      },
      inset: layout,
      width: layout,
      // Measured on the page and set as a variable: the matters filling the sheet.
      height: { ...layout, "matters-fill": "var(--matters-fill, auto)" },
      minHeight: layout,
      minWidth: layout,
      // The matters list beside the open matter scrolls on its own, within the window below the top bar.
      maxHeight: { ...layout, "matters-list": "calc(100dvh - var(--layout-topbar) - var(--space-7) * 2)", "popover-fit": "min(var(--layout-modalHeight), var(--radix-popover-content-available-height))" },
      keyframes: {
        fade: { from: { opacity: "0" } },
        rise: { from: { opacity: "0", transform: "translateY(var(--space-2))" } },
        "fade-out": { to: { opacity: "0" } },
        "sink-out": { to: { opacity: "0", transform: "translateY(var(--space-2))" } },
        // Slides out of whatever opened it, and back into it: every dropdown, one way (2027-01-02).
        "pop-in": { from: { opacity: "0", transform: "translateY(calc(var(--space-2) * -1))" } },
        "pop-out": { to: { opacity: "0", transform: "translateY(calc(var(--space-2) * -1))" } },
        "dialog-in": { from: { opacity: "0", transform: "translateY(var(--space-2)) scale(0.97)" } },
        "dialog-out": { to: { opacity: "0", transform: "translateY(var(--space-1)) scale(0.97)" } },
        "drawer-in": { from: { transform: "translateX(100%)" } },
        "drawer-out": { to: { transform: "translateX(100%)" } },
        working: { "0%, 100%": { opacity: "1" }, "50%": { opacity: "0.45" } },
        // A soft ring leaving a dot: something is alive right now.
        "live-ring": { "0%": { transform: "scale(1)", opacity: "0.55" }, "70%, 100%": { transform: "scale(2.4)", opacity: "0" } },
      },
      animation: {
        fade: "fade var(--motion-normal) var(--motion-easing)",
        rise: "rise var(--motion-normal) var(--motion-easing)",
        "fade-out": "fade-out var(--motion-fast) var(--motion-easing) forwards",
        "sink-out": "sink-out var(--motion-fast) var(--motion-easing) forwards",
        "pop-in": "pop-in var(--motion-fast) var(--motion-easing)",
        "pop-out": "pop-out var(--motion-fast) var(--motion-easing) forwards",
        "dialog-in": "dialog-in var(--motion-normal) var(--motion-easing)",
        "dialog-out": "dialog-out var(--motion-fast) var(--motion-easing) forwards",
        "drawer-in": "drawer-in var(--motion-slow) var(--motion-easing)",
        "drawer-out": "drawer-out var(--motion-normal) var(--motion-easing) forwards",
        // Only for something that's really running right now.
        working: "working 1600ms var(--motion-easing) infinite",
        "live-ring": "live-ring 1600ms cubic-bezier(0.2, 0.6, 0.3, 1) infinite",
      },
    },
  },
  plugins: [],
};

export default config;
