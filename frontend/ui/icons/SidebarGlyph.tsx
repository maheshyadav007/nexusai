import type { Glyph } from "./names";

/** The sidebar's button: a soft window with one short line where the sidebar is (2026-12-26). On
 *  Phosphor's grid and stroke, so it sits with the arrows beside it. */
export const SidebarGlyph: Glyph = ({ weight: _, ...props }) => (
  <svg viewBox="0 0 256 256" fill="none" stroke="currentColor" {...props}>
    {/* On the group: the app's own stroke width for icons is on the svg, and for a 24 grid. */}
    <g strokeWidth="16" strokeLinecap="round" strokeLinejoin="round">
      <rect x="28" y="40" width="200" height="176" rx="36" />
      <path d="M76 92v72" />
    </g>
  </svg>
);
