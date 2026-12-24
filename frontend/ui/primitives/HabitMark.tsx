"use client";

import { motion } from "motion/react";
import { useId, type ReactNode } from "react";
import { useFeel } from "./Motion";

// Small things done through the day, drawn on a 24 grid in one line weight.
const GLYPHS = {
  water: <><path d="M12 4.5s-5 5.7-5 9.3a5 5 0 0 0 10 0c0-3.6-5-9.3-5-9.3Z" /></>,
  stretch: <><circle cx="12" cy="5.5" r="1.7" /><path d="M5.5 6.5 12 10.5l6.5-4M12 10.5v4.5M12 15l-3.5 5M12 15l3.5 5" /></>,
  eyes: <><path d="M3.5 12S6.5 6.8 12 6.8 20.5 12 20.5 12 17.5 17.2 12 17.2 3.5 12 3.5 12Z" /><circle cx="12" cy="12" r="2.3" /></>,
  walk: <><circle cx="13" cy="4.5" r="1.6" /><path d="M12.5 8 10 13l3.5 2.5L14.5 20M10 13l-2.5 7M12.5 8l3 3.5 2.5.5M12.5 8 9 9.5 8 12.5" /></>,
  tea: <><path d="M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5ZM16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M8.5 3.5V6M12.5 3.5V6" /></>,
  medicine: <><rect x="3.5" y="8.5" width="17" height="7" rx="3.5" transform="rotate(-45 12 12)" /><path d="M9.5 9.5l5 5" /></>,
  breathe: <><path d="M4 9h10a2.5 2.5 0 1 0-2.5-2.5M4 13h13.5a2.5 2.5 0 1 1-2.5 2.5M4 17h6" /></>,
  fruit: <><path d="M12 7.5c-2-2-7-1.5-7 4 0 4.5 3 8 5 8 1 0 1.3-.5 2-.5s1 .5 2 .5c2 0 5-3.5 5-8 0-5.5-5-6-7-4ZM12 7.5c0-2 1-3.5 2.5-4" /></>,
  read: <><path d="M12 6.5C10 5 7 4.5 4 5v13c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5ZM12 6.5v13" /></>,
  rest: <><path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6 18 18M18 6l-1.4 1.4M7.4 16.6 6 18" /></>,
  clock: <><circle cx="12" cy="12" r="8" /><path d="M12 7.5V12l3 2" /></>,
} satisfies Record<string, ReactNode>;

export type HabitIcon = keyof typeof GLYPHS;
export const HABIT_ICONS = Object.keys(GLYPHS) as HabitIcon[];

// Water is blue and what moves the body is clay; the rest take turns, in the theme's own inks.
const INKS: Record<HabitIcon, string> = {
  water: "text-repeat-water", stretch: "text-repeat-move", eyes: "text-repeat-leaf", walk: "text-repeat-move", tea: "text-repeat-straw", medicine: "text-repeat-plum",
  breathe: "text-repeat-leaf", fruit: "text-repeat-straw", read: "text-repeat-plum", rest: "text-repeat-leaf", sun: "text-repeat-straw", clock: "text-repeat-plum",
};

export function HabitGlyph({ icon }: { icon: HabitIcon }) {
  return <svg aria-hidden viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-5 w-5">{GLYPHS[icon]}</svg>;
}

/** A round mark that fills a step at a time, like water rising in a glass. It moves only when a step
 *  is taken: each one lifts the level and carries the wave a little to the side. */
export function HabitMark({ icon, done, of }: { icon: HabitIcon; done: number; of: number }) {
  const feel = useFeel();
  const round = useId();
  const level = { x: -(done % 2) * 16, y: done ? 31 - (done / of) * 32 : 36 };
  return (
    <svg aria-hidden viewBox="0 0 32 32" className={`h-6 w-6 shrink-0 ${INKS[icon]}`}>
      <clipPath id={round}><circle cx="16" cy="16" r="15" /></clipPath>
      <circle cx="16" cy="16" r="15" fill="none" stroke="currentColor" strokeOpacity="0.5" />
      <g clipPath={`url(#${round})`}>
        <motion.path initial={false} animate={level} transition={feel.slow} d="M-32 0Q-24 -3 -16 0T0 0T16 0T32 0T48 0T64 0V40H-32Z" fill="currentColor" fillOpacity="0.38" />
      </g>
      <g transform="translate(8.5 8.5) scale(0.625)" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{GLYPHS[icon]}</g>
    </svg>
  );
}
