"use client";

import type { IconName, IconSet } from "./names";
import { INK_NIB, INK_NIB_SETTINGS, InkNibIcon } from "./sets/inkNib";
import { PHOSPHOR } from "./sets/phosphor";

export type { IconName } from "./names";

// The one icon set the app draws with. To try another, add it under ./sets and change this line.
export const ICONS: IconSet = PHOSPHOR;

/** `filled`: the chosen row's icon, drawn solid in sets that have a fill weight. */
export function Icon({ name, className = "h-4 w-4 shrink-0", filled = false }: { name: IconName; className?: string; filled?: boolean }) {
  const Glyph = ICONS[name];
  return <Glyph aria-hidden className={`icon ${className}`} {...(filled ? { weight: "fill" as const } : {})} />;
}

/** A left bar row's icon, in the bar's own hand-drawn set. */
export function BarIcon({ name, filled = false }: { name: IconName; filled?: boolean }) {
  const drawing = INK_NIB[name];
  return drawing ? <InkNibIcon drawing={drawing} filled={filled} /> : <Icon name={name} filled={filled} />;
}

/** A Settings section's icon, in the left bar's hand. */
export function SettingsIcon({ name }: { name: string }) {
  const drawing = INK_NIB_SETTINGS[name];
  return drawing ? <InkNibIcon drawing={drawing} filled={false} /> : null;
}
